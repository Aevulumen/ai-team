"""CLI and filesystem contract tests using disposable deployments."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import skill_audit
else:
    import skill_audit


SCRIPT = Path(__file__).with_name("skill_audit.py").resolve()
TEMPLATE = "<!doctype html>" + skill_audit.DATA_SCRIPT


class SkillAuditTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "bot"
        self.repo = self.root / "repo"
        self.script = self.repo / "checks/skill_audit.py"
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.script)
        self.source = self.repo / "skills/ai-team"
        self.deploy = self.home / "skills/ai-team"
        (self.source / "references").mkdir(parents=True)
        for name in skill_audit.SKILL_FILES:
            (self.source / name).write_bytes(f"{name}\n".encode())
        shutil.copytree(self.source, self.deploy)
        soul = self.repo / "bots/neon/SOUL.md"
        soul.parent.mkdir(parents=True)
        soul.write_bytes(b"neon\n")
        shutil.copyfile(soul, self.home / "SOUL.md")
        self.template = self.script.with_suffix(".html")

    def cli(self, *args, script=None, home=None):
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script or self.script),
             "--bot-home", str(self.home if home is None else home), *map(str, args)],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=15,
        )

    def report(self, code, *args, **kwargs):
        result = self.cli("--json", *args, **kwargs)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stderr, "")
        report = json.loads(result.stdout)
        self.assertEqual(report["schema"], 1)
        self.assertIs(report["static_only"], True)
        self.assertEqual(report["verdict"], "drift" if code else "ok")
        self.assertNotIn(str(self.root), result.stdout)
        self.assertNotIn("neon\n", result.stdout)
        return report

    def invalid(self, result):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr)
        self.assertNotIn(str(self.root), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def mirror(self, name):
        target = self.home / f".{name}/skills/ai-team"
        shutil.copytree(self.source, target)
        return target

    def directory_link(self, link, target):
        if os.name == "nt":
            result = subprocess.run(
                ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
                capture_output=True, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            link.symlink_to(target, target_is_directory=True)

    def test_all_groups_match_and_default_brief_is_chinese(self):
        self.mirror("agents")
        self.mirror("claude")
        report = self.report(0)
        self.assertEqual(report["diagnosis"], "ok")
        for group, name, count in zip(report["groups"], ("deploy", "agents", "claude"), (11, 10, 10)):
            self.assertEqual(group["name"], name)
            self.assertEqual(group["state"], "ok")
            self.assertEqual(group["summary"], dict(ok=count, missing=0, changed=0, extra=0, unreadable=0))
            self.assertEqual(len(group["files"]), count)
            for item in group["files"]:
                self.assertNotIn("\\", item["path"])
                self.assertEqual(item["expected"], item["actual"])
                self.assertRegex(item["actual"], r"^[0-9a-f]{64}$")
                self.assertIs(item["matches_deploy"], None if name == "deploy" else True)
        brief = self.cli()
        self.assertEqual(brief.returncode, 0)
        self.assertIn("静态审计", brief.stdout)
        self.assertIn("无法证明会话", brief.stdout)

    def test_missing_mirrors_are_optional_but_missing_deploy_is_drift(self):
        groups = self.report(0)["groups"]
        for group in groups[1:]:
            self.assertEqual(group["state"], "absent")
            self.assertEqual(group["files"], [])
            self.assertEqual(sum(group["summary"].values()), 0)
        self.deploy.rename(self.deploy.with_name("uninspected"))
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "deploy_drift")
        self.assertEqual(report["groups"][0]["summary"]["missing"], 10)

    def test_partial_mirror_and_extra_names_are_reported_without_reading_extras(self):
        agents = self.mirror("agents")
        (agents / "references/git.md").unlink()
        (agents / "references/extra.txt").write_bytes(b"private content")
        (agents / "other").mkdir()
        (agents / "other/hidden.txt").write_bytes(b"private content")
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "mirror_lag")
        group = report["groups"][1]
        self.assertEqual(group["summary"], dict(ok=9, missing=1, changed=0, extra=2, unreadable=0))
        files = {item["path"]: item for item in group["files"]}
        prefix = ".agents/skills/ai-team/"
        self.assertEqual(files[prefix + "references/git.md"]["status"], "missing")
        self.assertIsNone(files[prefix + "references/git.md"]["matches_deploy"])
        for name in ("other", "references/extra.txt"):
            self.assertEqual(files[prefix + name], dict(
                path=prefix + name, status="extra", expected=None, actual=None, matches_deploy=None,
            ))

    def test_deploy_soul_and_skill_tree_extra_with_same_name_are_distinct(self):
        (self.deploy / "SOUL.md").write_bytes(b"unexpected skill entry")
        files = self.report(1)["groups"][0]["files"]
        by_path = {item["path"]: item for item in files}
        self.assertEqual(by_path["SOUL.md"]["status"], "ok")
        self.assertEqual(by_path["skills/ai-team/SOUL.md"]["status"], "extra")

    def test_crlf_differs_and_stale_mirror_has_distinct_diagnosis(self):
        agents = self.mirror("agents")
        old = b"SKILL.md\r\n"
        (agents / "SKILL.md").write_bytes(old)
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "mirror_lag")
        entry = report["groups"][1]["files"][0]
        self.assertEqual(entry["status"], "changed")
        self.assertEqual(entry["actual"], hashlib.sha256(old).hexdigest())
        self.assertEqual(entry["expected"], hashlib.sha256(b"SKILL.md\n").hexdigest())
        self.assertIs(entry["matches_deploy"], False)
        (self.deploy / "SKILL.md").write_bytes(old)
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "deploy_drift")
        self.assertIs(report["groups"][1]["files"][0]["matches_deploy"], True)
        (agents / "SKILL.md").write_bytes(b"another revision")
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "mixed")
        self.assertIs(report["groups"][1]["files"][0]["matches_deploy"], False)

    def test_wrong_file_type_is_unreadable(self):
        (self.home / "SOUL.md").unlink()
        (self.home / "SOUL.md").mkdir()
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "deploy_unreadable")
        soul = report["groups"][0]["files"][0]
        self.assertEqual(soul["status"], "unreadable")
        self.assertIsNone(soul["actual"])

    def test_old_deploy_with_aligned_or_equally_old_mirrors_and_partial_old_mirror(self):
        agents = self.mirror("agents")
        claude = self.mirror("claude")
        for name in skill_audit.SKILL_FILES:
            (self.deploy / name).write_bytes(b"old")
            (claude / name).write_bytes(b"old")
        (self.home / "SOUL.md").write_bytes(b"old")
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "deploy_drift")
        self.assertEqual(report["groups"][0]["summary"]["changed"], 11)
        self.assertEqual(report["groups"][1]["state"], "ok")
        self.assertTrue(all(item["matches_deploy"] is True for item in report["groups"][2]["files"]))
        for name in skill_audit.SKILL_FILES:
            (agents / name).write_bytes(b"old")
        (agents / "references/git.md").unlink()
        self.assertEqual(self.report(1)["diagnosis"], "mixed")

    def test_soul_only_and_soul_with_mirror_drift(self):
        agents = self.mirror("agents")
        (self.home / "SOUL.md").write_bytes(b"old")
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "deploy_drift")
        self.assertEqual(report["groups"][0]["summary"]["changed"], 1)
        (agents / "references/git.md").write_bytes(b"also old")
        self.assertEqual(self.report(1)["diagnosis"], "mixed")

    def test_unreadable_mirror_has_priority_over_other_mirror_drift(self):
        agents = self.mirror("agents")
        claude = self.mirror("claude")
        (claude / "SKILL.md").write_bytes(b"old")
        (agents / "SKILL.md").unlink()
        (agents / "SKILL.md").mkdir()
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "mirror_unreadable")
        self.assertEqual(report["groups"][1]["summary"]["unreadable"], 1)
        self.assertIn("读取权限或文件占用", report["note"])
        (self.home / "SOUL.md").write_bytes(b"old")
        self.assertEqual(self.report(1)["diagnosis"], "mixed")
        (self.home / "SOUL.md").unlink()
        (self.home / "SOUL.md").mkdir()
        self.assertEqual(self.report(1)["diagnosis"], "deploy_unreadable")

    @unittest.skipUnless(os.name == "nt", "Windows file locking")
    def test_exclusive_lock_on_mirror_file_reports_mirror_unreadable(self):
        import msvcrt

        agents = self.mirror("agents")
        with (agents / "SKILL.md").open("r+b") as stream:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            report = self.report(1)
        self.assertEqual(report["diagnosis"], "mirror_unreadable")
        row = report["groups"][1]["files"][0]
        self.assertEqual(row["path"], ".agents/skills/ai-team/SKILL.md")
        self.assertEqual(row["status"], "unreadable")
        self.assertIsNone(row["actual"])
        self.assertIsNone(row["matches_deploy"])

    @unittest.skipUnless(os.name == "nt", "Windows Junction behavior")
    def test_correct_claude_junction_is_link_only_while_consistent(self):
        (self.home / ".claude").mkdir()
        self.directory_link(self.home / ".claude/skills", self.home / "skills")
        group = self.report(0)["groups"][2]
        self.assertEqual(group["state"], "link")
        self.assertEqual(group["summary"]["ok"], 10)
        self.assertTrue(all(item["matches_deploy"] is True for item in group["files"]))
        (self.deploy / "SKILL.md").write_bytes(b"old")
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "deploy_drift")
        self.assertEqual(report["groups"][2]["state"], "drift")

    def test_arbitrary_link_is_unreadable(self):
        (self.home / ".claude").mkdir()
        self.directory_link(self.home / ".claude/skills", self.repo / "skills")
        report = self.report(1)
        self.assertEqual(report["diagnosis"], "mirror_unreadable")
        self.assertEqual(report["groups"][2]["summary"]["unreadable"], 10)

    def test_invalid_arguments_and_invalid_source_do_not_leak_paths(self):
        self.invalid(self.cli("--unknown", self.root))
        self.invalid(self.cli(home=""))
        self.invalid(self.cli(home=self.root / "missing"))
        self.invalid(self.cli(home=self.home / "SOUL.md"))
        (self.source / "references/git.md").unlink()
        self.invalid(self.cli("--json"))

    def test_html_does_not_follow_dangling_link_into_bot(self):
        self.template.write_text(TEMPLATE, encoding="utf-8")
        output, target = self.root / "report.html", self.home / "unexpected.html"
        try:
            output.symlink_to(target)
        except (OSError, NotImplementedError) as error:
            self.skipTest(str(error))
        self.invalid(self.cli("--html", output))
        self.assertTrue(output.is_symlink())
        self.assertFalse(target.exists())

    def test_html_target_is_exclusive_and_templates_require_exactly_one_marker(self):
        output = self.root / "audit.html"
        self.template.write_text(TEMPLATE, encoding="utf-8")
        output.write_bytes(b"keep exactly")
        self.invalid(self.cli("--html", output))
        self.assertEqual(output.read_bytes(), b"keep exactly")
        for invalid_template in ("", TEMPLATE * 2, skill_audit.MARKER):
            with self.subTest(template=invalid_template):
                self.template.write_text(invalid_template, encoding="utf-8")
                new = self.root / "new.html"
                self.invalid(self.cli("--json", "--html", new))
                self.assertFalse(new.exists())

    def test_html_cannot_write_through_bot_aliases(self):
        self.template.write_text(TEMPLATE, encoding="utf-8")
        alias = self.root / "alias"
        self.directory_link(alias, self.home)
        for root, home in ((self.home, self.home), (alias, self.home), (self.home, alias)):
            with self.subTest(root=root, home=home):
                self.invalid(self.cli("--html", root / "new.html", home=home))
                self.assertFalse((self.home / "new.html").exists())

    def test_html_embeds_identical_json_with_unsafe_filename_characters_escaped(self):
        self.template.write_text(TEMPLATE, encoding="utf-8")
        name = "汉字'&.txt" if os.name == "nt" else "汉字'<script>&.txt"
        (self.deploy / name).touch()
        output = self.root / "new.html"
        report = self.report(1, "--html", output)
        payload = output.read_text(encoding="utf-8").split('type="application/json">')[1].split("</script>")[0]
        self.assertFalse(set("<>&").intersection(payload))
        self.assertIn(r"\u0026", payload)
        self.assertEqual(json.loads(payload), report)

        # Windows forbids angle brackets in filenames. Exercise the renderer with synthetic JSON too.
        hostile = {"path": 'skills/ai-team/</script><script>alert("&")</script>'}
        synthetic = self.root / "synthetic.html"
        with patch.object(skill_audit, "CHECKS", self.template.parent):
            skill_audit.write_html(str(synthetic), self.home, hostile)
        html = synthetic.read_text(encoding="utf-8")
        payload = html.removeprefix(TEMPLATE.split(skill_audit.MARKER)[0]).removesuffix("</script>")
        self.assertFalse(set("<>&").intersection(payload))
        self.assertEqual(json.loads(payload), hostile)

    def test_repository_source_is_resolved_from_script_with_non_repo_cwd(self):
        # Supply a disposable bot from the actual checkout's raw bytes.
        root = SCRIPT.parents[1]
        for name in skill_audit.SKILL_FILES:
            shutil.copyfile(root / "skills/ai-team" / name, self.deploy / name)
        shutil.copyfile(root / "bots/neon/SOUL.md", self.home / "SOUL.md")
        report = self.report(0, script=SCRIPT)
        self.assertEqual(report["groups"][0]["summary"]["ok"], 11)

    def test_repository_template_embeds_cli_json_without_file_content(self):
        private_text = "private-deployment-content-used-only-in-this-fixture"
        (self.deploy / "SKILL.md").write_text(private_text, encoding="utf-8")
        output = self.root / "repository-template.html"
        expected = self.report(1, script=SCRIPT)
        self.assertEqual(self.report(1, "--html", output, script=SCRIPT), expected)

        html = output.read_text(encoding="utf-8")
        opening, closing = skill_audit.DATA_SCRIPT.split(skill_audit.MARKER)
        self.assertEqual(html.count(opening), 1)
        payload, terminator, _ = html.split(opening, 1)[1].partition(closing)
        self.assertEqual(terminator, closing)
        self.assertEqual(json.loads(payload), expected)
        self.assertNotIn(skill_audit.MARKER, html)
        self.assertNotIn(private_text, html)
        self.assertNotIn(self.root.name, html)


if __name__ == "__main__":
    unittest.main()
