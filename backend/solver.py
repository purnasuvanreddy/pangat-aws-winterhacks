"""Pure Python 3.12 multi-start simulated annealing seating optimizer with O(k) delta cost."""

from __future__ import annotations

import hashlib
import json
import math
import random
import time
from typing import Any

HARD_WEIGHT = 10000.0
WARMTH_BASE_WEIGHT = 80.0
GROUP_BASE_WEIGHT = 40.0

WORKER_CONFIGS: list[dict[str, Any]] = [
    {"worker_id": "W0", "label": "Ultra-low churn", "seed": 11, "w_churn": 250.0, "alpha_w": 1.0, "alpha_g": 1.0, "steps": 20000, "mode": "delta"},
    {"worker_id": "W1", "label": "Balanced", "seed": 23, "w_churn": 120.0, "alpha_w": 1.5, "alpha_g": 1.0, "steps": 20000, "mode": "delta"},
    {"worker_id": "W2", "label": "Max Warmth", "seed": 37, "w_churn": 60.0, "alpha_w": 2.0, "alpha_g": 1.2, "steps": 20000, "mode": "delta"},
    {"worker_id": "W3", "label": "Keep Families", "seed": 53, "w_churn": 180.0, "alpha_w": 1.0, "alpha_g": 2.0, "steps": 20000, "mode": "delta"},
    {"worker_id": "W4", "label": "Naive Baseline", "seed": 71, "w_churn": 0.0, "alpha_w": 1.0, "alpha_g": 1.0, "steps": 20000, "mode": "naive"},
    {"worker_id": "W5", "label": "Diversified", "seed": 89, "w_churn": 150.0, "alpha_w": 1.3, "alpha_g": 1.3, "steps": 20000, "mode": "delta"},
]


def effective_warmth(table: dict[str, Any]) -> float:
    """Return effective warmth of a table (heater off drops patio warmth 75 -> 25)."""
    if table.get("zone") == "patio_heated" and not table.get("heater_on", True):
        return 25.0
    return float(table.get("base_warmth", 50.0))


def _init_assignments(
    tables: list[dict[str, Any]],
    guests: list[dict[str, Any]],
    prev_assignments: dict[str, str],
    rng: random.Random,
    mode: str,
) -> list[int]:
    """Initialize guest -> table_idx mapping."""
    n_guests = len(guests)
    n_tables = len(tables)
    t_id_to_idx = {t["id"]: i for i, t in enumerate(tables)}
    occ = [0] * n_tables
    A = [-1] * n_guests

    if mode != "naive" and prev_assignments:
        # Reuse previous assignments for existing guests
        for gi, g in enumerate(guests):
            prev_tid = prev_assignments.get(g["id"])
            if prev_tid is not None and prev_tid in t_id_to_idx:
                ti = t_id_to_idx[prev_tid]
                A[gi] = ti
                occ[ti] += 1

        # Greedy seat any new/unassigned guests (preferring wheelchair_ok & warmth)
        for gi, g in enumerate(guests):
            if A[gi] != -1:
                continue
            best_ti = 0
            best_score = float("inf")
            for ti, t in enumerate(tables):
                cap_pen = 10000.0 if occ[ti] >= t["capacity"] else 0.0
                wc_pen = 10000.0 if (g.get("wheelchair") and not t.get("wheelchair_ok")) else 0.0
                warm_pen = g.get("warmth_need", 0.5) * (100.0 - effective_warmth(t))
                score = cap_pen + wc_pen + warm_pen + rng.random() * 0.1
                if score < best_score:
                    best_score = score
                    best_ti = ti
            A[gi] = best_ti
            occ[best_ti] += 1
        return A

    # Naive / initial mode: random valid capacity-respecting assignment
    order = list(range(n_guests))
    rng.shuffle(order)
    # Place wheelchair guests first onto wheelchair_ok tables when possible
    wc_order = [gi for gi in order if guests[gi].get("wheelchair")]
    other_order = [gi for gi in order if not guests[gi].get("wheelchair")]

    wc_tables = [ti for ti, t in enumerate(tables) if t.get("wheelchair_ok")]
    all_tables = list(range(n_tables))

    for gi in wc_order:
        candidates = [ti for ti in wc_tables if occ[ti] < tables[ti]["capacity"]]
        if not candidates:
            candidates = [ti for ti in all_tables if occ[ti] < tables[ti]["capacity"]]
        if not candidates:
            candidates = all_tables
        ti = rng.choice(candidates)
        A[gi] = ti
        occ[ti] += 1

    for gi in other_order:
        candidates = [ti for ti in all_tables if occ[ti] < tables[ti]["capacity"]]
        if not candidates:
            candidates = all_tables
        ti = rng.choice(candidates)
        A[gi] = ti
        occ[ti] += 1

    return A


