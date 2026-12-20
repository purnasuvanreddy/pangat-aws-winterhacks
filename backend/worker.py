"""Pangat Parallel Solver Worker Lambda (invoked 6x by AWS Step Functions Map state).

Design contract:
- Receives compact <2KB pointer payload: { plan_id, run_id, mode, expected_version, worker }.
- Reads PLAN#<plan_id>/META from DynamoDB using read-only IAM.
- Automatically delegates to Teammate 2's `solver.solve_worker(...)` when `backend/solver.py`
  is present; otherwise uses the built-in pure-Python 3.12 incremental simulated annealing
  engine implementing Page 5's exact multi-objective cost function so the stack deploys
  and executes end-to-end immediately with zero native C dependencies.
"""

from __future__ import annotations

import math
import random
import time
from typing import Any

from common import (
    compute_plan_metrics,
    from_ddb,
    get_dynamodb_table,
    get_effective_warmth,
    log_event,
)

# Multi-objective weights matching Blueprint Page 5.
_HARD_PENALTY = 10_000.0
_WARMTH_BASE_W = 80.0
_GROUP_BASE_W = 40.0


def _solve_fallback_sa(
    tables: list[dict[str, Any]],
    guests: list[dict[str, Any]],
    constraints: list[dict[str, Any]],
    prev_assignments: dict[str, str],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Pure-Python simulated annealing with O(k) incremental delta cost evaluation."""
    t0 = time.perf_counter()
    rng = random.Random(int(cfg["seed"]))
    mode = str(cfg.get("mode", "delta"))
    is_naive = bool(cfg.get("is_naive", False))
    w_churn = 0.0 if is_naive else float(cfg.get("w_churn", 120.0))
    alpha_w = float(cfg.get("alpha_w", 1.0))
    alpha_g = float(cfg.get("alpha_g", 1.0))

    table_ids = [t["id"] for t in tables]
    table_map = {t["id"]: t for t in tables}
    eff_warmth = {t["id"]: get_effective_warmth(t) for t in tables}
    capacity = {t["id"]: int(t["capacity"]) for t in tables}
    wc_ok = {t["id"]: bool(t["wheelchair_ok"]) for t in tables}

    guest_map = {g["id"]: g for g in guests}
    guest_ids = [g["id"] for g in guests]
    g_wc = {g["id"]: bool(g.get("wheelchair")) for g in guests}
    g_need = {g["id"]: float(g.get("warmth_need", 0.5)) for g in guests}
    g_group = {g["id"]: str(g.get("group_id", "GRP00")) for g in guests}

    rivals: dict[str, list[str]] = {gid: [] for gid in guest_ids}
    for c in constraints:
        a, b = c.get("guest_a"), c.get("guest_b")
        if a in rivals and b in rivals and a != b:
            rivals[a].append(b)
            rivals[b].append(a)

    # 1. Initialize assignments
    assignments: dict[str, str] = {}
    occ: dict[str, int] = {tid: 0 for tid in table_ids}
    if is_naive or mode == "initial":
        # Full unconstrained shuffle for W4 naive baseline (and initial random start).
        shuffled = list(guest_ids)
        rng.shuffle(shuffled)
        if is_naive:
            # Spread uniformly across all tables regardless of previous seating so W4 reflects real naive churn.
            for gid in shuffled:
                open_tables = [tid for tid in table_ids if occ[tid] < capacity[tid]]
                tid = rng.choice(open_tables) if open_tables else rng.choice(table_ids)
                assignments[gid] = tid
                occ[tid] += 1
        else:
            warm_ramp = sorted([tid for tid in table_ids if wc_ok[tid]], key=lambda x: -eff_warmth[x])
            warm_all = sorted(table_ids, key=lambda x: -eff_warmth[x])
            for gid in shuffled:
                pool = warm_ramp if g_wc[gid] else warm_all
                target = next((tid for tid in pool if occ[tid] < capacity[tid]), table_ids[0])
                assignments[gid] = target
                occ[target] += 1
    else:
        # Delta mode: keep every existing valid seat untouched to minimize churn!
        for gid in guest_ids:
            prev_tid = prev_assignments.get(gid)
            if prev_tid and prev_tid in table_map:
                assignments[gid] = prev_tid
                occ[prev_tid] += 1
        # Greedily place unseated new RSVPs into best feasible open table.
        warm_ramp = sorted([tid for tid in table_ids if wc_ok[tid]], key=lambda x: -eff_warmth[x])
        warm_all = sorted(table_ids, key=lambda x: -eff_warmth[x])
        for gid in guest_ids:
            if gid in assignments:
                continue
            pool = warm_ramp if g_wc[gid] else warm_all
            target = next((tid for tid in pool if occ[tid] < capacity[tid]), None)
            if target is None:
                target = next((tid for tid in table_ids if occ[tid] < capacity[tid]), table_ids[0])
            assignments[gid] = target
            occ[target] += 1

    # Track group -> {table_id: count} for O(1) incremental group-split deltas.
    grp_tbl_counts: dict[str, dict[str, int]] = {}
    for gid, tid in assignments.items():
        grp = g_group[gid]
        d = grp_tbl_counts.setdefault(grp, {})
        d[tid] = d.get(tid, 0) + 1

    def guest_local_cost(gid: str, tid: str, cur_occ_tid: int) -> float:
        cost = 0.0
        if g_wc[gid] and not wc_ok[tid]:
            cost += _HARD_PENALTY
        if cur_occ_tid > capacity[tid]:
            cost += _HARD_PENALTY
        # Soft warmth penalty
        cost += _WARMTH_BASE_W * alpha_w * g_need[gid] * ((100.0 - eff_warmth[tid]) / 100.0)
        # Delta churn penalty (against previous seated table)
        prev_tid = prev_assignments.get(gid)
        if w_churn > 0 and prev_tid and prev_tid != tid:
            cost += w_churn
        return cost

    def single_move_delta(gid: str, src: str, dst: str) -> float:
        d = 0.0
        # Capacity overflow change
        old_ov = max(0, occ[src] - capacity[src]) + max(0, occ[dst] - capacity[dst])
        new_ov = max(0, occ[src] - 1 - capacity[src]) + max(0, occ[dst] + 1 - capacity[dst])
        d += _HARD_PENALTY * (new_ov - old_ov)

        # Wheelchair violation change
        if g_wc[gid]:
            d += _HARD_PENALTY * ((0 if wc_ok[dst] else 1) - (0 if wc_ok[src] else 1))

        # Rival separation violation change (only check this guest's rivals!)
        for r_id in rivals[gid]:
            rt = assignments[r_id]
            if rt == dst:
                d += _HARD_PENALTY
            if rt == src:
                d -= _HARD_PENALTY

        # Warmth penalty change
        d += _WARMTH_BASE_W * alpha_w * g_need[gid] * ((eff_warmth[src] - eff_warmth[dst]) / 100.0)

        # Group split change (number of distinct tables used by group)
        grp_counts = grp_tbl_counts[g_group[gid]]
        old_splits = max(0, len(grp_counts) - 1)
        new_len = len(grp_counts)
        if grp_counts.get(src, 0) == 1:
            new_len -= 1
        if grp_counts.get(dst, 0) == 0:
            new_len += 1
        new_splits = max(0, new_len - 1)
        d += _GROUP_BASE_W * alpha_g * (new_splits - old_splits)

        # Churn change
        prev_tid = prev_assignments.get(gid)
        if w_churn > 0 and prev_tid:
            old_ch = 1.0 if src != prev_tid else 0.0
            new_ch = 1.0 if dst != prev_tid else 0.0
            d += w_churn * (new_ch - old_ch)
        return d

    def apply_single(gid: str, src: str, dst: str) -> None:
        assignments[gid] = dst
        occ[src] -= 1
        occ[dst] += 1
        gc = grp_tbl_counts[g_group[gid]]
        gc[src] -= 1
        if gc[src] <= 0:
            del gc[src]
        gc[dst] = gc.get(dst, 0) + 1

    def total_cost() -> float:
        ov = sum(max(0, occ[tid] - capacity[tid]) for tid in table_ids)
        wc_v = sum(1 for gid, tid in assignments.items() if g_wc[gid] and not wc_ok[tid])
        sep_v = sum(
            1
            for c in constraints
            if c.get("guest_a") in assignments
            and c.get("guest_b") in assignments
            and assignments[c["guest_a"]] == assignments[c["guest_b"]]
        )
        warm_s = sum(g_need[gid] * ((100.0 - eff_warmth[tid]) / 100.0) for gid, tid in assignments.items())
        grp_s = sum(max(0, len(d) - 1) for d in grp_tbl_counts.values())
        ch_s = (
            sum(1 for gid, tid in assignments.items() if gid in prev_assignments and prev_assignments[gid] != tid)
            if w_churn > 0
            else 0
        )
        return (
            _HARD_PENALTY * (ov + wc_v + sep_v)
            + _WARMTH_BASE_W * alpha_w * warm_s
            + _GROUP_BASE_W * alpha_g * grp_s
            + w_churn * ch_s
        )

    # 2. Fast targeted repair pass for hard conflicts (wheelchair, rival, overflow, cold seniors)
    #    Before SA, so delta workers immediately resolve critical issues with minimal moves.
    warm_ramp_sorted = sorted([tid for tid in table_ids if wc_ok[tid]], key=lambda x: -eff_warmth[x])
    warm_all_sorted = sorted(table_ids, key=lambda x: -eff_warmth[x])
    cool_all_sorted = list(reversed(warm_all_sorted))

    def _safe_for_rivals(gid: str, tid: str) -> bool:
        return all(assignments[r_id] != tid for r_id in rivals[gid])

    def _find_swap_partner(target_tid: str, need_not_wc: bool = True, exclude_gid: str = "", cur_tid: str = "") -> str | None:
        # Prefer young/family guest with low warmth need.
        candidates = [
            ogid for ogid, otid in assignments.items()
            if otid == target_tid
            and ogid != exclude_gid
            and (not need_not_wc or not g_wc[ogid])
            and guest_map[ogid].get("tier") == "family"
            and (not cur_tid or _safe_for_rivals(ogid, cur_tid))
        ]
        if candidates:
            candidates.sort(key=lambda x: g_need[x])
            return candidates[0]
        return None

    # Wheelchair hard violations + cold seniors on dead heaters
    priority_gids = [
        gid for gid in guest_ids
        if (g_wc[gid] and (not wc_ok[assignments[gid]] or eff_warmth[assignments[gid]] < 60))
        or (guest_map[gid].get("tier") == "senior" and eff_warmth[assignments[gid]] < 50)
    ]
    if is_naive:
        priority_gids = []  # Let SA handle W4 freely so naive churn remains authentic!

    for gid in priority_gids:
        cur_tid = assignments[gid]
        pool = warm_ramp_sorted if g_wc[gid] else warm_all_sorted
        if g_wc[gid] and wc_ok[cur_tid] and eff_warmth[cur_tid] >= 60:
            continue
        if not g_wc[gid] and eff_warmth[cur_tid] >= 50:
            continue

        # Try open warm seat first (1 move)
        open_tid = next(
            (tid for tid in pool if tid != cur_tid and occ[tid] < capacity[tid] and eff_warmth[tid] >= 75 and _safe_for_rivals(gid, tid)),
            None,
        )
        if open_tid:
            apply_single(gid, cur_tid, open_tid)
            continue

        # Otherwise swap with a low-warmth-need family guest at a warm (ramp if needed) table (2 moves)
        for tid in pool:
            if tid == cur_tid or eff_warmth[tid] < 75 or not _safe_for_rivals(gid, tid):
                continue
            partner = _find_swap_partner(tid, exclude_gid=gid, cur_tid=cur_tid)
            if partner:
                apply_single(gid, cur_tid, tid)
                apply_single(partner, tid, cur_tid)
                break

    # Fix any remaining capacity overflow
    if not is_naive:
        for tid in list(table_ids):
            while occ[tid] > capacity[tid]:
                movers = [
                    gid for gid, t in assignments.items()
                    if t == tid and not g_wc[gid] and guest_map[gid].get("tier") == "family"
                ] or [gid for gid, t in assignments.items() if t == tid and not g_wc[gid]]
                if not movers:
                    break
                gid = movers[0]
                dst = next(
                    (ot for ot in cool_all_sorted if occ[ot] < capacity[ot] and _safe_for_rivals(gid, ot)),
                    next((ot for ot in table_ids if occ[ot] < capacity[ot]), None),
                )
                if not dst:
                    break
                apply_single(gid, tid, dst)

    # Fix any rival separation violations
    if not is_naive:
        for c in constraints:
            a, b = c.get("guest_a"), c.get("guest_b")
            if a in assignments and b in assignments and assignments[a] == assignments[b]:
                ta = assignments[a]
                pool = warm_ramp_sorted if g_wc[b] else warm_all_sorted
                dst = next(
                    (tid for tid in pool if tid != ta and occ[tid] < capacity[tid] and _safe_for_rivals(b, tid)),
                    None,
                )
                if dst:
                    apply_single(b, ta, dst)
                else:
                    for tid in pool:
                        if tid == ta or not _safe_for_rivals(b, tid):
                            continue
                        partner = _find_swap_partner(tid, exclude_gid=b, cur_tid=ta)
                        if partner:
                            apply_single(b, ta, tid)
                            apply_single(partner, tid, ta)
                            break

    # 3. Simulated Annealing refinement (incremental O(k) delta cost!)
    steps = int(cfg.get("steps", 10_000 if not is_naive else 14_000))
    cur_cost = total_cost()
    best_assignments = dict(assignments)
    best_cost = cur_cost

    # Cooler start in delta mode preserves valid seats and respects W_churn cleanly!
    t_start = 420.0 if (is_naive or mode == "initial") else 45.0
    t_end = 0.5
    cool = (t_end / t_start) ** (1.0 / max(1, steps))
    temp = t_start

    for _ in range(steps):
        gid = guest_ids[rng.randrange(len(guest_ids))]
        src = assignments[gid]
        if rng.random() < 0.58:
            dst = table_ids[rng.randrange(len(table_ids))]
            if dst == src:
                temp *= cool
                continue
            delta = single_move_delta(gid, src, dst)
            if delta <= 0.0 or rng.random() < math.exp(-min(50.0, delta / temp)):
                apply_single(gid, src, dst)
                cur_cost += delta
                if cur_cost < best_cost:
                    best_cost = cur_cost
                    best_assignments = dict(assignments)
        else:
            ogid = guest_ids[rng.randrange(len(guest_ids))]
            dst = assignments[ogid]
            if ogid == gid or dst == src:
                temp *= cool
                continue
            # Swap = apply move 1, evaluate move 2 cleanly (exact delta!)
            d1 = single_move_delta(gid, src, dst)
            apply_single(gid, src, dst)
            d2 = single_move_delta(ogid, dst, src)
            delta = d1 + d2
            if delta <= 0.0 or rng.random() < math.exp(-min(50.0, delta / temp)):
                apply_single(ogid, dst, src)
                cur_cost += delta
                if cur_cost < best_cost:
                    best_cost = cur_cost
                    best_assignments = dict(assignments)
            else:
                apply_single(gid, dst, src)
        temp *= cool

    solve_ms = max(1, int((time.perf_counter() - t0) * 1000))
    plan_view = {
        "tables": tables,
        "guests": guests,
        "constraints": constraints,
        "assignments": best_assignments,
    }
    metrics = compute_plan_metrics(plan_view, solve_ms=solve_ms)
    churn = sum(
        1 for gid, tid in best_assignments.items()
        if gid in prev_assignments and prev_assignments[gid] != tid
    )

    return {
        "worker_id": cfg["worker_id"],
        "label": cfg["label"],
        "seed": int(cfg["seed"]),
        "w_churn": int(cfg.get("w_churn", 0)),
        "alpha_w": float(alpha_w),
        "alpha_g": float(alpha_g),
        "is_naive": is_naive,
        "status": "DONE",
        "hard_conflicts": metrics["hard_conflicts"],
        "warmth_score": metrics["warmth_score"],
        "group_cohesion": metrics["group_cohesion"],
        "churn": int(churn),
        "cost": int(round(best_cost)),
        "solve_ms": solve_ms,
        "assignments": best_assignments,
    }


def _invoke_solver(
    tables: list[dict[str, Any]],
    guests: list[dict[str, Any]],
    constraints: list[dict[str, Any]],
    prev_assignments: dict[str, str],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Prefer Teammate 2's `solver.solve_worker` if merged; fall back to built-in SA engine."""
    try:
        import solver  # type: ignore

        if hasattr(solver, "solve_worker"):
            return solver.solve_worker(tables, guests, constraints, prev_assignments, cfg)
    except ImportError:
        pass
    return _solve_fallback_sa(tables, guests, constraints, prev_assignments, cfg)


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    """AWS Lambda entrypoint invoked in parallel by Step Functions Map state."""
    plan_id = event["plan_id"]
    run_id = event["run_id"]
    mode = event.get("mode", "delta")
    worker_cfg = dict(event["worker"])
    worker_cfg["mode"] = mode

    # Allow direct plan injection for pure local tests; in AWS load from DynamoDB.
    plan = event.get("plan")
    if plan is None:
        table = get_dynamodb_table()
        raw = table.get_item(Key={"PK": f"PLAN#{plan_id}", "SK": "META"}, ConsistentRead=True).get("Item")
        if not raw:
            raise RuntimeError(f"PLAN#{plan_id}/META not found in DynamoDB.")
        plan = from_ddb(raw)

    prev_assignments = dict(plan.get("assignments") or {})
    result = _invoke_solver(
        plan.get("tables", []),
        plan.get("guests", []),
        plan.get("constraints", []),
        prev_assignments,
        worker_cfg,
    )
    log_event(
        "INFO",
        "worker_complete",
        plan_id=plan_id,
        run_id=run_id,
        worker_id=result.get("worker_id"),
        hard_conflicts=result.get("hard_conflicts"),
        warmth_score=result.get("warmth_score"),
        churn=result.get("churn"),
        solve_ms=result.get("solve_ms"),
    )
    return result
