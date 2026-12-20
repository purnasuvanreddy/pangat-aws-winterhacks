"""Pangat API Lambda (API Gateway HTTP API v2.0 + REST v1.0 compatible).

Routes:
  GET  /health
  GET  /plans/{planId}
  PUT  /plans/{planId}                 (optimistic locking via DynamoDB ConditionExpression -> 409)
  POST /plans/{planId}/solve           (starts Step Functions 6-worker parallel Map state -> 202)
  GET  /plans/{planId}/runs/{runId}    (polling endpoint returning exact RunResult schema)
  POST /plans/{planId}/export          (stores HTML/CSV in private S3, returns 15-min presigned URL)
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.parse
import uuid
from typing import Any

from common import (
    DEFAULT_WORKERS,
    PLAN_ID_RE,
    RUN_ID_RE,
    build_csv,
    build_demo_plan,
    build_printable_html,
    compute_plan_metrics,
    from_ddb,
    get_dynamodb_table,
    get_s3_client,
    get_sfn_client,
    is_conditional_check_failed,
    json_response,
    log_event,
    to_ddb,
    utc_now_iso,
)

# Fallback route patterns when event.pathParameters is absent in local invocations.
_RE_PLAN = re.compile(r"^/plans/([^/]+)$")
_RE_SOLVE = re.compile(r"^/plans/([^/]+)/solve$")
_RE_RUN = re.compile(r"^/plans/([^/]+)/runs/([^/]+)$")
_RE_EXPORT = re.compile(r"^/plans/([^/]+)/export$")

_PRESIGN_TTL_SECONDS = 900
_RUN_TTL_SECONDS = 7 * 24 * 3600


def _extract_method_and_path(event: dict[str, Any]) -> tuple[str, str]:
    http_ctx = (event.get("requestContext") or {}).get("http") or {}
    method = (http_ctx.get("method") or event.get("httpMethod") or "GET").upper()
    raw_path = event.get("rawPath") or event.get("path") or "/"
    # Strip stage prefix if present in REST v1 events.
    if raw_path != "/" and raw_path.endswith("/"):
        raw_path = raw_path[:-1]
    return method, urllib.parse.unquote(raw_path)


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body")
    if raw is None or raw == "":
        return {}
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(parsed, dict):
        raise ValueError("Request body must be a JSON object.")
    return parsed


def _strip_keys(item: dict[str, Any]) -> dict[str, Any]:
    cleaned = from_ddb(item)
    cleaned.pop("PK", None)
    cleaned.pop("SK", None)
    cleaned.pop("ttl", None)
    return cleaned


def _plan_key(plan_id: str) -> dict[str, str]:
    return {"PK": f"PLAN#{plan_id}", "SK": "META"}


def _run_key(plan_id: str, run_id: str) -> dict[str, str]:
    return {"PK": f"PLAN#{plan_id}", "SK": f"RUN#{run_id}"}


def _load_or_seed_plan(table: Any, plan_id: str) -> dict[str, Any]:
    res = table.get_item(Key=_plan_key(plan_id), ConsistentRead=True)
    item = res.get("Item")
    if item:
        return _strip_keys(item)

    if plan_id not in ("demo", "demo400"):
        raise KeyError(f"Plan '{plan_id}' not found.")

    seeded = build_demo_plan(plan_id)
    record = {**_plan_key(plan_id), **seeded}
    try:
        table.put_item(
            Item=to_ddb(record),
            ConditionExpression="attribute_not_exists(PK)",
        )
        log_event("INFO", "plan_seeded", plan_id=plan_id, guests=len(seeded["guests"]))
        return seeded
    except Exception as exc:
        if is_conditional_check_failed(exc):
            # Another cold-start request seeded it first — return winner.
            again = table.get_item(Key=_plan_key(plan_id), ConsistentRead=True).get("Item")
            if again:
                return _strip_keys(again)
        raise


def _apply_patch(plan: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Apply supported mutation patch to a copy of the plan dict."""
    updated = json.loads(json.dumps(from_ddb(plan)))
    action = patch.get("action")

    if action == "toggle_heater":
        heater_id = patch.get("heater_id")
        if not heater_id:
            raise ValueError("toggle_heater requires 'heater_id'.")
        if "heater_on" not in patch:
            # Flip current heater state if omitted.
            current_on = any(
                t.get("heater_id") == heater_id and t.get("heater_on")
                for t in updated["tables"]
            )
            heater_on = not current_on
        else:
            heater_on = bool(patch["heater_on"])
        matched = 0
        for t in updated["tables"]:
            if t.get("heater_id") == heater_id:
                t["heater_on"] = heater_on
                matched += 1
        if matched == 0:
            raise ValueError(f"No tables attached to heater_id '{heater_id}'.")

    elif action == "add_late_rsvp":
        custom_guests = patch.get("guests")
        if isinstance(custom_guests, list) and custom_guests:
            new_guests = custom_guests
        else:
            base_idx = len(updated["guests"]) + 1
            names = ["Aaji Parvati", "Tauji Bhanwar", "Mausi Meenakshi", "Nitin (Wheelchair)"]
            new_guests = [
                {
                    "id": f"G{base_idx + i:03d}",
                    "name": nm,
                    "group_id": "GRP99",
                    "group_name": "Late RSVP VIPs",
                    "tier": "rsvp_new",
                    "age": 72 + i * 2 if i < 3 else 44,
                    "wheelchair": True,
                    "warmth_need": 0.94,
                    "is_new_rsvp": True,
                    "note": "Late RSVP — requires wheelchair ramp + warmth",
                }
                for i, nm in enumerate(names)
            ]
        lawn_ids = [t["id"] for t in updated["tables"] if t.get("zone") == "lawn_draft"] or [
            t["id"] for t in updated["tables"]
        ]
        existing_ids = {g["id"] for g in updated["guests"]}
        for idx, g in enumerate(new_guests):
            if not isinstance(g, dict) or not g.get("id"):
                raise ValueError("Each guest in add_late_rsvp requires an 'id'.")
            if g["id"] in existing_ids:
                continue
            updated["guests"].append(g)
            existing_ids.add(g["id"])
            target = g.get("initial_table") or lawn_ids[idx % len(lawn_ids)]
            updated["assignments"][g["id"]] = target

    elif action == "add_rival_conflict":
        guest_a = str(patch.get("guest_a") or "G005")
        guest_b = str(patch.get("guest_b") or "G018")
        if guest_a == guest_b:
            raise ValueError("Rival constraint requires two distinct guests.")
        guest_ids = {g["id"] for g in updated["guests"]}
        if guest_a not in guest_ids or guest_b not in guest_ids:
            raise ValueError("Both guest_a and guest_b must exist in the plan.")
        pair_exists = any(
            {c.get("guest_a"), c.get("guest_b")} == {guest_a, guest_b}
            for c in updated["constraints"]
        )
        if not pair_exists:
            cid = f"C{len(updated['constraints']) + 1:02d}"
            updated["constraints"].append({
                "id": cid,
                "type": "separate",
                "guest_a": guest_a,
                "guest_b": guest_b,
                "label": str(patch.get("label") or f"{guest_a} × {guest_b}"),
            })
        if patch.get("move_together", True):
            target_tid = updated["assignments"].get(guest_a) or (
                updated["tables"][0]["id"] if updated["tables"] else ""
            )
            if target_tid:
                updated["assignments"][guest_b] = target_tid

    elif action == "move_guest":
        guest_id = patch.get("guest_id")
        table_id = patch.get("table_id")
        if not guest_id or not table_id:
            raise ValueError("move_guest requires 'guest_id' and 'table_id'.")
        if guest_id not in {g["id"] for g in updated["guests"]}:
            raise ValueError(f"Unknown guest_id '{guest_id}'.")
        if table_id not in {t["id"] for t in updated["tables"]}:
            raise ValueError(f"Unknown table_id '{table_id}'.")
        updated["assignments"][guest_id] = table_id

    elif action == "reset":
        preset = "demo400" if updated.get("id") == "demo400" else "demo"
        fresh = build_demo_plan(preset)
        fresh["id"] = updated["id"]
        updated = fresh

    elif action == "replace_plan" and isinstance(patch.get("plan"), dict):
        replacement = patch["plan"]
        for field in ("tables", "guests", "constraints", "assignments"):
            if field in replacement:
                updated[field] = replacement[field]
    else:
        raise ValueError(f"Unsupported patch action: '{action}'.")

    return updated


