"""End-to-end local verification suite for Pangat Cloud/API/Step Functions layer.

Runs with zero AWS credentials via stdlib `unittest` (also compatible with `pytest`).
Emulates DynamoDB ConditionExpression optimistic locking, S3 presigned URLs,
Step Functions StartExecution, and CloudWatch PutMetricData.
"""

from __future__ import annotations

import copy
import json
import os
import re
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
INFRA_DIR = ROOT / "infra"
sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("TABLE_NAME", "pangat-table-test")
os.environ.setdefault("EXPORT_BUCKET", "pangat-export-test")
os.environ.setdefault("STATE_MACHINE_ARN", "arn:aws:states:ap-south-1:123456789012:stateMachine:pangat-solver-test")
os.environ.setdefault("CORS_ORIGIN", "*")
os.environ.setdefault("METRICS_NAMESPACE", "Pangat/Solver")

import api  # noqa: E402
import common  # noqa: E402
import selector  # noqa: E402
import worker  # noqa: E402


class _FakeClientError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.response = {"Error": {"Code": code, "Message": message or code}}


class FakeDynamoTable:
    """In-memory DynamoDB emulator enforcing Pangat's ConditionExpression guards."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}

    def get_item(self, Key: dict[str, str], ConsistentRead: bool = False) -> dict[str, Any]:
        item = self.items.get((Key["PK"], Key["SK"]))
        return {"Item": copy.deepcopy(item)} if item is not None else {}

    def put_item(
        self,
        Item: dict[str, Any],
        ConditionExpression: str | None = None,
        ExpressionAttributeNames: dict[str, str] | None = None,
        ExpressionAttributeValues: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = (Item["PK"], Item["SK"])
        existing = self.items.get(key)

        if ConditionExpression == "attribute_not_exists(PK)":
            if existing is not None:
                raise _FakeClientError("ConditionalCheckFailedException", "Item already exists")
        elif ConditionExpression == "#v = :expected":
            attr = (ExpressionAttributeNames or {})["#v"]
            expected = (ExpressionAttributeValues or {})[":expected"]
            if existing is None or existing.get(attr) != expected:
                raise _FakeClientError("ConditionalCheckFailedException", "Version mismatch")
        elif ConditionExpression:
            raise AssertionError(f"Unsupported ConditionExpression in fake DDB: {ConditionExpression}")

        self.items[key] = copy.deepcopy(Item)
        return {}


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict[str, Any]] = {}

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str = "", ContentDisposition: str = "") -> dict[str, Any]:
        self.objects[(Bucket, Key)] = {
            "Body": Body,
            "ContentType": ContentType,
            "ContentDisposition": ContentDisposition,
        }
        return {"ETag": '"fake-etag"'}

    def generate_presigned_url(self, ClientMethod: str, Params: dict[str, Any], ExpiresIn: int = 900) -> str:
        return f"https://{Params['Bucket']}.s3.ap-south-1.amazonaws.com/{Params['Key']}?X-Amz-Expires={ExpiresIn}"


class FakeSfnClient:
    def __init__(self) -> None:
        self.executions: list[dict[str, Any]] = []

    def start_execution(self, stateMachineArn: str, name: str, input: str) -> dict[str, Any]:
        arn = f"arn:aws:states:ap-south-1:123456789012:execution:pangat-solver-test:{name}"
        self.executions.append({
            "stateMachineArn": stateMachineArn,
            "name": name,
            "input": input,
            "input_bytes": len(input.encode("utf-8")),
            "executionArn": arn,
        })
        return {"executionArn": arn}


class FakeCloudWatchClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def put_metric_data(self, Namespace: str, MetricData: list[dict[str, Any]]) -> dict[str, Any]:
        self.calls.append({"Namespace": Namespace, "MetricData": MetricData})
        return {}


def _http_event(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "rawPath": path,
        "requestContext": {"http": {"method": method, "path": path}},
        "body": json.dumps(body) if body is not None else None,
        "isBase64Encoded": False,
    }


def _parse(res: dict[str, Any]) -> dict[str, Any]:
    return json.loads(res["body"]) if res.get("body") else {}


class TestPangatCloudBackend(unittest.TestCase):
    def setUp(self) -> None:
        self.ddb = FakeDynamoTable()
        self.s3 = FakeS3Client()
        self.sfn = FakeSfnClient()
        self.cw = FakeCloudWatchClient()
        common.clear_aws_clients()
        common.set_aws_clients(table=self.ddb, s3=self.s3, sfn=self.sfn, cloudwatch=self.cw)

    def test_health_and_cors_preflight(self) -> None:
        h = api.handler(_http_event("GET", "/health"))
        self.assertEqual(h["statusCode"], 200)
        self.assertEqual(_parse(h)["status"], "ok")
        self.assertIn("Access-Control-Allow-Origin", h["headers"])

        opt = api.handler(_http_event("OPTIONS", "/plans/demo"))
        self.assertEqual(opt["statusCode"], 204)

    def test_auto_seed_matches_frontend_contract(self) -> None:
        res = api.handler(_http_event("GET", "/plans/demo"))
        self.assertEqual(res["statusCode"], 200)
        plan = _parse(res)

        self.assertEqual(plan["id"], "demo")
        self.assertEqual(plan["version"], 1)
        self.assertEqual(len(plan["tables"]), 18)
        self.assertEqual(len(plan["guests"]), 176)
        self.assertEqual(plan["metrics"]["hard_conflicts"], 0)
        self.assertEqual(
            set(plan["metrics"].keys()),
            {
                "hard_conflicts", "capacity_violations", "wheelchair_violations",
                "rival_violations", "warmth_score", "group_cohesion",
                "seated_guests", "total_guests", "solve_ms",
            },
        )
        t08 = next(t for t in plan["tables"] if t["id"] == "T08")
        self.assertEqual((t08["zone"], t08["heater_id"], t08["wheelchair_ok"], t08["x"], t08["z"]), ("patio_heated", "H2", True, 2.5, -1.2))
        self.assertEqual(plan["assignments"]["G014"], "T08")

        res400 = api.handler(_http_event("GET", "/plans/demo400"))
        self.assertEqual(res400["statusCode"], 200)
        p400 = _parse(res400)
        self.assertEqual(len(p400["tables"]), 40)
        self.assertEqual(len(p400["guests"]), 392)
        self.assertEqual(p400["metrics"]["hard_conflicts"], 0)

        res404 = api.handler(_http_event("GET", "/plans/does-not-exist"))
        self.assertEqual(res404["statusCode"], 404)

    def test_optimistic_locking_409_and_mutations(self) -> None:
        plan = _parse(api.handler(_http_event("GET", "/plans/demo")))
        self.assertEqual(plan["version"], 1)

        # Planner A toggles Heater H2 off -> version becomes 2
        res_a = api.handler(_http_event("PUT", "/plans/demo", {
            "expected_version": 1,
            "patch": {"action": "toggle_heater", "heater_id": "H2", "heater_on": False},
        }))
        self.assertEqual(res_a["statusCode"], 200)
        plan_a = _parse(res_a)
        self.assertEqual(plan_a["version"], 2)
        t08 = next(t for t in plan_a["tables"] if t["id"] == "T08")
        self.assertFalse(t08["heater_on"])
        self.assertEqual(common.get_effective_warmth(t08), 25)

        # Planner B tries stale write with expected_version=1 -> HTTP 409 Conflict!
        res_b = api.handler(_http_event("PUT", "/plans/demo", {
            "expected_version": 1,
            "patch": {"action": "add_late_rsvp"},
        }))
        self.assertEqual(res_b["statusCode"], 409)
        err = _parse(res_b)
        self.assertEqual(err["error"], "VERSION_CONFLICT")
        self.assertEqual(err["actual_version"], 2)

        # Planner B retries with fresh version 2 -> succeeds (version 3)
        res_b2 = api.handler(_http_event("PUT", "/plans/demo", {
            "expected_version": 2,
            "patch": {"action": "add_late_rsvp"},
        }))
        self.assertEqual(res_b2["statusCode"], 200)
        plan_b2 = _parse(res_b2)
        self.assertEqual(plan_b2["version"], 3)
        self.assertEqual(len(plan_b2["guests"]), 180)
        self.assertGreaterEqual(plan_b2["metrics"]["wheelchair_violations"], 4)

        # Rival conflict places Rajesh & Vikram together -> rival_violations == 1
        res_c = api.handler(_http_event("PUT", "/plans/demo", {
            "expected_version": 3,
            "patch": {"action": "add_rival_conflict", "guest_a": "G005", "guest_b": "G018"},
        }))
        self.assertEqual(res_c["statusCode"], 200)
        self.assertEqual(_parse(res_c)["metrics"]["rival_violations"], 1)

    def test_full_step_functions_pipeline_demo_chaos(self) -> None:
        _parse(api.handler(_http_event("GET", "/plans/demo")))
        p = _parse(api.handler(_http_event("PUT", "/plans/demo", {
            "expected_version": 1,
            "patch": {"action": "toggle_heater", "heater_id": "H2", "heater_on": False},
        })))
        p = _parse(api.handler(_http_event("PUT", "/plans/demo", {
            "expected_version": p["version"],
            "patch": {"action": "add_late_rsvp"},
        })))
        p = _parse(api.handler(_http_event("PUT", "/plans/demo", {
            "expected_version": p["version"],
            "patch": {"action": "add_rival_conflict", "guest_a": "G005", "guest_b": "G018"},
        })))
        self.assertGreater(p["metrics"]["hard_conflicts"], 0)

        # Stale solve rejected with 409
        stale = api.handler(_http_event("POST", "/plans/demo/solve", {"mode": "delta", "expected_version": 1}))
        self.assertEqual(stale["statusCode"], 409)

        # Start solve -> 202 with URL-safe run_id and compact <2KB SFN pointer payload
        start_res = api.handler(_http_event("POST", "/plans/demo/solve", {"mode": "delta", "expected_version": p["version"]}))
        self.assertEqual(start_res["statusCode"], 202)
        started = _parse(start_res)
        run_id = started["run_id"]
        self.assertNotIn("#", run_id)
        self.assertEqual(len(self.sfn.executions), 1)
        self.assertLess(self.sfn.executions[0]["input_bytes"], 2048)

        sfn_input = json.loads(self.sfn.executions[0]["input"])
        self.assertEqual(len(sfn_input["workers"]), 6)

        # Execute all 6 parallel workers (same contract as SFN Map state)
        worker_results = [
            worker.handler({
                "plan_id": sfn_input["plan_id"],
                "run_id": run_id,
                "mode": sfn_input["mode"],
                "expected_version": sfn_input["expected_version"],
                "worker": w,
            })
            for w in sfn_input["workers"]
        ]
        # Verify Step Functions Map output easily stays under the 256KB limit!
        map_bytes = len(json.dumps(worker_results).encode("utf-8"))
        self.assertLess(map_bytes, 200_000)

        # Run Selector Lambda
        sel_out = selector.handler({
            "plan_id": sfn_input["plan_id"],
            "run_id": run_id,
            "mode": sfn_input["mode"],
            "expected_version": sfn_input["expected_version"],
            "results": worker_results,
        })
        self.assertEqual(sel_out["status"], "DONE")
        self.assertEqual(sel_out["hard_conflicts"], 0)
        self.assertLess(sel_out["delta_churn"], sel_out["naive_churn"] * 0.25)

        # Poll GET /plans/demo/runs/{run_id}
        poll_res = api.handler(_http_event("GET", f"/plans/demo/runs/{run_id}"))
        self.assertEqual(poll_res["statusCode"], 200)
        run_data = _parse(poll_res)
        self.assertEqual(run_data["status"], "DONE")
        self.assertEqual(len(run_data["candidates"]), 6)
        self.assertEqual(sum(1 for c in run_data["candidates"] if c["is_winner"]), 1)
        self.assertEqual(sum(1 for c in run_data["candidates"] if c["is_naive"]), 1)
        self.assertGreater(len(run_data["moved_guests"]), 0)
        self.assertGreater(len(run_data["naive_moved_guests"]), 100)
        for mg in run_data["moved_guests"]:
            self.assertTrue({"guest_id", "name", "from_table", "to_table", "reason", "tier"}.issubset(mg.keys()))

        # CloudWatch custom metrics emitted with all 5 metric names
        self.assertEqual(len(self.cw.calls), 1)
        self.assertEqual(self.cw.calls[0]["Namespace"], "Pangat/Solver")
        names = {m["MetricName"] for m in self.cw.calls[0]["MetricData"]}
        self.assertEqual(names, {"HardConflicts", "WarmthScore", "ChurnGuests", "NaiveChurn", "SolveMs"})

        # Also accept legacy RUN# prefix safely on polling
        poll_prefixed = api.handler(_http_event("GET", f"/plans/demo/runs/RUN#{run_id}"))
        self.assertEqual(poll_prefixed["statusCode"], 200)

    def test_demo400_solves_under_sfn_payload_budget(self) -> None:
        p = _parse(api.handler(_http_event("GET", "/plans/demo400")))
        p = _parse(api.handler(_http_event("PUT", "/plans/demo400", {
            "expected_version": p["version"],
            "patch": {"action": "toggle_heater", "heater_id": "H2", "heater_on": False},
        })))
        started = _parse(api.handler(_http_event("POST", "/plans/demo400/solve", {"mode": "delta", "expected_version": p["version"]})))
        sfn_input = json.loads(self.sfn.executions[-1]["input"])

        worker_results = [
            worker.handler({
                "plan_id": "demo400",
                "run_id": started["run_id"],
                "mode": "delta",
                "expected_version": p["version"],
                "worker": {**w, "steps": 4000},
            })
            for w in sfn_input["workers"]
        ]
        self.assertLess(len(json.dumps(worker_results).encode("utf-8")), 200_000)

        sel_out = selector.handler({
            "plan_id": "demo400",
            "run_id": started["run_id"],
            "mode": "delta",
            "expected_version": p["version"],
            "results": worker_results,
        })
        self.assertEqual(sel_out["status"], "DONE")
        self.assertEqual(sel_out["hard_conflicts"], 0)
        self.assertLess(sel_out["delta_churn"], sel_out["naive_churn"] * 0.25)

    def test_selector_handles_partial_failure_and_stale_race(self) -> None:
        p = _parse(api.handler(_http_event("GET", "/plans/demo")))
        started = _parse(api.handler(_http_event("POST", "/plans/demo/solve", {"mode": "delta", "expected_version": p["version"]})))
        sfn_input = json.loads(self.sfn.executions[-1]["input"])

        results = []
        for idx, w in enumerate(sfn_input["workers"]):
            if idx == 2:
                # Simulate ASL Catch isolating a failed worker
                results.append({**w, "status": "FAILED", "error": "Sandbox.Timedout"})
            else:
                results.append(worker.handler({
                    "plan_id": "demo",
                    "run_id": started["run_id"],
                    "mode": "delta",
                    "expected_version": p["version"],
                    "worker": {**w, "steps": 1500},
                }))

        sel_out = selector.handler({
            "plan_id": "demo",
            "run_id": started["run_id"],
            "mode": "delta",
            "expected_version": p["version"],
            "results": results,
        })
        self.assertEqual(sel_out["status"], "DONE")

        # Now simulate a mid-flight co-planner edit racing against Selector!
        started2 = _parse(api.handler(_http_event("POST", "/plans/demo/solve", {"mode": "delta", "expected_version": sel_out["new_version"]})))
        # Co-planner bumps version while SFN is in flight
        api.handler(_http_event("PUT", "/plans/demo", {
            "expected_version": sel_out["new_version"],
            "patch": {"action": "toggle_heater", "heater_id": "H1", "heater_on": False},
        }))
        w0 = worker.handler({
            "plan_id": "demo",
            "run_id": started2["run_id"],
            "mode": "delta",
            "expected_version": sel_out["new_version"],
            "worker": {**sfn_input["workers"][0], "steps": 1000},
        })
        race_out = selector.handler({
            "plan_id": "demo",
            "run_id": started2["run_id"],
            "mode": "delta",
            "expected_version": sel_out["new_version"],
            "results": [w0],
        })
        self.assertEqual(race_out["status"], "FAILED")
        self.assertEqual(race_out["error"], "STALE_VERSION")

    def test_s3_export_xss_and_csv_injection_safe(self) -> None:
        p = _parse(api.handler(_http_event("GET", "/plans/demo")))
        p = _parse(api.handler(_http_event("PUT", "/plans/demo", {
            "expected_version": p["version"],
            "patch": {
                "action": "add_late_rsvp",
                "guests": [{
                    "id": "G999",
                    "name": "<script>alert(1)</script>=CMD()",
                    "group_id": "GRP99",
                    "group_name": "=HYPERLINK('evil')",
                    "tier": "rsvp_new",
                    "age": 40,
                    "wheelchair": True,
                    "warmth_need": 0.9,
                }],
            },
        })))

        h_res = api.handler(_http_event("POST", "/plans/demo/export", {"format": "html"}))
        self.assertEqual(h_res["statusCode"], 200)
        h_body = _parse(h_res)
        self.assertEqual(h_body["expires_in"], 900)
        self.assertEqual(h_body["format"], "html")
        stored_html = next(v["Body"].decode("utf-8") for k, v in self.s3.objects.items() if k[1].endswith(".html"))
        self.assertNotIn("<script>", stored_html)
        self.assertIn("&lt;script&gt;", stored_html)

        c_res = api.handler(_http_event("POST", "/plans/demo/export", {"format": "csv"}))
        self.assertEqual(c_res["statusCode"], 200)
        stored_csv = next(v["Body"].decode("utf-8") for k, v in self.s3.objects.items() if k[1].endswith(".csv"))
        self.assertIn("'=HYPERLINK('evil')", stored_csv)

    def test_asl_and_sam_template_structure(self) -> None:
        asl_text = (INFRA_DIR / "state_machine.asl.json").read_text(encoding="utf-8")
        asl = json.loads(asl_text)
        self.assertEqual(asl["StartAt"], "RunSolverWorkers")
        map_state = asl["States"]["RunSolverWorkers"]
        self.assertEqual(map_state["Type"], "Map")
        self.assertEqual(map_state["MaxConcurrency"], 6)
        self.assertEqual(map_state["Next"], "SelectBestPlan")
        invoke = map_state["ItemProcessor"]["States"]["InvokeWorkerLambda"]
        self.assertEqual(invoke["Resource"], "${WorkerFunctionArn}")
        self.assertTrue(invoke.get("Retry"))
        self.assertTrue(invoke.get("Catch"))
        self.assertEqual(asl["States"]["SelectBestPlan"]["Resource"], "${SelectorFunctionArn}")

        sam = (INFRA_DIR / "template.yaml").read_text(encoding="utf-8")
        for required in [
            "Transform: AWS::Serverless-2016-10-31",
            "PAY_PER_REQUEST",
            "BlockPublicAcls: true",
            "SSEAlgorithm: AES256",
            "ExpirationInDays: 1",
            "PangatHttpApi:",
            "Path: /plans/{planId}",
            "Path: /plans/{planId}/solve",
            "Path: /plans/{planId}/runs/{runId}",
            "Path: /plans/{planId}/export",
            "Path: /health",
            "Type: STANDARD",
            "cloudwatch:namespace: Pangat/Solver",
            "PangatObservabilityDashboard:",
            "ApiBaseUrl:",
        ]:
            self.assertIn(required, sam, f"Missing '{required}' in infra/template.yaml")
        self.assertFalse(re.search(r"AKIA[0-9A-Z]{16}", sam), "Secret key pattern found in template!")


if __name__ == "__main__":
    unittest.main(verbosity=2)
