"""CLI and report contract tests for the local handoff guard."""

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import handoff_guard
else:
    import handoff_guard

SCRIPT = Path(handoff_guard.__file__).resolve()
DIGEST = "0" * 64


def manifest_bytes(*entries):
    return json.dumps({
        "schema": 1,
        "files": [
            {"path": path, "role": role, "sha256": None if role == "create" else DIGEST}
            for path, role in entries
        ],
    }).encode("utf-8")


class HandoffGuardTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.cwd = Path(self.temporary.name)
        self.root = self.cwd / "交接目录"
        self.root.mkdir()
        self.manifest = self.cwd / "清单.json"

    def cli(self, command, *args):
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPT), command,
             "--root", self.root.name, *args],
            cwd=self.cwd, capture_output=True, encoding="utf-8", timeout=15,
        )

    def snapshot(self, *args, output=None):
        return self.cli("snapshot", "--out", output or self.manifest.name, *args)

    def check(self, *args):
        return self.cli("check", "--manifest", self.manifest.name, *args)

    def assert_invalid(self, result):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("错误", result.stderr)
        self.assertNotIn(str(self.cwd), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_snapshot_and_check_contract(self):
        original = b"\x00\xff\r\n"
        (self.root / "保护.txt").write_bytes(original)
        (self.root / "编辑.txt").write_bytes(b"before")
        first = self.snapshot("--edit", "编辑.txt", "--create", "未建/新增.txt",
                              "--protect", "保护.txt")
        self.assertEqual(first.returncode, 0, first.stderr)
        raw = self.manifest.read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        self.assertNotIn(b"\r", raw)
        expected_digest = hashlib.sha256(raw).hexdigest()
        self.assertIn(expected_digest, first.stdout)
        expected_entries = [
            {"path": "保护.txt", "role": "protect",
             "sha256": hashlib.sha256(original).hexdigest()},
            {"path": "未建/新增.txt", "role": "create", "sha256": None},
            {"path": "编辑.txt", "role": "edit",
             "sha256": hashlib.sha256(b"before").hexdigest()},
        ]
        self.assertEqual(json.loads(raw.decode("utf-8")), {"schema": 1, "files": expected_entries})

        second = self.snapshot("--protect", "保护.txt", "--create", "未建/新增.txt",
                               "--edit", "编辑.txt", output="副本.json")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual((self.cwd / "副本.json").read_bytes(), raw)

        # The report fingerprints the bytes supplied, including harmless formatting.
        raw = b" \n" + raw
        self.manifest.write_bytes(raw)
        report = self.check("--json")
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertTrue(report.stdout.isascii())
        expected_files = [
            {"path": entry["path"], "role": entry["role"],
             "status": "pending" if entry["role"] == "create" else "unchanged",
             "before": entry["sha256"], "after": entry["sha256"], "blocked": False}
            for entry in expected_entries
        ]
        self.assertEqual(json.loads(report.stdout), {
            "schema": 1, "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "pinned": False, "verdict": "ok",
            "summary": {"total": 3, "blocked": 0, "changed": 0, "pending": 1, "unchanged": 2},
            "files": expected_files,
        })
        human = self.check()
        self.assertEqual(human.returncode, 0, human.stderr)
        for label in ("阻断 0", "待复核变动 0", "待创建 1", "未变 2", "点名"):
            self.assertIn(label, human.stdout)

    def test_allowed_and_blocked_changes_are_counted_exclusively(self):
        for name in ("edit", "missing", "protected", "same"):
            (self.root / name).write_bytes(b"before")
        result = self.snapshot(
            "--edit", "edit", "--edit", "missing", "--protect", "protected",
            "--protect", "same", "--create", "created", "--create", "pending",
            "--create", "wrong-type",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.root / "edit").write_bytes(b"changed")
        (self.root / "created").write_bytes(b"new")
        allowed = self.check("--json")
        self.assertEqual(allowed.returncode, 0, allowed.stderr)
        self.assertEqual(json.loads(allowed.stdout)["summary"],
                         dict(total=7, blocked=0, changed=2, pending=2, unchanged=3))

        (self.root / "protected").write_bytes(b"changed")
        (self.root / "missing").unlink()
        (self.root / "wrong-type").mkdir()
        blocked = self.check("--json")
        self.assertEqual(blocked.returncode, 1, blocked.stderr)
        self.assertEqual(blocked.stderr, "")
        report = json.loads(blocked.stdout)
        self.assertEqual(report["verdict"], "blocked")
        self.assertEqual(report["summary"],
                         dict(total=7, blocked=3, changed=2, pending=1, unchanged=1))
        files = {entry["path"]: entry for entry in report["files"]}
        self.assertEqual(
            {path: (entry["status"], entry["blocked"]) for path, entry in files.items()},
            {"edit": ("changed", False), "created": ("created", False),
             "missing": ("missing", True), "protected": ("changed", True),
             "wrong-type": ("unreadable", True), "pending": ("pending", False),
             "same": ("unchanged", False)},
        )
        self.assertEqual(files["protected"]["after"], hashlib.sha256(b"changed").hexdigest())
        self.assertIsNone(files["missing"]["after"])
        self.assertIsNone(files["wrong-type"]["after"])

    def test_dangling_outputs_cannot_fill_pending_slot(self):
        for action in ("snapshot", "check"):
            with self.subTest(action=action):
                target, link = self.root / (action + ".txt"), self.cwd / action
                try:
                    link.symlink_to(target)
                except (OSError, NotImplementedError) as error:
                    self.skipTest(str(error))
                if action == "snapshot":
                    result = self.snapshot("--create", target.name, output=link)
                else:
                    self.manifest.write_bytes(manifest_bytes((target.name, "create")))
                    result = self.check("--html", link)
                self.assert_invalid(result)
                self.assertTrue(link.is_symlink())
                self.assertFalse(target.exists())

    def test_snapshot_refuses_overwrite_and_output_conflicts(self):
        self.manifest.write_bytes(b"existing")
        self.assert_invalid(self.snapshot("--create", "new"))
        self.assertEqual(self.manifest.read_bytes(), b"existing")

        (self.root / "same").write_bytes(b"content")
        self.assert_invalid(self.snapshot("--protect", "same", output=f"{self.root.name}/same"))
        self.assertEqual((self.root / "same").read_bytes(), b"content")
        for entry, output in (("new.json", "NEW.json"), ("parent/new", "parent"),
                              ("parent", "parent/new.json")):
            with self.subTest(entry=entry, output=output):
                self.assert_invalid(self.snapshot("--create", entry,
                                                  output=f"{self.root.name}/{output}"))
        self.assertFalse((self.root / "NEW.json").exists())
        self.assertFalse((self.root / "parent").exists())

    def test_snapshot_rejects_incompatible_entries_and_missing_root(self):
        (self.root / "file").write_bytes(b"input")
        (self.root / "directory").mkdir()
        for args in ((), ("--edit", "missing"), ("--protect", "directory"),
                     ("--create", "file"), ("--create", "file/new"), ("--create", "../outside"),
                     ("--protect", "file", "--create", "FILE")):
            with self.subTest(args=args):
                self.assert_invalid(self.snapshot(*args))
                self.assertFalse(self.manifest.exists())
        self.assert_invalid(self.cli("snapshot", "--root", "absent",
                                     "--out", self.manifest.name, "--create", "new"))

    def test_rejects_invalid_manifest_paths(self):
        for path in ("", "../escape", "/absolute", "a/./b", "a/../b", "a//b", "a/",
                     r"a\b", "C:drive", "a:stream", "AUX.txt", "NUL .txt", "com¹.dat",
                     "CONOUT$", "lpt9", "bad?name", "trailing.", "space ", "control\t",
                     "surrogate\ud800", "split\u2028line", "spoof\u202etxt", "x" * 513):
            with self.subTest(path=path):
                self.manifest.write_bytes(manifest_bytes((path, "create")))
                self.assert_invalid(self.check("--json"))
        for paths in (("same", "same"), ("Case", "case"), ("dir", "DIR/file")):
            with self.subTest(paths=paths):
                self.manifest.write_bytes(manifest_bytes(*((path, "create") for path in paths)))
                self.assert_invalid(self.check("--json"))

    def test_rejects_invalid_manifest_structure_and_limits(self):
        bad_manifests = (
            b"", b"\xff", b"\xef\xbb\xbf" + manifest_bytes(("valid", "create")),
            b'{"schema":true,"files":[]}', b'{"schema":1.0,"files":[]}',
            b'{"schema":1,"schema":1,"files":[]}', b'{"schema":1,"files":[]}',
            b'{"schema":1,"files":[],"extra":0}', b'{"schema":1,"files":{}}',
            b'{"schema":1,"files":[{"path":"x","path":"y","role":"create","sha256":null}]}',
            b'{"schema":1,"files":[{"path":1,"role":"create","sha256":null}]}',
            b'{"schema":1,"files":[{"path":"x","role":[],"sha256":null}]}',
            b'{"schema":1,"files":[{"path":"x","role":"create","sha256":false}]}',
            b'{"schema":1,"files":[{"path":"x","role":"edit","sha256":null}]}',
            b'{"schema":1,"files":[{"path":"x","role":"create"}]}',
            manifest_bytes(("valid", "other")),
            manifest_bytes(("valid", "edit")).replace(DIGEST.encode(), b"A" * 64),
            manifest_bytes(*((f"file{i}", "create") for i in range(1001))),
            b" " * (handoff_guard.MAX_MANIFEST + 1),
        )
        for index, raw in enumerate(bad_manifests):
            with self.subTest(case=index):
                self.manifest.write_bytes(raw)
                self.assert_invalid(self.check("--json"))
        self.assert_invalid(self.cli("check", "--manifest", "absent.json"))

    def test_missing_permission_and_non_directory_parent(self):
        (self.root / "file").write_bytes(b"input")
        raw = manifest_bytes(("absent", "protect"), ("file/child", "create"), ("denied", "create"))
        lstat = Path.lstat

        def guarded_lstat(path, *args, **kwargs):
            if path.name == "denied":
                raise PermissionError("private detail")
            return lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", guarded_lstat):
            report = handoff_guard.build_report(self.root, raw)
        self.assertEqual(
            [(entry["status"], entry["blocked"], entry["after"]) for entry in report["files"]],
            [("missing", True, None), ("unreadable", True, None), ("unreadable", True, None)],
        )

    @unittest.skipUnless(os.name == "nt", "Windows extended paths")
    def test_windows_extended_paths_cannot_fill_pending_slot(self):
        def extended(path):
            value = str(path)
            if value.startswith("\\\\?\\"):
                return value
            if value.startswith("\\\\"):
                return "\\\\?\\UNC\\" + value[2:]
            return "\\\\?\\" + value

        self.assertEqual(self.snapshot("--create", "new.html").returncode, 0)
        out = self.root / "new.html"
        for root, dest in ((extended(self.root), out), (self.root, extended(out))):
            with self.subTest(root=root):
                self.assert_invalid(self.snapshot("--root", root, "--create", out.name, output=dest))
                self.assertFalse(out.exists())
                self.assert_invalid(self.check("--root", root, "--html", dest))
                self.assertFalse(out.exists())
        # Both spellings remain valid for a genuinely separate destination.
        self.assertEqual(self.check("--root", extended(self.root), "--html", "other.html").returncode, 0)
        self.assertTrue((self.cwd / "other.html").is_file())

    def test_redirected_chinese_output_is_utf8_on_legacy_code_pages(self):
        for encoding in ("cp1252", "cp936"):
            with self.subTest(encoding=encoding), patch.dict(os.environ, {"PYTHONIOENCODING": encoding}):
                self.manifest = self.cwd / (encoding + ".json")
                result = self.snapshot("--create", "等待新增", output=self.manifest)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("已生成交接清单", result.stdout)
                self.assertIn(hashlib.sha256(self.manifest.read_bytes()).hexdigest(), result.stdout)
                out = self.cwd / (encoding + ".html")
                result = self.check("--html", out)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("待创建 1", result.stdout)
                self.assertTrue(out.is_file())
                self.assert_invalid(self.check("--html", out))

    def test_pin_checks_raw_bytes_before_accessing_any_listed_file(self):
        raw = manifest_bytes(("保留.txt", "protect")) + b"\n"
        pin = hashlib.sha256(raw).hexdigest()
        changed = raw.replace(b"protect", b"edit")
        self.manifest.write_bytes(changed)
        out = self.cwd / "not-created.html"
        for supplied in (pin, pin[:63], "f" * 65, "z" * 64, ""):
            with self.subTest(supplied=supplied):
                result = self.check("--expect-sha256", supplied, "--json", "--html", out)
                self.assert_invalid(result)
                self.assertFalse(out.exists())
        with patch.object(handoff_guard, "read_entry") as read:
            for altered in (changed, raw.rstrip(), raw.replace(b"\n", b"\r\n")):
                with self.assertRaisesRegex(handoff_guard.GuardError, "指纹"):
                    handoff_guard.build_report(self.root, altered, pin)
            read.assert_not_called()

    def test_pinned_report_matches_json_including_non_ascii_names(self):
        name = "保护 & 样例🌿.txt"
        (self.root / name).write_bytes(b"private original")
        self.assertEqual(self.snapshot("--protect", name).returncode, 0)
        pin = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        out = self.cwd / "离线报告.html"
        flags = ("--expect-sha256", pin.upper(), "--json")
        for blocked in (False, True):
            if blocked:
                (self.root / name).write_bytes(b"private changed")
                out = self.cwd / "changed.html"
            with patch.dict(os.environ, {"PYTHONIOENCODING": "cp936"}):
                result = self.check(*flags, "--html", out)
            self.assertEqual(result.returncode, int(blocked), result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertTrue(result.stdout.isascii())
            doc = json.loads(result.stdout)
            self.assertTrue(doc["pinned"])
            self.assertEqual(doc["manifest_sha256"], pin)
            self.assertEqual(doc["files"][0]["path"], name)
            self.assertEqual(doc["files"][0]["blocked"], blocked)
            html = out.read_text("utf-8")
            for private in (str(self.cwd), "private original", "private changed", handoff_guard.MARKER):
                self.assertNotIn(private, html)
            tag = '<script id="guard-data" type="application/json">'
            self.assertEqual(html.count(tag), 1)
            payload = html.split(tag)[1].split("</script>")[0]
            self.assertNotRegex(payload, "[<>&]")
            self.assertEqual(doc, json.loads(payload))
            self.assertEqual(doc, json.loads(self.check(*flags).stdout))
            script, = re.findall(r"<script>(.*?)</script>", html, re.S)
            csp = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            self.assertIn("script-src 'sha256-" + csp + "'", html)

    def test_html_is_exclusive_and_never_fills_pending_slots(self):
        original = b"keep this report"
        out = self.cwd / "old.html"
        out.write_bytes(original)
        self.assertEqual(self.snapshot("--create", "new.html", "--create", "dir/sub").returncode, 0)
        raw = self.manifest.read_bytes()
        for target in (out, self.manifest, self.root / "NEW.HTML", self.root / "dir"):
            with self.subTest(target=target):
                self.assert_invalid(self.check("--json", "--html", target))
        self.assertEqual(out.read_bytes(), original)
        self.assertEqual(self.manifest.read_bytes(), raw)
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(self.check("--html", self.root / "ok.html").returncode, 0)
        self.assertTrue((self.root / "ok.html").is_file())

    def test_template_rejects_missing_or_duplicate_marker_and_escapes_script_data(self):
        raw = manifest_bytes(("pending", "create"))
        report = handoff_guard.build_report(self.root, raw)
        template = self.cwd / "guard.html"
        with patch.object(handoff_guard, "TEMPLATE", template):
            for bad in ("__GUARD_JSON__", handoff_guard.MARKER * 2):
                template.write_text(bad, encoding="utf-8")
                with self.assertRaises(handoff_guard.GuardError):
                    handoff_guard.html_bytes(report)
            template.write_text(handoff_guard.MARKER, encoding="utf-8")
            report["files"][0]["path"] = "</script><b> &"
            doc = handoff_guard.html_bytes(report).decode()
            self.assertEqual(doc.count("</script>"), 1)
            self.assertEqual(json.loads(doc.split(">", 1)[1].split("<", 1)[0]), report)

    def test_file_changed_during_read_blocks_even_for_edit(self):
        source = self.root / "edit"
        source.write_bytes(b"before")
        check_stat = handoff_guard.entry_stat
        calls = 0

        def modified(root, path):
            nonlocal calls
            calls += 1
            if calls == 3:
                source.write_bytes(b"different length")
            return check_stat(root, path)

        with patch.object(handoff_guard, "entry_stat", modified):
            report = handoff_guard.build_report(self.root, manifest_bytes(("edit", "edit")))
        self.assertEqual(report["verdict"], "blocked")
        self.assertEqual(report["files"][0]["status"], "unreadable")
        self.assertIsNone(report["files"][0]["after"])

    def test_symlink_entries_and_parents_are_blocked(self):
        outside = self.cwd / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_bytes(b"outside content")
        try:
            (self.root / "link").symlink_to(outside / "secret.txt")
            (self.root / "dangling").symlink_to(outside / "absent")
            (self.root / "parent").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"系统无法建立测试符号链接：{type(error).__name__}")

        self.manifest.write_bytes(manifest_bytes(
            ("link", "protect"), ("dangling", "create"), ("parent/secret.txt", "edit"),
        ))
        result = self.check("--json")
        self.assertEqual(result.returncode, 1, result.stderr)
        for entry in json.loads(result.stdout)["files"]:
            self.assertEqual((entry["status"], entry["blocked"], entry["after"]),
                             ("unreadable", True, None))
        self.assert_invalid(self.snapshot("--edit", "parent/secret.txt", output="fresh.json"))

    @unittest.skipUnless(os.name == "nt", "Windows Junction")
    def test_windows_junction_parent_is_blocked(self):
        (self.root / "target").mkdir()
        (self.root / "target" / "present").write_bytes(b"target content")
        junction = subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", "junction", "target"],
            cwd=self.root, capture_output=True, timeout=15,
        )
        self.assertEqual(junction.returncode, 0)
        self.manifest.write_bytes(manifest_bytes(("junction/present", "protect"),
                                                 ("junction/absent", "create")))
        result = self.check("--json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(
            [(entry["status"], entry["after"]) for entry in json.loads(result.stdout)["files"]],
            [("unreadable", None), ("unreadable", None)],
        )


if __name__ == "__main__":
    unittest.main()