def _handle_get_plan(plan_id: str) -> dict[str, Any]:
    table = get_dynamodb_table()
    try:
        plan = _load_or_seed_plan(table, plan_id)
    except KeyError as exc:
        return json_response(404, {"error": "NOT_FOUND", "message": str(exc)})
    return json_response(200, plan)


def _handle_put_plan(plan_id: str, body: dict[str, Any]) -> dict[str, Any]:
    expected_version = body.get("expected_version")
    patch = body.get("patch")
    if not isinstance(expected_version, int) or isinstance(expected_version, bool):
        return json_response(400, {"error": "BAD_REQUEST", "message": "expected_version (int) is required."})
    if not isinstance(patch, dict):
        return json_response(400, {"error": "BAD_REQUEST", "message": "patch (object) is required."})

    table = get_dynamodb_table()
    try:
        current = _load_or_seed_plan(table, plan_id)
    except KeyError as exc:
        return json_response(404, {"error": "NOT_FOUND", "message": str(exc)})

    actual_version = int(current.get("version", 1))
    if actual_version != expected_version:
        return json_response(
            409,
            {
                "error": "VERSION_CONFLICT",
                "expected_version": expected_version,
                "actual_version": actual_version,
                "message": "Co-planner saved a newer version (DynamoDB ConditionExpression blocked overwrite).",
            },
        )

    try:
        updated = _apply_patch(current, patch)
    except ValueError as exc:
        return json_response(400, {"error": "BAD_REQUEST", "message": str(exc)})

    updated["id"] = plan_id
    updated["version"] = expected_version + 1
    updated["updated_at"] = utc_now_iso()
    updated["metrics"] = compute_plan_metrics(updated)

    try:
        table.put_item(
            Item=to_ddb({**_plan_key(plan_id), **updated}),
            ConditionExpression="#v = :expected",
            ExpressionAttributeNames={"#v": "version"},
            ExpressionAttributeValues={":expected": expected_version},
        )
    except Exception as exc:
        if is_conditional_check_failed(exc):
            latest = table.get_item(Key=_plan_key(plan_id), ConsistentRead=True).get("Item") or {}
            latest_ver = int(from_ddb(latest.get("version", expected_version + 1)))
            log_event("WARN", "occ_conflict", plan_id=plan_id, expected=expected_version, actual=latest_ver)
            return json_response(
                409,
                {
                    "error": "VERSION_CONFLICT",
                    "expected_version": expected_version,
                    "actual_version": latest_ver,
                    "message": "Co-planner saved a newer version (DynamoDB ConditionExpression blocked overwrite).",
                },
            )
        raise

    log_event("INFO", "plan_updated", plan_id=plan_id, action=patch.get("action"), version=updated["version"])
    return json_response(200, updated)


