"""Pangat Selector Aggregator Lambda (final state of AWS Step Functions workflow).

Responsibilities:
1. Isolate any failed worker results returned via ASL Catch.
2. Select lowest-cost feasible (`hard_conflicts == 0`) non-naive plan among W0-W3 & W5.
3. Compute exact `moved_guests[]` & `naive_moved_guests[]` diffs against W4 naive baseline.
4. Re-validate DynamoDB optimistic lock (`#v = :expected`) so async SFN runs never
   silently overwrite a newer concurrent edit from another wedding planner.
5. Persist `RUN#<run_id>` (status DONE/FAILED) + emit CloudWatch custom metrics.
"""

from __future__ import annotations

import os
import time
from typing import Any

from common import (
    compute_plan_metrics,
    from_ddb,
    get_cloudwatch_client,
    get_dynamodb_table,
    get_effective_warmth,
    is_conditional_check_failed,
    log_event,
    to_ddb,
    utc_now_iso,
)

_MAX_NAIVE_ARCS = 375
_RUN_TTL_SECONDS = 7 * 24 * 3600


def _build_moved_list(
    plan: dict[str, Any],
    prev_assignments: dict[str, str],
    new_assignments: dict[str, str],
    *,
    is_naive: bool = False,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    table_map = {t["id"]: t for t in plan.get("tables", [])}
    guest_map = {g["id"]: g for g in plan.get("guests", [])}
    rivals_by_guest: dict[str, str] = {}
    for c in plan.get("constraints", []):
        a, b, lbl = c.get("guest_a"), c.get("guest_b"), c.get("label", "Rival pair")
        if a and b:
            rivals_by_guest[a] = lbl
            rivals_by_guest[b] = lbl

    moved: list[dict[str, Any]] = []
    for gid, to_tid in new_assignments.items():
        from_tid = prev_assignments.get(gid, "")
        if from_tid == to_tid:
            continue
        g = guest_map.get(gid)
        if not g:
            continue
        to_tbl = table_map.get(to_tid, {})
        from_tbl = table_map.get(from_tid, {})

        if is_naive:
            reason = "Naive full re-solve (W_churn = 0)"
        elif not from_tid:
            reason = "Late RSVP → warm ramp table" if g.get("wheelchair") else "Late RSVP seated"
        elif from_tbl.get("heater_id") and not from_tbl.get("heater_on") and get_effective_warmth(to_tbl) >= 75:
            reason = f"Heater {from_tbl['heater_id']} off → warm table"
        elif g.get("wheelchair") and not from_tbl.get("wheelchair_ok") and to_tbl.get("wheelchair_ok"):
            reason = "Wheelchair ramp + warm table"
        elif gid in rivals_by_guest and any(
            (c.get("guest_a") == gid and prev_assignments.get(c.get("guest_b")) == from_tid)
            or (c.get("guest_b") == gid and prev_assignments.get(c.get("guest_a")) == from_tid)
            for c in plan.get("constraints", [])
        ):
            reason = f"Rival split ({rivals_by_guest[gid]})"
        elif get_effective_warmth(to_tbl) > get_effective_warmth(from_tbl) + 15:
            reason = "Senior warmth upgrade"
        else:
            reason = "Swap to optimize warmth & constraints"

        moved.append({
            "guest_id": gid,
            "name": g.get("name", gid),
            "from_table": from_tid or "GATE",
            "to_table": to_tid,
            "reason": reason,
            "tier": g.get("tier", "family"),
        })
        if limit is not None and len(moved) >= limit:
            break
    return moved


def _emit_cloudwatch_metrics(
    *,
    plan_id: str,
    mode: str,
    hard_conflicts: int,
    warmth_score: int,
    delta_churn: int,
    naive_churn: int,
    solve_ms: int,
) -> None:
    namespace = os.environ.get("METRICS_NAMESPACE", "Pangat/Solver")
    dims = [
        {"Name": "PlanId", "Value": plan_id},
        {"Name": "Mode", "Value": mode},
    ]
    metric_data = [
        {"MetricName": "HardConflicts", "Dimensions": dims, "Value": float(hard_conflicts), "Unit": "Count"},
        {"MetricName": "WarmthScore", "Dimensions": dims, "Value": float(warmth_score), "Unit": "None"},
        {"MetricName": "ChurnGuests", "Dimensions": dims, "Value": float(delta_churn), "Unit": "Count"},
        {"MetricName": "NaiveChurn", "Dimensions": dims, "Value": float(naive_churn), "Unit": "Count"},
        {"MetricName": "SolveMs", "Dimensions": dims, "Value": float(solve_ms), "Unit": "Milliseconds"},
    ]
    try:
        cw = get_cloudwatch_client()
        cw.put_metric_data(Namespace=namespace, MetricData=metric_data)
    except Exception as exc:
        log_event("WARN", "cloudwatch_emit_failed", error=type(exc).__name__, detail=str(exc))


def _compact_candidate(r: dict[str, Any], is_winner: bool) -> dict[str, Any]:
    return {
        "worker_id": r.get("worker_id", "W?"),
        "label": r.get("label", ""),
        "seed": int(r.get("seed", 0)),
        "w_churn": int(r.get("w_churn", 0)),
        "alpha_w": float(r.get("alpha_w", 1.0)),
        "alpha_g": float(r.get("alpha_g", 1.0)),
        "hard_conflicts": int(r.get("hard_conflicts", 0)),
        "warmth_score": int(r.get("warmth_score", 0)),
        "churn": int(r.get("churn", 0)),
        "cost": int(r.get("cost", 0)),
        "is_naive": bool(r.get("is_naive", False)),
        "is_winner": is_winner,
        "status": str(r.get("status", "DONE")),
    }


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    """AWS Lambda entrypoint invoked at the end of Step Functions workflow."""
    plan_id = event["plan_id"]
    run_id = event["run_id"]
    mode = event.get("mode", "delta")
    expected_version = int(event["expected_version"])
    raw_results: list[dict[str, Any]] = event.get("results") or []

    table = get_dynamodb_table()
    meta_raw = table.get_item(Key={"PK": f"PLAN#{plan_id}", "SK": "META"}, ConsistentRead=True).get("Item")
    if not meta_raw:
        raise RuntimeError(f"PLAN#{plan_id}/META missing during Selector aggregation.")
    plan = from_ddb(meta_raw)

    existing_run_raw = table.get_item(Key={"PK": f"PLAN#{plan_id}", "SK": f"RUN#{run_id}"}, ConsistentRead=True).get("Item") or {}
    existing_run = from_ddb(existing_run_raw)
    execution_arn = existing_run.get("execution_arn", event.get("execution_arn", ""))

    done_results = [r for r in raw_results if r.get("status") == "DONE" and isinstance(r.get("assignments"), dict)]
    non_naive = [r for r in done_results if not r.get("is_naive")]
    naive_candidates = [r for r in done_results if r.get("is_naive")]

    if not non_naive:
        failed_record = {
            "PK": f"PLAN#{plan_id}",
            "SK": f"RUN#{run_id}",
            "run_id": run_id,
            "plan_id": plan_id,
            "mode": mode,
            "status": "FAILED",
            "execution_arn": execution_arn,
            "error": "NO_SUCCESSFUL_WORKERS",
            "winner_worker": "",
            "delta_churn": 0,
            "naive_churn": 0,
            "solve_ms": 0,
            "warmth_before": int(plan["metrics"]["warmth_score"]),
            "warmth_after": int(plan["metrics"]["warmth_score"]),
            "candidates": [_compact_candidate(r, False) for r in raw_results],
            "moved_guests": [],
            "naive_moved_guests": [],
            "ttl": int(time.time()) + _RUN_TTL_SECONDS,
        }
        table.put_item(Item=to_ddb(failed_record))
        log_event("ERROR", "selector_no_workers", plan_id=plan_id, run_id=run_id)
        return {"status": "FAILED", "run_id": run_id, "error": "NO_SUCCESSFUL_WORKERS"}

    # Pick lowest-cost feasible plan (hard_conflicts == 0); graceful min-(conflicts, cost) fallback.
    feasible = [r for r in non_naive if int(r.get("hard_conflicts", 1)) == 0]
    pool = feasible if feasible else non_naive
    winner = min(pool, key=lambda r: (int(r.get("hard_conflicts", 0)), int(r.get("cost", 10**12))))
    naive = naive_candidates[0] if naive_candidates else None

    prev_assignments = dict(plan.get("assignments") or {})
    winner_assignments = dict(winner["assignments"])
    warmth_before = int(plan["metrics"]["warmth_score"])

    # Compute exact diffs (cap naive arc array only for payload compactness, keep full count!).
    moved_guests = _build_moved_list(plan, prev_assignments, winner_assignments, is_naive=False)
    if naive and isinstance(naive.get("assignments"), dict):
        all_naive_moved = _build_moved_list(plan, prev_assignments, naive["assignments"], is_naive=True)
        naive_churn = len(all_naive_moved)
        naive_moved_guests = all_naive_moved[:_MAX_NAIVE_ARCS]
    else:
        naive_churn = 0
        naive_moved_guests = []

    delta_churn = len(moved_guests)
    solve_ms = max(int(r.get("solve_ms", 0)) for r in done_results)

    updated_plan = dict(plan)
    updated_plan.pop("PK", None)
    updated_plan.pop("SK", None)
    updated_plan["assignments"] = winner_assignments
    updated_plan["version"] = expected_version + 1
    updated_plan["updated_at"] = utc_now_iso()
    updated_metrics = compute_plan_metrics(updated_plan, solve_ms=solve_ms)
    updated_plan["metrics"] = updated_metrics

    candidates = [_compact_candidate(r, r.get("worker_id") == winner.get("worker_id")) for r in raw_results]

    # Guard against concurrent mid-flight planner edits using DynamoDB ConditionExpression!
    try:
        table.put_item(
            Item=to_ddb({"PK": f"PLAN#{plan_id}", "SK": "META", **updated_plan}),
            ConditionExpression="#v = :expected",
            ExpressionAttributeNames={"#v": "version"},
            ExpressionAttributeValues={":expected": expected_version},
        )
    except Exception as exc:
        if is_conditional_check_failed(exc):
            stale_record = {
                "PK": f"PLAN#{plan_id}",
                "SK": f"RUN#{run_id}",
                "run_id": run_id,
                "plan_id": plan_id,
                "mode": mode,
                "status": "FAILED",
                "execution_arn": execution_arn,
                "error": "STALE_VERSION",
                "winner_worker": winner["worker_id"],
                "delta_churn": delta_churn,
                "naive_churn": naive_churn,
                "solve_ms": solve_ms,
                "warmth_before": warmth_before,
                "warmth_after": int(updated_metrics["warmth_score"]),
                "candidates": candidates,
                "moved_guests": [],
                "naive_moved_guests": [],
                "ttl": int(time.time()) + _RUN_TTL_SECONDS,
            }
            table.put_item(Item=to_ddb(stale_record))
            log_event("WARN", "selector_stale_version", plan_id=plan_id, run_id=run_id, expected=expected_version)
            return {"status": "FAILED", "run_id": run_id, "error": "STALE_VERSION"}
        raise

    run_record = {
        "PK": f"PLAN#{plan_id}",
        "SK": f"RUN#{run_id}",
        "run_id": run_id,
        "plan_id": plan_id,
        "mode": mode,
        "status": "DONE",
        "execution_arn": execution_arn,
        "winner_worker": winner["worker_id"],
        "delta_churn": delta_churn,
        "naive_churn": naive_churn,
        "solve_ms": solve_ms,
        "warmth_before": warmth_before,
        "warmth_after": int(updated_metrics["warmth_score"]),
        "candidates": candidates,
        "moved_guests": moved_guests,
        "naive_moved_guests": naive_moved_guests,
        "completed_at": utc_now_iso(),
        "ttl": int(time.time()) + _RUN_TTL_SECONDS,
    }
    table.put_item(Item=to_ddb(run_record))

    _emit_cloudwatch_metrics(
        plan_id=plan_id,
        mode=mode,
        hard_conflicts=int(updated_metrics["hard_conflicts"]),
        warmth_score=int(updated_metrics["warmth_score"]),
        delta_churn=delta_churn,
        naive_churn=naive_churn,
        solve_ms=solve_ms,
    )

    log_event(
        "INFO",
        "selector_done",
        plan_id=plan_id,
        run_id=run_id,
        winner=winner["worker_id"],
        hard_conflicts=updated_metrics["hard_conflicts"],
        warmth_before=warmth_before,
        warmth_after=updated_metrics["warmth_score"],
        delta_churn=delta_churn,
        naive_churn=naive_churn,
        solve_ms=solve_ms,
    )
    return {
        "status": "DONE",
        "run_id": run_id,
        "winner_worker": winner["worker_id"],
        "hard_conflicts": int(updated_metrics["hard_conflicts"]),
        "warmth_after": int(updated_metrics["warmth_score"]),
        "delta_churn": delta_churn,
        "naive_churn": naive_churn,
        "solve_ms": solve_ms,
        "new_version": updated_plan["version"],
    }
