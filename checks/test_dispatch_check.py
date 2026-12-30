"""Offline regressions for the dispatch snapshot reader. All identities are fictitious."""

import copy
import itertools
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

if __package__:
    from . import dispatch_check as dc
else:
    import dispatch_check as dc


def attempt(key="C", parent=None, status="completed", count=0, follow=None):
    state = "succeeded" if status == "completed" else "failed"
    return {"ok": True, "result": {
        "dispatch": {"id": key, "runId": "R", "taskId": "T", "task_id": "T",
                     "retryOfDispatchId": parent, "followUpOf": follow,
                     "status": status, "failureCount": count},
        "worker": {"dispatchId": key, "state": state},
        "projection": {"liveness": {"verdict": "exited"}},
    }}


def bundle(*workers):
    d = workers[-1]["result"]["dispatch"]
    latest = {"id": d["id"], "task_id": d["taskId"], "run_id": d["runId"],
              "retry_of_dispatch_id": d["retryOfDispatchId"],
              "follow_up_of_dispatch_id": d["followUpOf"],
              "failure_count": d["failureCount"], "status": d["status"]}
    return {"latest": {"ok": True, "result": {"dispatch": latest}}, "workers": list(workers)}


def cli(raw, *args):
    return subprocess.run([sys.executable, "-B", str(Path(dc.__file__).resolve()), *args],
                          input=raw, capture_output=True, timeout=10,
                          env=dict(os.environ, PYTHONIOENCODING="cp936"))


