"""Black-box tests for the offline dispatch counter using fictitious receipts."""

import codecs
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

if __package__:
    from .test_dispatch_check import attempt, bundle
else:
    from test_dispatch_check import attempt, bundle


SCRIPT = Path(__file__).with_name("dispatch_counts.py").resolve()
COMMAND = [sys.executable, "-B", "-X", "utf8", str(SCRIPT)]
MAX_BYTES = 4 * 1024 * 1024
LABELS = ("上次已知累计值", "本次事件增量", "最新确认累计值")


def row(snapshot, view):
    return snapshot[view]["result"]["dispatch"]


def snapshot(key="A", parent=None, status="failed", count=1, *, host="local", root="A", follow=None):
    worker = attempt(key, parent, status, count, follow)
    return {"host": host, "root": root, "worker": worker, "latest": bundle(worker)["latest"]}


def request(event="single", *, before=None, after=None, root="A", dispatch=None):
    scope = {"host": "local", "run": "R", "task": "T", "root": root}
    data = {"event": event, "scope": scope}
    if before is not None:
        data["before"] = before
    if after is not None:
        data["after"] = after
        scope["dispatch"] = row(after, "latest")["id"]
    if dispatch is not None:
        scope["dispatch"] = dispatch
    return data


def encode(data):
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def cli(raw, *options):
    return subprocess.run([*COMMAND, *options], input=raw, capture_output=True, timeout=10)


