"""Automated verification suite for Pangat constraint solver (pytest & unittest compatible)."""

from __future__ import annotations

import copy
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.seed_data import get_seed_plan, make_late_rsvp_guests
from backend.solver import WORKER_CONFIGS, run_portfolio, solve_worker


class TestPangatSolver(unittest.TestCase):
    """Core correctness, performance, churn-ratio, and determinism tests."""

    def test_180_guest_initial_solve(self) -> None:
        """180-guest initial solve -> hard_conflicts == 0 in < 1.5s."""
        plan = get_seed_plan("demo")
        t0 = time.perf_counter()
        res = run_portfolio(plan, mode="initial", steps=20000)
        elapsed = time.perf_counter() - t0

        self.assertEqual(res["hard_conflicts"], 0)
        self.assertEqual(len(res["assignments"]), 180)
        self.assertLess(elapsed, 1.5)

    def test_400_guest_chaos_solve(self) -> None:
        """400-guest chaos test (12 rival pairs, 14 wheelchairs) -> 0 violations in < 2.0s."""
        plan = get_seed_plan("demo400")
        wheelchairs = [g for g in plan["guests"] if g["wheelchair"]]
        self.assertEqual(len(wheelchairs), 14)
        self.assertEqual(len(plan["constraints"]), 12)

        t0 = time.perf_counter()
        res = run_portfolio(plan, mode="initial", steps=20000)
        elapsed = time.perf_counter() - t0

        self.assertEqual(res["hard_conflicts"], 0)
        self.assertEqual(len(res["assignments"]), 400)
        self.assertLess(elapsed, 2.0)

    def test_kill_heater_h2_delta_churn_ratio(self) -> None:
        """Kill Heater #2 + 4 late RSVPs -> 0 hard conflicts & delta_churn < 0.15 * naive_churn."""
        plan = get_seed_plan("demo")
        init_res = run_portfolio(plan, mode="initial", steps=20000)
        plan["assignments"] = init_res["assignments"]

        mutated = copy.deepcopy(plan)
        for table in mutated["tables"]:
            if table.get("heater_id") == "H2":
                table["heater_on"] = False
        mutated["guests"].extend(make_late_rsvp_guests(181, 4))

        delta_res = run_portfolio(mutated, mode="delta", steps=20000)

        self.assertEqual(delta_res["hard_conflicts"], 0)
        self.assertGreater(delta_res["naive_churn"], 0)
        self.assertLess(delta_res["delta_churn"], 0.15 * delta_res["naive_churn"])
        self.assertEqual(len(delta_res["moved_guests"]), delta_res["delta_churn"])

    def test_same_seed_determinism(self) -> None:
        """Same-seed determinism test -> identical output hash."""
        plan = get_seed_plan("demo")
        cfg = dict(WORKER_CONFIGS[1])  # W1 Balanced, seed=23

        res1 = solve_worker(plan["tables"], plan["guests"], plan["constraints"], {}, cfg)
        res2 = solve_worker(plan["tables"], plan["guests"], plan["constraints"], {}, cfg)

        self.assertEqual(res1["output_hash"], res2["output_hash"])
        self.assertEqual(res1["assignments"], res2["assignments"])


if __name__ == "__main__":
    unittest.main()