def _handle_start_solve(plan_id: str, body: dict[str, Any]) -> dict[str, Any]:
    mode = str(body.get("mode") or "delta")
    if mode not in ("initial", "delta"):
        return json_response(400, {"error": "BAD_REQUEST", "message": "mode must be 'initial' or 'delta'."})

    expected_version = body.get("expected_version")
    if not isinstance(expected_version, int) or isinstance(expected_version, bool):
        return json_response(400, {"error": "BAD_REQUEST", "message": "expected_version (int) is required."})

    table = get_dynamodb_table()
    try:
        current = _load_or_seed_plan(table, plan_id)
    except KeyError as exc:
        return json_response(404, {"error": "NOT_FOUND", "message": str(exc)})

    actual_version = int(current.get("version", 1))
    if actual_version != expected_version:
        return json_response(
            409,
            {
                "error": "VERSION_CONFLICT",
                "expected_version": expected_version,
                "actual_version": actual_version,
                "message": "Co-planner updated the plan before solve started. Reload latest.",
            },
        )

    # URL-safe run_id with NO '#' character so GET /plans/{id}/runs/{run_id} never breaks!
    run_id = f"run-{int(time.time() * 1000)}-{uuid.uuid4().hex[:8]}"
    state_machine_arn = os.environ["STATE_MACHINE_ARN"]

    # Compact <2KB pointer payload — workers & selector read full plan from DynamoDB.
    sfn_input = {
        "plan_id": plan_id,
        "run_id": run_id,
        "mode": mode,
        "expected_version": expected_version,
        "workers": DEFAULT_WORKERS,
    }

    now_iso = utc_now_iso()
    initial_run = {
        **_run_key(plan_id, run_id),
        "run_id": run_id,
        "plan_id": plan_id,
        "mode": mode,
        "status": "RUNNING",
        "expected_version": expected_version,
        "winner_worker": "",
        "delta_churn": 0,
        "naive_churn": 0,
        "solve_ms": 0,
        "warmth_before": int(current["metrics"]["warmth_score"]),
        "warmth_after": int(current["metrics"]["warmth_score"]),
        "candidates": [
            {
                **w,
                "hard_conflicts": 0,
                "warmth_score": 0,
                "churn": 0,
                "cost": 0,
                "is_winner": False,
                "status": "RUNNING",
            }
            for w in DEFAULT_WORKERS
        ],
        "moved_guests": [],
        "naive_moved_guests": [],
        "created_at": now_iso,
        "ttl": int(time.time()) + _RUN_TTL_SECONDS,
    }
    table.put_item(Item=to_ddb(initial_run))

    sfn = get_sfn_client()
    exec_name = f"{plan_id}-{run_id}"[:80]
    exec_res = sfn.start_execution(
        stateMachineArn=state_machine_arn,
        name=exec_name,
        input=json.dumps(sfn_input, separators=(",", ":")),
    )
    execution_arn = exec_res["executionArn"]

    # Record execution_arn on the RUN# item.
    initial_run["execution_arn"] = execution_arn
    table.put_item(Item=to_ddb(initial_run))

    log_event(
        "INFO",
        "solve_started",
        plan_id=plan_id,
        run_id=run_id,
        mode=mode,
        expected_version=expected_version,
        execution_arn=execution_arn,
    )
    return json_response(
        202,
        {
            "run_id": run_id,
            "execution_arn": execution_arn,
            "status": "RUNNING",
            "mode": mode,
        },
    )


