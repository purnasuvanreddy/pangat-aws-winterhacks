"""Shared helpers, schema constants, DynamoDB codecs, and seed parity for Pangat.

Matches `web/src/types/pangat.ts` and `web/src/mock/generatePresets.ts` field-for-field
so toggling `VITE_API_URL` swaps cleanly between standalone mock mode and live AWS.
"""

from __future__ import annotations

import csv
import datetime as dt
import decimal
import html
import io
import json
import math
import os
import re
from typing import Any

# Lazy singleton AWS clients (injected/overridden easily by unit tests).
_AWS_CLIENTS: dict[str, Any] = {}

CORS_HEADERS: dict[str, str] = {
    "Access-Control-Allow-Origin": os.environ.get("CORS_ORIGIN", "*"),
    "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Content-Type": "application/json",
}

PLAN_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,40}$")
RUN_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")

DEFAULT_WORKERS: list[dict[str, Any]] = [
    {"worker_id": "W0", "label": "Ultra-low churn", "seed": 11, "w_churn": 250, "alpha_w": 1.0, "alpha_g": 1.0, "is_naive": False},
    {"worker_id": "W1", "label": "Balanced ★", "seed": 23, "w_churn": 120, "alpha_w": 1.5, "alpha_g": 1.0, "is_naive": False},
    {"worker_id": "W2", "label": "Max Warmth", "seed": 37, "w_churn": 60, "alpha_w": 2.0, "alpha_g": 1.2, "is_naive": False},
    {"worker_id": "W3", "label": "Keep Families", "seed": 53, "w_churn": 180, "alpha_w": 1.0, "alpha_g": 2.0, "is_naive": False},
    {"worker_id": "W4", "label": "NAIVE BASELINE", "seed": 71, "w_churn": 0, "alpha_w": 1.0, "alpha_g": 1.0, "is_naive": True},
    {"worker_id": "W5", "label": "Diversified", "seed": 89, "w_churn": 150, "alpha_w": 1.3, "alpha_g": 1.3, "is_naive": False},
]

_FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Rohan", "Kabir", "Ishaan", "Arjun", "Siddharth",
    "Karan", "Vikram", "Rajesh", "Mahesh", "Suresh", "Devendra", "Nikhil", "Pranav",
    "Ananya", "Diya", "Meera", "Kavya", "Priya", "Neha", "Riya", "Pooja",
    "Shruti", "Nandini", "Sunita", "Rekha", "Geeta", "Savitri", "Kamla", "Shanti",
    "Hariprasad", "Raghav", "Omprakash", "Kishore", "Usha", "Asha", "Tanvi", "Sanya",
]

_SURNAMES = [
    "Rathore", "Mehta", "Singhania", "Shekhawat", "Sharma", "Agarwal", "Bansal", "Kothari",
    "Pareek", "Chauhan", "Joshi", "Kapoor", "Malhotra", "Bhatnagar", "Mathur", "Verma",
]