class DispatchCountsTests(unittest.TestCase):
    def report(self, data, values, *, code=1, stop=False):
        result = cli(encode(data), "--json")
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        return self.check_report(result, values, stop=stop)

    def check_report(self, result, values, *, stop=False):
        report = json.loads(result.stdout)
        self.assertIs(type(report["schema"]), int)
        self.assertEqual(report["schema"], 1)
        self.assertIs(report["stop"], stop)
        for name, expected in zip(("previous", "delta", "latest"), values):
            if expected is None:
                self.assertIsNone(report[name], name)
            else:
                self.assertIs(type(report[name]), int, name)
                self.assertEqual(report[name], expected, name)
        self.assertIsInstance(report["reasons"], list)
        for reason in report["reasons"]:
            self.assertIsInstance(reason, str)
            self.assertRegex(reason, r"\A[A-Za-z][A-Za-z0-9_.-]*\Z")
        return report

    def test_follow_up_and_retry_are_distinct(self):
        old = snapshot(count=2)
        row(old, "worker").update(taskId="old-task", task_id="old-task")
        row(old, "latest")["task_id"] = "old-task"
        follow = snapshot("F", status="completed", count=0, root="F", follow="A")
        self.report(request("review", before=old, after=follow, root="F"), (None, 0, 0))
        self.report(request("review", after=follow, root="F"), (None, 0, 0))
        current = snapshot("F", status="dispatched", count=0, root="F", follow="A")
        self.report(request(before=current, after=follow, root="F"), (0, 0, 0), code=0)
        failed = snapshot("F", count=1, root="F", follow="A")
        retry = snapshot("G", "F", count=2, root="F")
        self.report(request(before=failed, after=retry, root="F"), (1, 1, 2), code=0)
        foreign_retry = snapshot("G", "A", count=2, root="F")
        self.report(request(before=failed, after=foreign_retry, root="F"), (1, None, None))
        aliased = snapshot("G", "F", count=2, root="F")
        row(aliased, "latest")["retryOfDispatchId"] = "A"
        self.report(request(before=failed, after=aliased, root="F"), (1, None, None))
        stale = snapshot("F", count=1, root="F", follow="other-source")
        self.report(request(before=failed, after=stale, root="F"), (1, None, None))

    def test_invalid_relations_cannot_generate_a_delta(self):
        for source in ("old-task", "A", "B", False, [], "", "bad id"):
            with self.subTest(source=source):
                bad = snapshot("B", "A", count=2, follow=source)
                data = request(before=snapshot(), after=bad)
                self.report(data, (1, None, None))
                self.report(dict(data, start={"circuitBroken": True}), (1, None, None), stop=True)
        bad = snapshot("B", "A", "circuit_broken", 3, follow="old")
        self.report(request(before=snapshot(), after=bad), (1, None, None), stop=True)
        self.report(request(after=snapshot(follow="A")), (None, None, None))

    def test_follow_up_must_match_both_views_and_aliases(self):
        for view, name, alias in (("worker", "followUpOf", "follow_up_of_dispatch_id"),
                                  ("latest", "follow_up_of_dispatch_id", "followUpOf")):
            for mode in ("missing", "mismatch", "alias"):
                with self.subTest(view=view, mode=mode):
                    after = snapshot(status="completed", count=0, follow="private-origin")
                    part = row(after, view)
                    if mode == "missing":
                        del part[name]
                    elif mode == "mismatch":
                        part[name] = None
                    else:
                        part[alias] = "other"
                    report = self.report(request("review", after=after), (None, 0, None))
                    self.assertNotIn("private-origin", json.dumps(report))

    def test_cannot_retry_an_identified_foreign_predecessor(self):
        before = snapshot()
        row(before, "worker").update(taskId="foreign", task_id="foreign")
        row(before, "latest").update(task_id="foreign")
        after = snapshot("B", "A", count=2)
        self.report(request(before=before, after=after), (None, None, None))
        same_task = snapshot()
        follow = snapshot("F", status="completed", count=0, root="F", follow="A")
        self.report(request("review", before=same_task, after=follow, root="F"), (None, 0, None))

    def test_start_and_task_projection_are_evidence_in_both_views(self):
        for broken in (False, True):
            data = request(before=snapshot(), after=snapshot("B", "A", count=2))
            data["start"] = {"ok": False, "result": {"circuitBroken": broken}}
            self.report(data, (1, 1, 2), stop=broken)
        for projection in ({"task_id": "other"}, {"stage": []},
                           {"stage": {"dispatch": "completed"}},
                           {"stage": {"dispatch": "circuit_broken"}}):
            data = request(before=snapshot(), after=snapshot("B", "A", count=2))
            data["after"]["latest"]["result"]["projection"] = projection
            broken = projection == {"stage": {"dispatch": "circuit_broken"}}
            self.report(data, (1, None, None), stop=broken)

    def test_discarded_observation_still_exposes_immutable_link_conflict(self):
        for name in ("retryOfDispatchId", "retry_of_dispatch_id"):
            before = snapshot("B", "A")
            row(before, "latest")[name] = "X"
            after = snapshot("B", "A")
            data = request("review", before=before, after=after)
            self.report(data, (None, 0, None))
            self.report(dict(data, start={"circuitBroken": True}), (None, 0, None), stop=True)
        before = snapshot(follow="old")
        row(before, "worker")["followUpOf"] = "other"
        after = snapshot(follow="old")
        self.report(request("review", before=before, after=after), (None, 0, None))

    def test_single_same_dispatch_or_direct_retry(self):
        cases = [
            ("same dispatch", snapshot(), snapshot(), (1, 0, 1)),
            ("retry without new failure", snapshot(), snapshot("B", "A", "completed"), (1, 0, 1)),
            ("retry with one new failure", snapshot(), snapshot("B", "A", count=2), (1, 1, 2)),
        ]
        for name, before, after, expected in cases:
            with self.subTest(case=name):
                data = request(before=before, after=after)
                data["start"] = {"circuitBroken": False}
                self.report(data, expected, code=0)

    def test_live_to_settled_counts_are_independent_of_resource_release(self):
        before = snapshot(status="dispatched", count=0)
        after = snapshot(status="completed", count=0)
        for pair, state in ((before, "ready"), (after, "succeeded")):
            view = pair["worker"]["result"]
            view["worker"]["state"] = state
            view["projection"].update(
                dispatchId="A", taskId="T", runId="R", liveness={"verdict": "live"},
                stage={"dispatch": row(pair, "worker")["status"], "worker": state})
        self.report(request(before=before), (0, None, None))
        self.report(request("review", before=before), (0, 0, None))
        self.report(request(before=before, after=before), (0, None, 0))
        self.report(request(before=before, after=after), (0, 0, 0), code=0)
        for part, key in (("projection", "taskId"), ("worker", "dispatchId")):
            with self.subTest(part=part):
                view = after["worker"]["result"][part]
                original = view[key]
                view[key] = "wrong"
                self.report(request(before=before, after=after), (0, None, None))
                view[key] = original

    def test_broken_start_envelope_and_inconsistent_history(self):
        data = request(before=snapshot(), after=snapshot("B", "A", count=2))
        data["start"] = {"result": {"circuitBroken": True}}
        self.report(data, (1, 1, 2), stop=True)
        data["start"]["circuitBroken"] = False
        self.report(data, (1, 1, 2), stop=True)
        data["start"] = {"circuitBroken": 1}
        self.report(data, (1, 1, 2))
        self.report(request(before=snapshot("B", "A"), after=snapshot("C", "A")),
                    (1, None, None))
        self.report(request(before=snapshot(), after=snapshot("B", "A", count=3)),
                    (1, None, 3))

    def test_gap_retains_latest_and_regression_invalidates_it(self):
        self.report(request(before=snapshot(), after=snapshot("C", "B", count=2)), (1, None, 2))
        self.report(request(before=snapshot(), after=snapshot("C", "B", "circuit_broken", 3)),
                    (1, None, 3), stop=True)
        self.report(request(before=snapshot(count=2), after=snapshot("B", "A", "completed", 1)),
                    (2, None, None))

    def test_bad_counter_preserves_independently_confirmed_order(self):
        before = snapshot("C", "B")
        row(before, "latest")["failure_count"] = 2
        for stale in (snapshot(), snapshot("B", "A")):
            self.report(request(before=before, after=stale), (None, None, None))
        self.report(request(before=before, after=snapshot("D", "C", count=2)),
                    (None, None, 2))
        before = snapshot("B", "A")
        row(before, "latest")["failure_count"] = 2
        self.report(request(before=before, after=snapshot()), (None, None, None))

    def test_disagreeing_views_still_rule_out_replayed_ancestors(self):
        # The latest dispatch advanced between the two baseline queries.
        before = snapshot("B", "A")
        before["latest"] = snapshot("C", "B", count=2)["latest"]
        for late in (snapshot(count=0), snapshot("B", "A")):
            self.report(request("review", before=before, after=late), (None, 0, None))
        good = snapshot("D", "C", count=3, status="circuit_broken")
        self.report(request(before=before, after=good), (None, None, 3), stop=True)
        # A new sequence with no links to the old records is independent.
        later = snapshot("Z", root="Z", count=0)
        self.report(request("review", root="Z", before=before, after=later), (None, 0, 0))

    def test_split_baseline_cannot_hide_count_regression(self):
        before = snapshot(count=0)
        before["latest"] = snapshot("D", "C", count=2)["latest"]
        replay = snapshot("B", "A", count=1)
        self.report(request("review", before=before, after=replay), (None, 0, None))
        # A failed query cannot supply a numeric lower bound.
        before["latest"]["ok"] = False
        self.report(request("review", before=before, after=replay), (None, 0, 1))

    def test_bad_parent_links_and_projected_identity_cannot_confirm_child(self):
        for target in ("C", "X"):
            before = snapshot("B", "A")
            row(before, "latest")["retry_of_dispatch_id"] = target
            data = request(before=before, after=snapshot("C", "B", count=2))
            self.report(data, (None, None, None))
            self.report(dict(data, start={"circuitBroken": True}), (None, None, None), stop=True)
        for view in ("worker", "latest"):
            for field in ("projection", "worker"):
                with self.subTest(view=view, field=field):
                    before = snapshot()
                    before[view]["result"][field] = {"dispatchId": "A", "task_id": "foreign"}
                    after = snapshot("B", "A", count=2)
                    self.report(request("review", before=before, after=after), (None, 0, None))
        before = snapshot("B", "A")
        row(before, "worker")["retry_of_dispatch_id"] = "X"
        self.report(request(before=before, after=snapshot("C", "B", count=2)),
                    (None, None, None))
        before = snapshot("B", "C")
        before["latest"] = snapshot("C", "B")["latest"]
        self.report(request(before=before, after=snapshot("D", "A", count=2)),
                    (None, None, None))
        before = snapshot()
        before["worker"]["result"]["projection"]["stage"] = {"dispatch": "completed"}
        self.report(request(before=before, after=snapshot("B", "A", count=2)),
                    (None, None, None))

    def test_reachable_ancestor_identity_is_checked_in_either_view_order(self):
        for older, newer in (("worker", "latest"), ("latest", "worker")):
            for field, value in (("task", "other-task"), ("run", "other-run")):
                with self.subTest(older=older, field=field):
                    before = snapshot("C", "B")
                    before[older] = snapshot("B", "A")[older]
                    ancestor = row(before, older)
                    for name in (field + "Id", field + "_id"):
                        if name in ancestor:
                            ancestor[name] = value
                    after = snapshot("D", "C", count=2)
                    data = request("review", before=before, after=after)
                    self.report(data, (None, 0, None))
                    self.report(dict(data, start={"circuitBroken": True}), (None, 0, None),
                                stop=True)
                    # The foreign B is no longer an ancestor if C points to A.
                    before[newer] = snapshot("C", "A")[newer]
                    self.report(data, (None, 0, 2))

    def test_ancestor_lookup_stops_at_follow_up_boundary(self):
        before = snapshot("F", root="F", follow="A")
        before["latest"] = snapshot("A", count=3)["latest"]
        row(before, "latest")["task_id"] = "old-task"
        fresh = snapshot("G", "F", count=1, root="F")
        self.report(request("review", before=before, after=fresh, root="F"), (None, 0, 1))

    def test_scope_requires_a_valid_target_with_after(self):
        missing = request(before=snapshot(), after=snapshot("B", "A"))
        del missing["scope"]["dispatch"]
        for data in (missing, request(dispatch=False), request(dispatch=" ")):
            result = cli(encode(data), "--json")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
        self.report(request("review", before=snapshot()), (1, 0, None))

    def test_event_delta_is_independent_of_latest(self):
        for event in ("review", "self_report", "duplicate", "preflight"):
            with self.subTest(event=event):
                self.report(request(event, before=snapshot(count=2)), (2, 0, None))
                self.report(request(event, before=snapshot(), after=snapshot("B", "A", count=2)),
                            (1, 0, 2), code=0)
        self.report(request("unknown", before=snapshot(), after=snapshot("B", "A", count=2)),
                    (1, None, 2))
        self.report(request(), (None, None, None))

    def test_new_sequence_keeps_its_own_latest(self):
        self.report(request(before=snapshot(count=2), after=snapshot("D", count=0, root="D"),
                            root="D"), (None, None, 0))
        self.report(request(after=snapshot(count=0)), (None, None, 0))
        self.report(request(before=snapshot(), after=snapshot("D", count=0)), (1, None, None))

    def test_mismatched_scope_and_stale_after(self):
        for field, wrong in (("host", "other-host"), ("root", "old-root"),
                             ("run", "other-run"), ("task", "other-task"), ("dispatch", "C")):
            with self.subTest(field=field):
                data = request(before=snapshot(), after=snapshot("B", "A", count=2))
                if field in ("host", "root"):
                    data["after"][field] = wrong
                elif field == "run":
                    row(data["after"], "worker")["runId"] = wrong
                    row(data["after"], "latest")["run_id"] = wrong
                elif field == "task":
                    row(data["after"], "worker").update(taskId=wrong, task_id=wrong)
                    row(data["after"], "latest")["task_id"] = wrong
                else:
                    data["scope"][field] = wrong
                self.report(data, (1, None, None))
        self.report(request(before=snapshot("B", "A"), after=snapshot()), (1, None, None))

    def test_dual_views_required_and_common_fields_must_match(self):
        for field, wrong in (("id", "C"), ("run_id", "other-run"), ("task_id", "other-task"),
                             ("retry_of_dispatch_id", "C"), ("status", "completed"),
                             ("failure_count", 1)):
            with self.subTest(field=field):
                data = request(before=snapshot(), after=snapshot("B", "A", count=2))
                row(data["after"], "latest")[field] = wrong
                self.report(data, (1, None, None))
        for view in ("worker", "latest"):
            with self.subTest(view=view):
                before = snapshot()
                before[view]["ok"] = 1
                self.report(request(before=before, after=snapshot("B", "A", count=2)),
                            (None, None, 2))

    def test_aliases_optional_worker_details_and_invalid_counts(self):
        after = snapshot("B", "A", count=1)
        after["worker"]["result"] = {"dispatch": row(after, "worker")}
        row(after, "worker").update(run_id="R", retry_of_dispatch_id="A", failure_count=1)
        self.report(request(before=snapshot(), after=after), (1, 0, 1), code=0)
        for field, wrong in (("task_id", "other-task"), ("run_id", "other-run"),
                             ("retry_of_dispatch_id", None), ("failure_count", True)):
            with self.subTest(alias=field):
                after = snapshot("B", "A")
                row(after, "worker")[field] = wrong
                self.report(request(before=snapshot(), after=after), (1, None, None))
        for count in (None, True, False, 0.0, -1, "1"):
            with self.subTest(count=count):
                self.report(request(before=snapshot(count=count), after=snapshot()),
                            (None, None, 1))
        before = snapshot()
        del row(before, "latest")["failure_count"]
        self.report(request(before=before, after=snapshot()), (None, None, 1))

    def test_native_stop_dominates_conflict_and_count_alone_does_not_stop(self):
        self.report(dict(request(), start={"circuitBroken": True}), (None, None, None), stop=True)
        after = snapshot("B", "A", count=2)
        row(after, "latest")["failure_count"] = 0
        data = request(before=snapshot(), after=after)
        self.report(dict(data, start={"circuitBroken": True}), (1, None, None), stop=True)
        for view in ("worker", "latest"):
            with self.subTest(view=view):
                after = snapshot("B", "A", count=2)
                row(after, view)["status"] = "circuit_broken"
                self.report(request(before=snapshot(), after=after), (1, None, None), stop=True)
        result = cli(encode(request(after=snapshot(count=3))), "--json")
        self.assertEqual(result.returncode, 1)
        self.check_report(result, (None, None, 3))

    def test_no_host_and_default_chinese_output(self):
        self.report({"event": "no_host"}, (None, None, None), code=0)
        for data, code, word in (({"event": "no_host"}, 0, "不适用"),
                                 (request("review", before=snapshot()), 1, "未知")):
            with self.subTest(event=data["event"]):
                result = cli(encode(data))
                self.assertEqual(result.returncode, code)
                output = result.stdout.decode("utf-8")
                for label in LABELS:
                    self.assertIn(label, output)
                self.assertIn(word, output)

    def test_bom_and_redaction_in_both_output_modes(self):
        root, run, task = "hidden-root-61", "hidden-run-62", "hidden-task-63"
        path, message = "C:/hidden-path-64/record.json", "私密回执正文65"
        after = snapshot(root, count=0, root=root)
        row(after, "worker").update(runId=run, taskId=task, task_id=task, lastFailure=message)
        row(after, "latest").update(run_id=run, task_id=task)
        after["worker"]["result"]["worker"]["startOptions"] = {"cwd": path}
        data = request(before=after, after=after, root=root)
        data["scope"].update(run=run, task=task)
        for status, code, expected in (("failed", 0, (0, 0, 0)), (message, 1, (None, None, None))):
            row(after, "latest")["status"] = status
            for options in ((), ("--json",)):
                with self.subTest(code=code, options=options):
                    result = cli(codecs.BOM_UTF8 + encode(data), *options)
                    self.assertEqual(result.returncode, code)
                    output = (result.stdout + result.stderr).decode("utf-8")
                    if options:
                        report = self.check_report(result, expected)
                        output += json.dumps(report, ensure_ascii=False)
                    for secret in (root, run, task, path, message):
                        self.assertNotIn(secret, output)

    def test_input_and_option_errors_do_not_echo_secrets(self):
        marker = b"private-input-71"
        for raw in (b"", b"\xff" + marker, b'{"event":"no_host","note":"' + marker,
                    b'{"event":"no_host","event":"no_host"}',
                    b'{"event":"review","scope":{"task":"T","task":"T"}}',
                    b'{"event":"' + marker + b'"}', b'{"event":[]}', b'{"event":NaN}',
                    b'{"event":"no_host"} {}', b"null", b"[]", b"{}"):
            with self.subTest(raw=raw):
                result = cli(raw, "--json")
                self.assertEqual(result.returncode, 2)
                self.assertNotIn(marker, result.stdout + result.stderr)
        result = cli(b"", "--private-option-72")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(b"private-option-72", result.stdout + result.stderr)

    def test_size_limit_and_closed_stdout(self):
        exact = encode({"event": "no_host"}).ljust(MAX_BYTES)
        self.assertEqual(cli(exact, "--json").returncode, 0)
        self.assertEqual(cli(exact + b" ", "--json").returncode, 2)

        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        with os.fdopen(write_fd, "wb") as output:
            result = subprocess.run([*COMMAND, "--json"], input=encode({"event": "no_host"}),
                                    stdout=output, stderr=subprocess.PIPE, timeout=10)
        self.assertEqual(result.returncode, 2, result.stderr)


if __name__ == "__main__":
    unittest.main()