def _handle_get_run(plan_id: str, raw_run_id: str) -> dict[str, Any]:
    run_id = raw_run_id[4:] if raw_run_id.startswith("RUN#") else raw_run_id
    if not RUN_ID_RE.match(run_id):
        return json_response(400, {"error": "BAD_REQUEST", "message": "Invalid run_id."})

    table = get_dynamodb_table()
    item = table.get_item(Key=_run_key(plan_id, run_id), ConsistentRead=True).get("Item")
    if not item:
        return json_response(404, {"error": "NOT_FOUND", "message": f"Run '{run_id}' not found."})

    return json_response(200, _strip_keys(item))


def _handle_export(plan_id: str, body: dict[str, Any]) -> dict[str, Any]:
    fmt = str(body.get("format") or "html").lower()
    if fmt not in ("html", "csv"):
        return json_response(400, {"error": "BAD_REQUEST", "message": "format must be 'html' or 'csv'."})

    table = get_dynamodb_table()
    try:
        plan = _load_or_seed_plan(table, plan_id)
    except KeyError as exc:
        return json_response(404, {"error": "NOT_FOUND", "message": str(exc)})

    bucket = os.environ["EXPORT_BUCKET"]
    ts = int(time.time())
    key = f"exports/{plan_id}/pangat-{plan_id}-v{plan['version']}-{ts}.{fmt}"

    if fmt == "html":
        payload = build_printable_html(plan).encode("utf-8")
        content_type = "text/html; charset=utf-8"
        disposition = f'inline; filename="pangat-{plan_id}-v{plan["version"]}.html"'
    else:
        payload = build_csv(plan).encode("utf-8")
        content_type = "text/csv; charset=utf-8"
        disposition = f'attachment; filename="pangat-{plan_id}-v{plan["version"]}.csv"'

    s3 = get_s3_client()
    s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=payload,
        ContentType=content_type,
        ContentDisposition=disposition,
    )
    url = s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=_PRESIGN_TTL_SECONDS,
    )
    log_event("INFO", "export_created", plan_id=plan_id, format=fmt, key=key, bytes=len(payload))
    return json_response(
        200,
        {
            "url": url,
            "expires_in": _PRESIGN_TTL_SECONDS,
            "format": fmt,
        },
    )


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    """AWS Lambda entrypoint for API Gateway HTTP API."""
    method, path = _extract_method_and_path(event)
    if method == "OPTIONS":
        return {"statusCode": 204, "headers": dict(json_response(204, {})["headers"]), "body": ""}

    try:
        if method == "GET" and path == "/health":
            return json_response(
                200,
                {
                    "status": "ok",
                    "service": "pangat-api",
                    "region": os.environ.get("AWS_REGION", "ap-south-1"),
                    "timestamp": utc_now_iso(),
                },
            )

        m = _RE_PLAN.match(path)
        if m:
            plan_id = m.group(1)
            if not PLAN_ID_RE.match(plan_id):
                return json_response(400, {"error": "BAD_REQUEST", "message": "Invalid plan_id."})
            if method == "GET":
                return _handle_get_plan(plan_id)
            if method == "PUT":
                return _handle_put_plan(plan_id, _parse_body(event))

        m = _RE_SOLVE.match(path)
        if m and method == "POST":
            plan_id = m.group(1)
            if not PLAN_ID_RE.match(plan_id):
                return json_response(400, {"error": "BAD_REQUEST", "message": "Invalid plan_id."})
            return _handle_start_solve(plan_id, _parse_body(event))

        m = _RE_RUN.match(path)
        if m and method == "GET":
            plan_id, raw_run_id = m.group(1), m.group(2)
            if not PLAN_ID_RE.match(plan_id):
                return json_response(400, {"error": "BAD_REQUEST", "message": "Invalid plan_id."})
            return _handle_get_run(plan_id, raw_run_id)

        m = _RE_EXPORT.match(path)
        if m and method == "POST":
            plan_id = m.group(1)
            if not PLAN_ID_RE.match(plan_id):
                return json_response(400, {"error": "BAD_REQUEST", "message": "Invalid plan_id."})
            return _handle_export(plan_id, _parse_body(event))

        return json_response(404, {"error": "NOT_FOUND", "message": f"Route {method} {path} not found."})

    except json.JSONDecodeError:
        return json_response(400, {"error": "BAD_REQUEST", "message": "Malformed JSON body."})
    except ValueError as exc:
        return json_response(400, {"error": "BAD_REQUEST", "message": str(exc)})
    except Exception as exc:
        log_event("ERROR", "unhandled_api_error", method=method, path=path, error=type(exc).__name__, detail=str(exc))
        return json_response(500, {"error": "INTERNAL_ERROR", "message": "Internal server error."})