_GROUP_NAMES = [
    "Rathore Royal Family", "Mehta Hosts", "Nani Side · Jaipur", "Dada Side · Jodhpur",
    "Bride College Crew", "Groom Tech Team", "Udaipur Cousins", "Delhi Business Friends",
    "Mumbai Aunties", "Pink City Neighbors", "Bua & Family", "Mama & Family",
    "Chacha Clan", "Mausi Clan", "School Alumni", "Jaipur Club",
]


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def to_ddb(value: Any) -> Any:
    """Recursively convert Python floats to Decimal so boto3 DynamoDB accepts them."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return decimal.Decimal("0")
        return decimal.Decimal(str(value))
    if isinstance(value, int):
        return value
    if isinstance(value, dict):
        return {str(k): to_ddb(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [to_ddb(v) for v in value]
    return value


def from_ddb(value: Any) -> Any:
    """Recursively convert DynamoDB Decimals back into JSON-native ints/floats."""
    if isinstance(value, bool):
        return value
    if isinstance(value, decimal.Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, dict):
        return {k: from_ddb(v) for k, v in value.items()}
    if isinstance(value, list):
        return [from_ddb(v) for v in value]
    return value


def json_response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    headers = dict(CORS_HEADERS)
    headers["Access-Control-Allow-Origin"] = os.environ.get("CORS_ORIGIN", "*")
    return {
        "statusCode": status_code,
        "headers": headers,
        "body": json.dumps(from_ddb(body), separators=(",", ":"), ensure_ascii=False),
    }


def log_event(level: str, event: str, **fields: Any) -> None:
    payload = {"ts": utc_now_iso(), "level": level, "event": event, **fields}
    print(json.dumps(from_ddb(payload), separators=(",", ":"), ensure_ascii=False))


def get_dynamodb_table() -> Any:
    if "table" in _AWS_CLIENTS:
        return _AWS_CLIENTS["table"]
    import boto3

    table_name = os.environ["TABLE_NAME"]
    table = boto3.resource("dynamodb").Table(table_name)
    _AWS_CLIENTS["table"] = table
    return table


def get_s3_client() -> Any:
    if "s3" in _AWS_CLIENTS:
        return _AWS_CLIENTS["s3"]
    import boto3

    client = boto3.client("s3")
    _AWS_CLIENTS["s3"] = client
    return client


def get_sfn_client() -> Any:
    if "sfn" in _AWS_CLIENTS:
        return _AWS_CLIENTS["sfn"]
    import boto3

    client = boto3.client("stepfunctions")
    _AWS_CLIENTS["sfn"] = client
    return client


def get_cloudwatch_client() -> Any:
    if "cloudwatch" in _AWS_CLIENTS:
        return _AWS_CLIENTS["cloudwatch"]
    import boto3

    client = boto3.client("cloudwatch")
    _AWS_CLIENTS["cloudwatch"] = client
    return client


def set_aws_clients(
    *,
    table: Any = None,
    s3: Any = None,
    sfn: Any = None,
    cloudwatch: Any = None,
) -> None:
    """Inject mock clients during local unit testing."""
    if table is not None:
        _AWS_CLIENTS["table"] = table
    if s3 is not None:
        _AWS_CLIENTS["s3"] = s3
    if sfn is not None:
        _AWS_CLIENTS["sfn"] = sfn
    if cloudwatch is not None:
        _AWS_CLIENTS["cloudwatch"] = cloudwatch


def clear_aws_clients() -> None:
    _AWS_CLIENTS.clear()


def is_conditional_check_failed(exc: Exception) -> bool:
    code = getattr(exc, "response", {}).get("Error", {}).get("Code")
    return code == "ConditionalCheckFailedException"


def get_effective_warmth(table: dict[str, Any]) -> int:
    zone = table.get("zone")
    if zone == "pavilion":
        return int(table.get("base_warmth", 100))
    if zone == "patio_heated":
        return int(table.get("base_warmth", 75)) if table.get("heater_on", True) else 25
    return int(table.get("base_warmth", 30))


def compute_plan_metrics(plan: dict[str, Any], solve_ms: int | None = None) -> dict[str, int]:
    """Server-side mirror of `computePlanMetrics` in `web/src/mock/generatePresets.ts`."""
    tables = plan.get("tables", [])
    guests = plan.get("guests", [])
    constraints = plan.get("constraints", [])
    assignments = plan.get("assignments", {})

    table_map = {t["id"]: t for t in tables}
    occ: dict[str, int] = {t["id"]: 0 for t in tables}

    wheelchair_violations = 0
    warmth_weighted_sum = 0.0
    warmth_weight_total = 0.0
    seated = 0
    group_tables: dict[str, set[str]] = {}

    for g in guests:
        tid = assignments.get(g["id"])
        if not tid:
            continue
        t = table_map.get(tid)
        if t is None:
            continue
        seated += 1
        occ[tid] = occ.get(tid, 0) + 1

        if g.get("wheelchair") and not t.get("wheelchair_ok"):
            wheelchair_violations += 1

        eff = get_effective_warmth(t)
        weight = 0.25 + float(g.get("warmth_need", 0.5)) * 1.4
        warmth_weighted_sum += eff * weight
        warmth_weight_total += 100.0 * weight

        gid = g.get("group_id", "GRP00")
        group_tables.setdefault(gid, set()).add(tid)

    cap_violations = sum(
        occ.get(t["id"], 0) - int(t["capacity"])
        for t in tables
        if occ.get(t["id"], 0) > int(t["capacity"])
    )

    rival_violations = 0
    for c in constraints:
        ta = assignments.get(c.get("guest_a"))
        tb = assignments.get(c.get("guest_b"))
        if ta and tb and ta == tb:
            rival_violations += 1

    warmth_score = (
        round((warmth_weighted_sum / warmth_weight_total) * 100)
        if warmth_weight_total > 0
        else 90
    )
    split_sum = sum(max(0, len(tset) - 1) for tset in group_tables.values())
    group_cohesion = max(45, min(99, round(100 - split_sum * 0.45)))

    existing_solve_ms = (plan.get("metrics") or {}).get("solve_ms", 1420)
    return {
        "hard_conflicts": int(cap_violations + wheelchair_violations + rival_violations),
        "capacity_violations": int(cap_violations),
        "wheelchair_violations": int(wheelchair_violations),
        "rival_violations": int(rival_violations),
        "warmth_score": int(max(18, min(100, warmth_score))),
        "group_cohesion": int(group_cohesion),
        "seated_guests": int(seated),
        "total_guests": int(len(guests)),
        "solve_ms": int(solve_ms if solve_ms is not None else existing_solve_ms),
    }


def _lcg_rng(seed: int):
    state = seed & 0xFFFFFFFF

    def _next() -> float:
        nonlocal state
        state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
        return state / 4294967296.0

    return _next


def _build_tables(preset: str) -> list[dict[str, Any]]:
    if preset == "demo":
        return [
            {"id": "T01", "label": "Pavilion-1", "zone": "pavilion", "base_warmth": 100, "heater_id": None, "heater_on": True, "capacity": 10, "wheelchair_ok": True, "x": -9.0, "z": -2.2},
            {"id": "T02", "label": "Pavilion-2", "zone": "pavilion", "base_warmth": 100, "heater_id": None, "heater_on": True, "capacity": 10, "wheelchair_ok": True, "x": -6.4, "z": -2.2},
            {"id": "T03", "label": "Pavilion-3", "zone": "pavilion", "base_warmth": 100, "heater_id": None, "heater_on": True, "capacity": 10, "wheelchair_ok": False, "x": -3.8, "z": -2.2},
            {"id": "T04", "label": "Pavilion-4", "zone": "pavilion", "base_warmth": 100, "heater_id": None, "heater_on": True, "capacity": 10, "wheelchair_ok": True, "x": -9.0, "z": 2.0},
            {"id": "T05", "label": "Pavilion-5", "zone": "pavilion", "base_warmth": 100, "heater_id": None, "heater_on": True, "capacity": 10, "wheelchair_ok": False, "x": -6.4, "z": 2.0},
            {"id": "T06", "label": "Pavilion-6", "zone": "pavilion", "base_warmth": 100, "heater_id": None, "heater_on": True, "capacity": 10, "wheelchair_ok": False, "x": -3.8, "z": 2.0},
            {"id": "T07", "label": "Patio-1", "zone": "patio_heated", "base_warmth": 75, "heater_id": "H1", "heater_on": True, "capacity": 10, "wheelchair_ok": False, "x": -0.2, "z": -2.2},
            {"id": "T08", "label": "Patio-2", "zone": "patio_heated", "base_warmth": 75, "heater_id": "H2", "heater_on": True, "capacity": 10, "wheelchair_ok": True, "x": 2.5, "z": -1.2},
            {"id": "T09", "label": "Patio-3", "zone": "patio_heated", "base_warmth": 75, "heater_id": "H1", "heater_on": True, "capacity": 10, "wheelchair_ok": False, "x": 4.9, "z": -2.2},
            {"id": "T10", "label": "Patio-4", "zone": "patio_heated", "base_warmth": 75, "heater_id": "H2", "heater_on": True, "capacity": 10, "wheelchair_ok": False, "x": -0.2, "z": 2.2},
            {"id": "T11", "label": "Patio-5", "zone": "patio_heated", "base_warmth": 75, "heater_id": "H2", "heater_on": True, "capacity": 10, "wheelchair_ok": False, "x": 2.5, "z": 2.2},
            {"id": "T12", "label": "Patio-6", "zone": "patio_heated", "base_warmth": 75, "heater_id": "H2", "heater_on": True, "capacity": 10, "wheelchair_ok": False, "x": 4.9, "z": 2.2},
            {"id": "T13", "label": "Lawn-1", "zone": "lawn_draft", "base_warmth": 30, "heater_id": None, "heater_on": False, "capacity": 10, "wheelchair_ok": False, "x": 8.2, "z": -2.2},
            {"id": "T14", "label": "Lawn-2", "zone": "lawn_draft", "base_warmth": 30, "heater_id": None, "heater_on": False, "capacity": 10, "wheelchair_ok": False, "x": 10.7, "z": -2.2},
            {"id": "T15", "label": "Lawn-3", "zone": "lawn_draft", "base_warmth": 30, "heater_id": None, "heater_on": False, "capacity": 10, "wheelchair_ok": False, "x": 13.2, "z": -2.2},
            {"id": "T16", "label": "Lawn-4", "zone": "lawn_draft", "base_warmth": 30, "heater_id": None, "heater_on": False, "capacity": 10, "wheelchair_ok": False, "x": 8.2, "z": 2.0},
            {"id": "T17", "label": "Lawn-5", "zone": "lawn_draft", "base_warmth": 30, "heater_id": None, "heater_on": False, "capacity": 10, "wheelchair_ok": False, "x": 10.7, "z": 2.0},
            {"id": "T18", "label": "Lawn-6", "zone": "lawn_draft", "base_warmth": 30, "heater_id": None, "heater_on": False, "capacity": 10, "wheelchair_ok": False, "x": 13.2, "z": 2.0},
        ]

    tables: list[dict[str, Any]] = []
    idx = 1

    def next_id() -> str:
        nonlocal idx
        tid = f"T{idx:02d}"
        idx += 1
        return tid

    for r in range(3):
        for c in range(4):
            tid = next_id()
            tables.append({
                "id": tid,
                "label": f"Pavilion-{idx - 1}",
                "zone": "pavilion",
                "base_warmth": 100,
                "heater_id": None,
                "heater_on": True,
                "capacity": 10,
                "wheelchair_ok": c < 2 or r == 0,
                "x": round(-11.4 + c * 2.45, 2),
                "z": round(-3.2 + r * 3.1, 2),
            })

    for r in range(3):
        cols = 4 if r == 1 else 5
        for c in range(cols):
            tid = next_id()
            heater_id = "H1" if (r == 0 and c < 3) else ("H2" if c >= 2 else "H3")
            tables.append({
                "id": tid,
                "label": f"Patio-{idx - 13}",
                "zone": "patio_heated",
                "base_warmth": 75,
                "heater_id": heater_id,
                "heater_on": True,
                "capacity": 10,
                "wheelchair_ok": r == 1 and c == 0,
                "x": round(-1.6 + c * 2.35, 2),
                "z": round(-3.4 + r * 3.3, 2),
            })

    for r in range(3):
        cols = 4 if r == 1 else 5
        for c in range(cols):
            tid = next_id()
            tables.append({
                "id": tid,
                "label": f"Lawn-{idx - 27}",
                "zone": "lawn_draft",
                "base_warmth": 30,
                "heater_id": None,
                "heater_on": False,
                "capacity": 10,
                "wheelchair_ok": False,
                "x": round(11.2 + c * 2.35, 2),
                "z": round(-3.4 + r * 3.3, 2),
            })
    return tables


def build_demo_plan(preset: str = "demo") -> dict[str, Any]:
    """Build seeded reception matching `generatePresets.ts`.

    If Teammate 2's `backend/seed_data.py` defines `build_demo_plan`, delegate to it
    automatically so there is a single source of truth once merged.
    """
    try:
        import seed_data  # type: ignore

        if hasattr(seed_data, "build_demo_plan"):
            plan = seed_data.build_demo_plan(preset)
            if isinstance(plan, dict) and plan.get("tables") and plan.get("guests"):
                plan["metrics"] = compute_plan_metrics(plan)
                return plan
    except ImportError:
        pass

    norm = "demo400" if preset == "demo400" else "demo"
    rng = _lcg_rng(20261219 if norm == "demo" else 20261220)
    tables = _build_tables(norm)
    total_guests = len(tables) * 10 - (4 if norm == "demo" else 8)

    guests: list[dict[str, Any]] = []
    for i in range(1, total_guests + 1):
        gid = f"G{i:03d}"
        group_idx = int(rng() * len(_GROUP_NAMES))
        tier = "family"
        age = 24 + int(rng() * 34)
        wheelchair = False
        warmth_need = 0.25 + rng() * 0.35
        first = _FIRST_NAMES[int(rng() * len(_FIRST_NAMES))]
        last = _SURNAMES[int(rng() * len(_SURNAMES))]
        name = f"{first} {last}"
        note: str | None = None

        if i == 14:
            name, tier, wheelchair, age, warmth_need = "Dadi Savitri", "wheelchair", True, 78, 0.98
            note = "Needs wide-aisle ramp + warm seating"
        elif i == 29:
            name, tier, age, warmth_need = "Nanaji Hariprasad", "senior", 81, 0.95
            note = "Avoids cold draft lawn"
        elif i == 42:
            name, tier, age, warmth_need = "Bua Kamla Devi", "senior", 72, 0.9
            note = "Prefers heated area near family"
        elif i == 5:
            name, tier, age, warmth_need = "Rajesh Uncle", "senior", 64, 0.72
            note = "Keep separate from Vikram Uncle"
        elif i == 18:
            name, tier, age, warmth_need = "Vikram Uncle", "senior", 61, 0.68
            note = "Keep separate from Rajesh Uncle"
        elif i == 33:
            name, tier, age, warmth_need = "Chacha Mahendra", "family", 55, 0.52
            note = "Keep separate from Mama Suresh"
        elif i == 47:
            name, tier, age, warmth_need = "Mama Suresh", "family", 57, 0.55
            note = "Keep separate from Chacha Mahendra"
        elif i % 27 == 0 and norm == "demo":
            tier, wheelchair, age, warmth_need = "wheelchair", True, 66 + int(rng() * 14), 0.88
            note = "Wheelchair ramp access required"
        elif i % 29 == 0 and norm == "demo400":
            tier, wheelchair, age, warmth_need = "wheelchair", True, 62 + int(rng() * 18), 0.88
            note = "Wheelchair ramp access required"
        elif i % 5 == 0:
            tier, age, warmth_need = "senior", 62 + int(rng() * 20), 0.78 + rng() * 0.2
            note = "Senior warmth priority"

        guest: dict[str, Any] = {
            "id": gid,
            "name": name,
            "group_id": f"GRP{group_idx + 1:02d}",
            "group_name": _GROUP_NAMES[group_idx],
            "tier": tier,
            "age": age,
            "wheelchair": wheelchair,
            "warmth_need": round(warmth_need, 2),
        }
        if note:
            guest["note"] = note
        guests.append(guest)

    assignments: dict[str, str] = {}
    occ: dict[str, int] = {t["id"]: 0 for t in tables}

    def assign(gid: str, tid: str) -> None:
        assignments[gid] = tid
        occ[tid] = occ.get(tid, 0) + 1

    if norm == "demo":
        assign("G014", "T08")
        assign("G029", "T08")
        assign("G042", "T11")
        assign("G005", "T03")
        assign("G018", "T09")
        assign("G033", "T06")
        assign("G047", "T12")
    else:
        patio_ramp = next((t["id"] for t in tables if t["zone"] == "patio_heated" and t["wheelchair_ok"]), tables[0]["id"])
        assign("G014", patio_ramp)
        assign("G029", patio_ramp)
        assign("G005", "T03")
        assign("G018", "T15")
        assign("G033", "T06")
        assign("G047", "T20")

    ramp_tables = [t for t in tables if t["wheelchair_ok"]]
    warm_tables = [t for t in tables if t["zone"] in ("pavilion", "patio_heated")]
    other_tables = [t for t in tables if t["zone"] == "lawn_draft"]

    # Seat wheelchair guests FIRST so seniors never crowd out ramp tables!
    ordered_guests = sorted(
        guests,
        key=lambda x: (0 if x["wheelchair"] else (1 if x["tier"] == "senior" else 2), x["id"]),
    )
    for g in ordered_guests:
        if g["id"] in assignments:
            continue
        if g["wheelchair"]:
            pool = ramp_tables
        elif g["tier"] == "senior":
            pool = warm_tables
        else:
            pool = other_tables + warm_tables

        target = next((t for t in pool if occ[t["id"]] < t["capacity"]), None)
        if target is None:
            target = next((t for t in tables if occ[t["id"]] < t["capacity"]), None)
        if target is not None:
            assign(g["id"], target["id"])

    constraints: list[dict[str, Any]] = [
        {"id": "C01", "type": "separate", "guest_a": "G005", "guest_b": "G018", "label": "Rajesh Uncle × Vikram Uncle"},
        {"id": "C02", "type": "separate", "guest_a": "G033", "guest_b": "G047", "label": "Chacha Mahendra × Mama Suresh"},
    ]
    if norm == "demo400":
        for k in range(3, 11):
            a = f"G{k * 17:03d}"
            b = f"G{k * 17 + 19:03d}"
            if a in assignments and b in assignments and assignments[a] != assignments[b]:
                constraints.append({
                    "id": f"C{k:02d}",
                    "type": "separate",
                    "guest_a": a,
                    "guest_b": b,
                    "label": f"Rival Pair #{k}",
                })

    plan: dict[str, Any] = {
        "id": norm,
        "version": 1,
        "title": "Rathore–Mehta Winter Reception",
        "subtitle": "Jaipur Lawn · 8°C December Night",
        "venue": "Samode Courtyard · Zone A/B/C",
        "temp_c": 8,
        "tables": tables,
        "guests": guests,
        "constraints": constraints,
        "assignments": assignments,
        "metrics": {},
        "updated_at": utc_now_iso(),
    }
    plan["metrics"] = compute_plan_metrics(plan, solve_ms=1420)
    return plan


def build_printable_html(plan: dict[str, Any]) -> str:
    """Generate XSS-safe printable seating table cards for S3 export."""
    by_table: dict[str, list[dict[str, Any]]] = {t["id"]: [] for t in plan.get("tables", [])}
    assignments = plan.get("assignments", {})
    for g in plan.get("guests", []):
        tid = assignments.get(g["id"])
        if tid in by_table:
            by_table[tid].append(g)

    cards_html: list[str] = []
    for t in plan.get("tables", []):
        eff = get_effective_warmth(t)
        rows = []
        for g in by_table.get(t["id"], []):
            badge = " ♿" if g.get("wheelchair") else ""
            rows.append(
                f"<li><strong>{html.escape(str(g.get('name', '')))}</strong>{badge} "
                f"<span style='color:#64748b'>({html.escape(str(g.get('group_name', '')))})</span></li>"
            )
        ramp = " ♿ Ramp" if t.get("wheelchair_ok") else ""
        cards_html.append(
            "<div style='border:1px solid #d4af37;border-radius:10px;padding:12px;"
            "background:#fffdf7;page-break-inside:avoid;'>"
            f"<h3 style='margin:0 0 4px;color:#78350f;'>{html.escape(t['id'])} · {html.escape(t['label'])}{ramp}</h3>"
            f"<p style='margin:0 0 8px;font-size:12px;color:#92400e;'>"
            f"Zone: {html.escape(t['zone'])} · Warmth: {eff}/100 · {len(rows)}/{int(t['capacity'])} seated</p>"
            f"<ul style='margin:0;padding-left:18px;font-size:13px;line-height:1.5;'>{''.join(rows)}</ul></div>"
        )

    metrics = plan.get("metrics") or compute_plan_metrics(plan)
    return (
        "<!doctype html><html><head><meta charset='utf-8'/>"
        "<title>Pangat Printable Table Cards</title></head>"
        "<body style='font-family:system-ui,sans-serif;background:#faf5e8;padding:24px;'>"
        f"<h1 style='margin:0 0 4px;color:#451a03;'>{html.escape(str(plan.get('title', 'Pangat')))} — Printable Table Cards</h1>"
        f"<p style='margin:0 0 18px;color:#78350f;'>Version v{int(plan.get('version', 1))} · "
        f"{len(plan.get('guests', []))} guests · Hard Conflicts: {int(metrics['hard_conflicts'])} · "
        f"Warmth: {int(metrics['warmth_score'])}/100 · Exported via Amazon S3</p>"
        f"<div style='display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px;'>"
        f"{''.join(cards_html)}</div></body></html>"
    )


def _safe_csv_cell(val: Any) -> str:
    s = str(val if val is not None else "")
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def build_csv(plan: dict[str, Any]) -> str:
    """Generate formula-injection-safe CSV seating chart for S3 export."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "table_id", "table_label", "zone", "effective_warmth", "wheelchair_ok",
        "guest_id", "guest_name", "group_name", "tier", "age", "wheelchair", "warmth_need",
    ])
    table_map = {t["id"]: t for t in plan.get("tables", [])}
    assignments = plan.get("assignments", {})
    for g in plan.get("guests", []):
        tid = assignments.get(g["id"], "")
        t = table_map.get(tid, {})
        writer.writerow([
            _safe_csv_cell(tid),
            _safe_csv_cell(t.get("label", "")),
            _safe_csv_cell(t.get("zone", "")),
            _safe_csv_cell(get_effective_warmth(t) if t else ""),
            _safe_csv_cell(t.get("wheelchair_ok", "")),
            _safe_csv_cell(g.get("id", "")),
            _safe_csv_cell(g.get("name", "")),
            _safe_csv_cell(g.get("group_name", "")),
            _safe_csv_cell(g.get("tier", "")),
            _safe_csv_cell(g.get("age", "")),
            _safe_csv_cell(g.get("wheelchair", "")),
            _safe_csv_cell(g.get("warmth_need", "")),
        ])
    return buf.getvalue()