def solve_worker(
    tables: list[dict[str, Any]],
    guests: list[dict[str, Any]],
    constraints: list[dict[str, Any]],
    prev_assignments: dict[str, str] | None,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Run incremental simulated annealing for one worker configuration."""
    t_start = time.perf_counter()
    prev_map = prev_assignments or {}
    rng = random.Random(cfg.get("seed", 23))
    is_naive = bool(cfg.get("is_naive", False)) or cfg.get("mode") == "naive"
    mode = "naive" if is_naive else str(cfg.get("mode", "delta"))
    steps = int(cfg.get("steps", 20000))
    w_churn = 0.0 if is_naive else float(cfg.get("w_churn", 120.0))
    alpha_w = float(cfg.get("alpha_w", 1.0))
    alpha_g = float(cfg.get("alpha_g", 1.0))
    w_warmth = WARMTH_BASE_WEIGHT * alpha_w
    w_group = GROUP_BASE_WEIGHT * alpha_g
    h_weight = float(cfg.get("hard_weight", HARD_WEIGHT))

    n_guests = len(guests)
    n_tables = len(tables)
    t_id_to_idx = {t["id"]: i for i, t in enumerate(tables)}
    g_id_to_idx = {g["id"]: i for i, g in enumerate(guests)}

    # Precompute guest & table arrays for fast inner loop
    t_cap = [int(t["capacity"]) for t in tables]
    t_wc = [bool(t.get("wheelchair_ok", False)) for t in tables]
    t_warmth_loss = [(100.0 - effective_warmth(t)) / 100.0 for t in tables]

    g_wc = [bool(g.get("wheelchair", False)) for g in guests]
    g_warm_need = [float(g.get("warmth_need", 0.5)) for g in guests]
    g_prev_ti = [
        t_id_to_idx[prev_map[g["id"]]]
        if (g["id"] in prev_map and prev_map[g["id"]] in t_id_to_idx)
        else -1
        for g in guests
    ]

    # Group indexing
    group_names: dict[str, int] = {}
    g_grp = [0] * n_guests
    for gi, g in enumerate(guests):
        gname = g.get("group_id", f"IND_{gi}")
        if gname not in group_names:
            group_names[gname] = len(group_names)
        g_grp[gi] = group_names[gname]
    n_groups = len(group_names)

    # Rivalry adjacency list (supports both guest_a/guest_b and a/b)
    rivals: list[list[int]] = [[] for _ in range(n_guests)]
    for c in constraints:
        if c.get("type", "separate") != "separate":
            continue
        ga = c.get("guest_a") or c.get("a")
        gb = c.get("guest_b") or c.get("b")
        ai = g_id_to_idx.get(ga) if ga else None
        bi = g_id_to_idx.get(gb) if gb else None
        if ai is not None and bi is not None and ai != bi:
            rivals[ai].append(bi)
            rivals[bi].append(ai)

    # 1. Initialize assignment
    A = _init_assignments(tables, guests, prev_map, rng, mode=mode)
    occ = [0] * n_tables
    grp_t_cnt = [[0] * n_tables for _ in range(n_groups)]
    grp_distinct = [0] * n_groups

    for gi, ti in enumerate(A):
        occ[ti] += 1
        grp = g_grp[gi]
        if grp_t_cnt[grp][ti] == 0:
            grp_distinct[grp] += 1
        grp_t_cnt[grp][ti] += 1

    # Compute initial total cost
    h_cap = sum(max(0, occ[ti] - t_cap[ti]) for ti in range(n_tables))
    h_wc = sum(1 for gi in range(n_guests) if g_wc[gi] and not t_wc[A[gi]])
    h_sep = 0
    for gi in range(n_guests):
        ti = A[gi]
        for rj in rivals[gi]:
            if rj > gi and A[rj] == ti:
                h_sep += 1
    s_warmth = sum(g_warm_need[gi] * t_warmth_loss[A[gi]] for gi in range(n_guests))
    s_group = sum(max(0, grp_distinct[gr] - 1) for gr in range(n_groups))
    s_churn = sum(1 for gi in range(n_guests) if g_prev_ti[gi] != -1 and A[gi] != g_prev_ti[gi])

    cur_cost = (
        h_weight * (h_cap + h_wc + h_sep)
        + w_warmth * s_warmth
        + w_group * s_group
        + w_churn * s_churn
    )
    best_A = list(A)
    best_cost = cur_cost

    # 2. Simulated Annealing loop
    T = 500.0
    cool = (0.5 / 500.0) ** (1.0 / max(1, steps))

    for _ in range(steps):
        if n_tables <= 1 or n_guests <= 1:
            break

        if rng.random() < 0.55:
            # Single move: relocate 1 guest to another table with space (or any if none)
            gi = rng.randrange(n_guests)
            t_from = A[gi]
            t_to = rng.randrange(n_tables - 1)
            if t_to >= t_from:
                t_to += 1

            # O(1) - O(k) delta cost
            d_cap = (
                (max(0, occ[t_from] - 1 - t_cap[t_from]) - max(0, occ[t_from] - t_cap[t_from]))
                + (max(0, occ[t_to] + 1 - t_cap[t_to]) - max(0, occ[t_to] - t_cap[t_to]))
            )
            d_wc = 0
            if g_wc[gi]:
                d_wc = (0 if t_wc[t_to] else 1) - (0 if t_wc[t_from] else 1)

            d_sep = 0
            for rj in rivals[gi]:
                rt = A[rj]
                if rt == t_from:
                    d_sep -= 1
                elif rt == t_to:
                    d_sep += 1

            d_warm = g_warm_need[gi] * (t_warmth_loss[t_to] - t_warmth_loss[t_from])

            grp = g_grp[gi]
            old_dist = grp_distinct[grp]
            new_dist = old_dist
            if grp_t_cnt[grp][t_from] == 1:
                new_dist -= 1
            if grp_t_cnt[grp][t_to] == 0:
                new_dist += 1
            d_grp = max(0, new_dist - 1) - max(0, old_dist - 1)

            p_ti = g_prev_ti[gi]
            d_churn = 0
            if p_ti != -1:
                d_churn = (1 if t_to != p_ti else 0) - (1 if t_from != p_ti else 0)

            delta = (
                h_weight * (d_cap + d_wc + d_sep)
                + w_warmth * d_warm
                + w_group * d_grp
                + w_churn * d_churn
            )

            if delta <= 0.0 or rng.random() < math.exp(-delta / T):
                A[gi] = t_to
                occ[t_from] -= 1
                occ[t_to] += 1
                grp_t_cnt[grp][t_from] -= 1
                grp_t_cnt[grp][t_to] += 1
                grp_distinct[grp] = new_dist
                cur_cost += delta
                if cur_cost < best_cost:
                    best_cost = cur_cost
                    best_A = list(A)
        else:
            # Swap move: swap 2 guests across different tables
            g1 = rng.randrange(n_guests)
            g2 = rng.randrange(n_guests - 1)
            if g2 >= g1:
                g2 += 1
            t1 = A[g1]
            t2 = A[g2]
            if t1 == t2:
                T *= cool
                continue

            d_wc = 0
            if g_wc[g1]:
                d_wc += (0 if t_wc[t2] else 1) - (0 if t_wc[t1] else 1)
            if g_wc[g2]:
                d_wc += (0 if t_wc[t1] else 1) - (0 if t_wc[t2] else 1)

            d_sep = 0
            for rj in rivals[g1]:
                if rj == g2:
                    continue
                rt = A[rj]
                if rt == t1:
                    d_sep -= 1
                elif rt == t2:
                    d_sep += 1
            for rj in rivals[g2]:
                if rj == g1:
                    continue
                rt = A[rj]
                if rt == t2:
                    d_sep -= 1
                elif rt == t1:
                    d_sep += 1

            d_warm = (
                g_warm_need[g1] * (t_warmth_loss[t2] - t_warmth_loss[t1])
                + g_warm_need[g2] * (t_warmth_loss[t1] - t_warmth_loss[t2])
            )

            grp1 = g_grp[g1]
            grp2 = g_grp[g2]
            if grp1 == grp2:
                d_grp = 0
                new_dist1 = grp_distinct[grp1]
                new_dist2 = grp_distinct[grp2]
            else:
                old1 = grp_distinct[grp1]
                new_dist1 = old1 - (1 if grp_t_cnt[grp1][t1] == 1 else 0) + (1 if grp_t_cnt[grp1][t2] == 0 else 0)
                old2 = grp_distinct[grp2]
                new_dist2 = old2 - (1 if grp_t_cnt[grp2][t2] == 1 else 0) + (1 if grp_t_cnt[grp2][t1] == 0 else 0)
                d_grp = (max(0, new_dist1 - 1) - max(0, old1 - 1)) + (max(0, new_dist2 - 1) - max(0, old2 - 1))

            d_churn = 0
            p1 = g_prev_ti[g1]
            if p1 != -1:
                d_churn += (1 if t2 != p1 else 0) - (1 if t1 != p1 else 0)
            p2 = g_prev_ti[g2]
            if p2 != -1:
                d_churn += (1 if t1 != p2 else 0) - (1 if t2 != p2 else 0)

            delta = (
                h_weight * (d_wc + d_sep)
                + w_warmth * d_warm
                + w_group * d_grp
                + w_churn * d_churn
            )

            if delta <= 0.0 or rng.random() < math.exp(-delta / T):
                A[g1] = t2
                A[g2] = t1
                if grp1 != grp2:
                    grp_t_cnt[grp1][t1] -= 1
                    grp_t_cnt[grp1][t2] += 1
                    grp_distinct[grp1] = new_dist1
                    grp_t_cnt[grp2][t2] -= 1
                    grp_t_cnt[grp2][t1] += 1
                    grp_distinct[grp2] = new_dist2
                cur_cost += delta
                if cur_cost < best_cost:
                    best_cost = cur_cost
                    best_A = list(A)

        T *= cool

    solve_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
    return _package_metrics(best_A, tables, guests, constraints, prev_map, cfg, best_cost, solve_ms)


def _package_metrics(
    best_A: list[int],
    tables: list[dict[str, Any]],
    guests: list[dict[str, Any]],
    constraints: list[dict[str, Any]],
    prev_map: dict[str, str],
    cfg: dict[str, Any],
    best_cost: float,
    solve_ms: float,
) -> dict[str, Any]:
    """Compute exact final metrics, moved_guests diffs, and deterministic hash."""
    n_tables = len(tables)
    n_guests = len(guests)
    g_id_to_idx = {g["id"]: i for i, g in enumerate(guests)}

    occ = [0] * n_tables
    for ti in best_A:
        occ[ti] += 1

    h_cap = sum(max(0, occ[ti] - int(tables[ti]["capacity"])) for ti in range(n_tables))
    h_wc = sum(
        1
        for gi in range(n_guests)
        if guests[gi].get("wheelchair") and not tables[best_A[gi]].get("wheelchair_ok")
    )
    h_sep = 0
    for c in constraints:
        if c.get("type", "separate") != "separate":
            continue
        ga = c.get("guest_a") or c.get("a")
        gb = c.get("guest_b") or c.get("b")
        ai = g_id_to_idx.get(ga) if ga else None
        bi = g_id_to_idx.get(gb) if gb else None
        if ai is not None and bi is not None and best_A[ai] == best_A[bi]:
            h_sep += 1

    hard_conflicts = h_cap + h_wc + h_sep

    # Normalized warmth score 0..100 (higher = warmer)
    total_need = sum(float(g.get("warmth_need", 0.5)) for g in guests) or 1.0
    weighted_warmth = sum(
        float(guests[gi].get("warmth_need", 0.5)) * effective_warmth(tables[best_A[gi]])
        for gi in range(n_guests)
    )
    warmth_score = round(weighted_warmth / total_need)

    assignments: dict[str, str] = {}
    moved_guests: list[dict[str, str]] = []

    for gi, g in enumerate(guests):
        gid = g["id"]
        to_table = tables[best_A[gi]]["id"]
        assignments[gid] = to_table
        from_table = prev_map.get(gid)
        if from_table is not None and from_table != to_table:
            t_from_obj = next((t for t in tables if t["id"] == from_table), None)
            t_to_obj = tables[best_A[gi]]
            if t_from_obj and t_from_obj.get("zone") == "patio_heated" and not t_from_obj.get("heater_on", True):
                reason = f"Heater {t_from_obj.get('heater_id', 'H2')} off → {t_to_obj['label']} ({int(effective_warmth(t_to_obj))} warmth)"
            elif g.get("wheelchair"):
                reason = f"Wheelchair ramp access → {t_to_obj['label']}"
            else:
                reason = f"Rebalanced for warmth & rival separation → {t_to_obj['label']}"
            moved_guests.append(
                {
                    "guest_id": gid,
                    "name": g["name"],
                    "from_table": from_table,
                    "to_table": to_table,
                    "reason": reason,
                }
            )

    digest = hashlib.sha256(json.dumps(assignments, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    is_naive = bool(cfg.get("is_naive", False)) or cfg.get("mode") == "naive"

    # Group cohesion percentage (100 = zero split families)
    grp_tables: dict[str, set[int]] = {}
    for gi, g in enumerate(guests):
        grp_tables.setdefault(str(g.get("group_id", f"IND_{gi}")), set()).add(best_A[gi])
    split_groups = sum(max(0, len(ts) - 1) for ts in grp_tables.values())
    group_cohesion = max(0, min(100, round(100 - (split_groups * 100 / max(1, len(guests))))))

    return {
        "worker_id": cfg.get("worker_id", "W1"),
        "label": cfg.get("label", "Balanced"),
        "seed": int(cfg.get("seed", 23)),
        "w_churn": 0 if is_naive else int(cfg.get("w_churn", 120)),
        "alpha_w": float(cfg.get("alpha_w", 1.0)),
        "alpha_g": float(cfg.get("alpha_g", 1.0)),
        "is_naive": is_naive,
        "status": "DONE",
        "mode": cfg.get("mode", "delta"),
        "cost": int(round(best_cost)),
        "hard_conflicts": hard_conflicts,
        "h_cap": h_cap,
        "h_wc": h_wc,
        "h_sep": h_sep,
        "warmth_score": warmth_score,
        "group_cohesion": group_cohesion,
        "churn": len(moved_guests),
        "moved_guests": moved_guests,
        "assignments": assignments,
        "solve_ms": max(1, int(round(solve_ms))),
        "output_hash": digest,
    }


def run_portfolio(
    plan: dict[str, Any],
    mode: str = "delta",
    steps: int = 20000,
) -> dict[str, Any]:
    """Run all 6 worker configurations locally and select the best feasible delta plan vs W4 naive."""
    tables = plan["tables"]
    guests = plan["guests"]
    constraints = plan["constraints"]
    prev_assignments = plan.get("assignments") or {}

    candidates = []
    for base_cfg in WORKER_CONFIGS:
        cfg = dict(base_cfg)
        cfg["steps"] = steps
        if mode == "initial":
            cfg["mode"] = "naive" if cfg["worker_id"] == "W4" else "initial"
        res = solve_worker(tables, guests, constraints, prev_assignments, cfg)
        candidates.append(res)

    w4_naive = next(c for c in candidates if c["worker_id"] == "W4")
    delta_candidates = [c for c in candidates if c["worker_id"] != "W4"]
    feasible = [c for c in delta_candidates if c["hard_conflicts"] == 0]
    winner = min(feasible or delta_candidates, key=lambda c: c["cost"])

    return {
        "status": "DONE",
        "mode": mode,
        "winner_worker": winner["worker_id"],
        "hard_conflicts": winner["hard_conflicts"],
        "warmth_score": winner["warmth_score"],
        "delta_churn": winner["churn"],
        "naive_churn": w4_naive["churn"],
        "moved_guests": winner["moved_guests"],
        "naive_moved_guests": w4_naive["moved_guests"],
        "assignments": winner["assignments"],
        "solve_ms": max(c["solve_ms"] for c in candidates),
        "candidates": [
            {
                "worker_id": c["worker_id"],
                "label": c["label"],
                "cost": c["cost"],
                "hard_conflicts": c["hard_conflicts"],
                "warmth_score": c["warmth_score"],
                "churn": c["churn"],
                "solve_ms": c["solve_ms"],
            }
            for c in candidates
        ],
    }