class ReconcileTests(unittest.TestCase):
    def test_follow_up_is_a_new_root_and_can_have_its_own_retry(self):
        first = attempt("A", status="failed", count=1, follow="prior-review")
        retry = attempt("B", "A", count=1)
        data = bundle(first, retry)
        first["result"]["dispatch"]["follow_up_of_dispatch_id"] = "prior-review"
        report = dc.reconcile(data)
        self.assertEqual(report["verdict"], "complete")
        self.assertEqual([a["input"] for a in report["attempts"]], [1, 2])
        self.assertNotIn("prior-review", json.dumps(report) + dc.describe(report))
        self.assertEqual(dc.reconcile(bundle(attempt(follow="prior-review")))["verdict"],
                         "complete")

    def test_contradictory_relations_never_complete_or_hide_stop(self):
        for signal in ("completed", "circuit_broken"):
            for wrong in ("prior-review", "", True, [], "bad id", "B"):
                with self.subTest(signal=signal, follow=wrong):
                    data = bundle(attempt("A", status="failed"), attempt("B", "A", signal, 1, wrong))
                    report = dc.reconcile(data)
                    self.assertEqual(report["verdict"],
                                     "stop" if signal == "circuit_broken" else "review")
                    self.assertIn("relation", report["reasons"])
                    self.assertIsNone(report["latest"]["failure_count"])
        old = attempt("A", status="failed", follow="B")
        self.assertEqual(dc.reconcile(bundle(old, attempt("B", "A")))["verdict"], "review")
        self.assertEqual(dc.reconcile(bundle(attempt(follow="C")))["verdict"], "review")

    def test_chain_requires_matching_identity_and_nondecreasing_totals(self):
        for section, field in (("dispatch", "taskId"), ("worker", "run_id"),
                               ("worker", "taskId"), ("projection", "dispatch_id")):
            with self.subTest(section=section, field=field):
                old = attempt("F", status="failed", count=1, follow="old")
                old["result"][section][field] = "foreign"
                if section == "dispatch":
                    old["result"][section]["task_id"] = "foreign"
                report = dc.reconcile(bundle(old, attempt("G", "F", count=1)))
                self.assertEqual(report["verdict"], "review")
                self.assertIsNone(report["latest"]["failure_count"])
        data = bundle(attempt("F", status="failed", count=2, follow="old"),
                      attempt("G", "F", count=1))
        report = dc.reconcile(data)
        self.assertEqual(report["verdict"], "review")
        self.assertIsNone(report["latest"]["failure_count"])
        self.assertEqual([a["failure_count"] for a in report["attempts"]], [2, 1])

    def test_follow_up_requires_consistent_explicit_fields(self):
        for side, field in (("latest", "follow_up_of_dispatch_id"),
                            ("worker", "followUpOf")):
            for mode in ("missing", "mismatch", "alias"):
                with self.subTest(side=side, mode=mode):
                    data = bundle(attempt())
                    view = data["latest"] if side == "latest" else data["workers"][0]
                    row = view["result"]["dispatch"]
                    if mode == "missing":
                        del row[field]
                    elif mode == "mismatch":
                        row[field] = "some-origin"
                    else:
                        row["followUpOf" if side == "latest" else "follow_up_of_dispatch_id"] = "other"
                    self.assertEqual(dc.reconcile(data)["verdict"], "review")
        data = bundle(attempt(follow="first"))
        data["workers"].append(attempt(follow="second"))
        self.assertEqual(dc.reconcile(data)["verdict"], "review")

    def test_worker_report_then_success_zero_is_not_no_failure(self):
        data = bundle(attempt("A", None, "failed"), attempt("B", "A"))
        report = dc.reconcile(data)
        self.assertEqual(report["verdict"], "complete")
        self.assertEqual([r["failure_count"] for r in report["attempts"]], [0, 0])
        self.assertEqual([r["worker"] for r in report["attempts"]], ["failed", "succeeded"])
        self.assertIn("须另查", report["note"])

    def test_host_signal_survives_permutation_and_redelivery(self):
        cases = bundle(attempt("A", None, "failed", 1), attempt("B", "A", "failed", 2),
                       attempt("C", "B", "circuit_broken", 3))
        for order in itertools.permutations(cases["workers"]):
            report = dc.reconcile(dict(cases, workers=[*order, copy.deepcopy(order[0])]))
            self.assertEqual(report["verdict"], "stop")
            self.assertEqual([r["failure_count"] for r in report["attempts"]], [1, 2, 3])
            self.assertIn("broken", report["reasons"])

    def test_either_host_signal_has_priority_even_with_stale_evidence(self):
        data = bundle(attempt())
        for start in ({"circuitBroken": True}, {"result": {"circuitBroken": True}},
                      {"circuitBroken": False, "result": {"circuitBroken": True}}):
            report = dc.reconcile(dict(data, start=start))
            self.assertEqual(report["verdict"], "stop")
            self.assertIn("start", report["reasons"])
        data["workers"][0]["result"]["dispatch"]["status"] = "circuit_broken"
        self.assertEqual(dc.reconcile(data)["verdict"], "stop")
        data = bundle(attempt(status="circuit_broken", count=3))
        data["workers"] = []
        report = dc.reconcile(data)
        self.assertEqual(report["verdict"], "stop")
        self.assertIn("missing", report["reasons"])
        self.assertIsNone(report["latest"]["failure_count"])
        self.assertEqual(report["latest"]["observed_failure_count"], 3)
        self.assertIn("宿主累计 未知", dc.describe(report))

    def test_latest_requires_both_successful_views_but_not_full_history(self):
        for side in ("latest", "worker"):
            data = bundle(attempt(count=1))
            view = data["latest"] if side == "latest" else data["workers"][0]
            view["ok"] = False
            report = dc.reconcile(data)
            self.assertEqual(report["verdict"], "review")
            self.assertIsNone(report["latest"]["failure_count"])
        gap = dc.reconcile(bundle(attempt("C", "B", count=2)))
        self.assertEqual(gap["verdict"], "review")
        self.assertEqual(gap["latest"]["failure_count"], 2)

    def test_task_projection_and_bad_start_cannot_report_success(self):
        for broken in (False, True):
            data = bundle(attempt())
            data["start"] = {"ok": False, "result": {"circuitBroken": broken}}
            self.assertEqual(dc.reconcile(data)["verdict"], "stop" if broken else "review")
        for projection in ({"task_id": "other"}, {"stage": []},
                           {"stage": {"dispatch": "failed"}},
                           {"stage": {"dispatch": "circuit_broken"}}):
            data = bundle(attempt())
            data["latest"]["result"]["projection"] = projection
            broken = projection == {"stage": {"dispatch": "circuit_broken"}}
            report = dc.reconcile(data)
            self.assertEqual(report["verdict"], "stop" if broken else "review")
            self.assertIsNone(report["latest"]["failure_count"])
        data = bundle(attempt())
        data["latest"]["result"]["projection"] = {"stage": {"dispatch": "completed"}}
        self.assertEqual(dc.reconcile(data)["verdict"], "complete")

    def test_missing_latest_count_does_not_borrow_worker_value(self):
        data = bundle(attempt())
        del data["latest"]["result"]["dispatch"]["failure_count"]
        report = dc.reconcile(data)
        self.assertEqual(report["verdict"], "review")
        self.assertIsNone(report["latest"]["failure_count"])
        self.assertEqual(report["attempts"][0]["failure_count"], 0)
        self.assertIn("宿主累计 未知", dc.describe(report))

    def test_bad_counter_does_not_become_zero_or_trip_by_itself(self):
        for count in (None, True, False, 0.0, -1, "3", 2**31):
            report = dc.reconcile(bundle(attempt(count=count)))
            self.assertEqual(report["verdict"], "review")
            self.assertIsNone(report["latest"]["failure_count"])
        self.assertEqual(dc.reconcile(bundle(attempt(count=3)))["verdict"], "review")
        for signal in (0, 1, "true", "false", None):
            self.assertEqual(dc.reconcile(dict(bundle(attempt()),
                                               start={"circuitBroken": signal}))["verdict"], "review")

    def test_failed_ready_and_unknown_are_never_final_acceptance(self):
        for status in ("failed", "ready", "new-state", [], None):
            report = dc.reconcile(bundle(attempt(status=status)))
            self.assertEqual(report["verdict"], "review")
        for live in ("live", "unverifiable", None):
            row = attempt()
            row["result"]["projection"]["liveness"]["verdict"] = live
            report = dc.reconcile(bundle(row))
            self.assertEqual(report["verdict"], "review")
            self.assertIn("live", report["reasons"])

    def test_invalid_links_or_old_series(self):
        for data, reason in [
            (bundle(attempt("A", "A")), "cycle"),
            (bundle(attempt("A", "B", "failed"), attempt("B", "A")), "cycle"),
            (bundle(attempt("C", "B")), "missing"),
            (bundle(attempt("A"), attempt("B")), "extra"),
            (bundle(attempt("A"), attempt("B", "A")), "conflict"),
            (bundle(attempt("A", None, "failed"), attempt("A")), "conflict"),
        ]:
            report = dc.reconcile(data)
            self.assertEqual(report["verdict"], "review")
            self.assertIn(reason, report["reasons"])

    def test_previous_outcome_and_present_stage_must_agree(self):
        prior = attempt("A", None, "failed")
        latest = attempt("B", "A")
        data = bundle(prior, latest)
        first = prior["result"]["projection"]
        last = latest["result"]["projection"]
        first["outcome"] = "succeeded"
        self.assertEqual(dc.reconcile(data)["verdict"], "review")
        first["outcome"] = "failed"
        for malformed in (None, [], "settled", {}, {"dispatch": "completed"}):
            with self.subTest(stage=malformed):
                last["stage"] = malformed
                self.assertEqual(dc.reconcile(data)["verdict"], "review")
        last["stage"] = {"worker": "succeeded", "dispatch": "completed"}
        self.assertEqual(dc.reconcile(data)["verdict"], "complete")
        last["stage"]["dispatch"] = "circuit_broken"
        self.assertEqual(dc.reconcile(data)["verdict"], "stop")

    def test_start_precedes_incomplete_views(self):
        report = dc.reconcile({"latest": None, "workers": [], "start": {"circuitBroken": True}})
        self.assertEqual(report["verdict"], "stop")
        self.assertIsNone(report["latest"]["failure_count"])
        self.assertFalse(report["attempts"])

    def test_mismatched_views_are_not_accepted(self):
        for section, key, val in [
            ("dispatch", "runId", "other"), ("dispatch", "task_id", "other"),
            ("dispatch", "failure_count", False), ("dispatch", "retry_of_dispatch_id", "A"),
            ("dispatch", "id", ""), ("worker", "state", "failed"), ("worker", "dispatchId", "X"),
            ("projection", "outcome", "failed"), ("projection", "runId", "X"),
            ("projection", "stage", {"worker": "failed"}), ("projection", "taskId", "X"),
        ]:
            data = bundle(attempt())
            data["workers"][0]["result"][section][key] = val
            self.assertEqual(dc.reconcile(data)["verdict"], "review", (section, key))
        for key in ("workers", "latest"):
            data = bundle(attempt())
            (data[key][0] if key == "workers" else data[key])["ok"] = 1
            self.assertEqual(dc.reconcile(data)["verdict"], "review")


    def test_malformed_and_oversize_inputs(self):
        for raw in (b"", b'{"x":0,"x":1}', b'{"x": NaN}', b'{"x":Infinity}',
                    b"\xff", b" " * (dc.MAX_BYTES + 1)):
            with self.assertRaises(ValueError):
                dc.parse(raw)
        for data in ([], {}, {"latest": {}, "workers": "text"}):
            with self.assertRaises(ValueError):
                dc.reconcile(data)

    def test_closed_output_pipe_preserves_exit_code(self):
        reader, writer = os.pipe()
        os.close(reader)
        with os.fdopen(writer, "wb") as out:
            result = subprocess.run(
                [sys.executable, "-B", str(Path(dc.__file__).resolve())],
                input=json.dumps(bundle(attempt())).encode(), stdout=out,
                stderr=subprocess.PIPE, timeout=10)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stderr.decode("utf-8").strip(), "无法写入标准输出。")

    def test_closed_merged_pipe_preserves_exit_code(self):
        for flags in ([], ["-u"]):
            for options, raw in (([], json.dumps(bundle(attempt())).encode()), ([], b"invalid"),
                                 (["--help"], b""), (["--wrong"], b"")):
                with self.subTest(flags=flags, options=options, size=len(raw)):
                    reader, writer = os.pipe()
                    os.close(reader)
                    with os.fdopen(writer, "wb") as out:
                        result = subprocess.run(
                            [sys.executable, "-B", *flags, str(Path(dc.__file__).resolve()), *options],
                            input=raw, stdout=out, stderr=subprocess.STDOUT, timeout=10)
                    self.assertEqual(result.returncode, 2)

    def test_usage_and_no_echo_of_unknown_options(self):
        for flag in ("-h", "--help"):
            result = cli(b"", flag)
            self.assertEqual(result.returncode, 0)
            self.assertIn("--json", result.stdout.decode("utf-8"))
        result = cli(b"", "--private-option")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(b"private", result.stderr)

    def test_utf8_cli_exit_codes_and_redaction(self):
        secret = "private-record"
        worker = attempt(secret)
        worker["result"]["dispatch"]["lastFailure"] = secret
        worker["result"]["worker"]["startOptions"] = {"secret": secret}
        data = bundle(worker)
        raw = b"\xef\xbb\xbf" + json.dumps(data).encode()
        ok = cli(raw, "--json")
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(json.loads(ok.stdout), dc.reconcile(data))
        self.assertNotIn(secret.encode(), ok.stdout + ok.stderr)
        data["start"] = {"circuitBroken": True}
        stop = cli(json.dumps(data).encode())
        self.assertEqual(stop.returncode, 1)
        self.assertIn("停止自动恢复", stop.stdout.decode("utf-8"))
        self.assertNotIn(secret.encode(), stop.stdout + stop.stderr)
        review = cli(json.dumps(bundle(attempt(status="failed"))).encode(), "--json")
        self.assertEqual(review.returncode, 1)
        self.assertEqual(json.loads(review.stdout)["verdict"], "review")
        for raw in (b'{"secret":"private-record",', b"[" * 3000 + b"]" * 3000):
            err = cli(raw, "--json")
            self.assertEqual(err.returncode, 2)
            self.assertFalse(err.stdout)
            self.assertIn("错误", err.stderr.decode("utf-8"))
            self.assertNotIn(secret.encode(), err.stderr)


if __name__ == "__main__":
    unittest.main()
