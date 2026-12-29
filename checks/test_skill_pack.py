"""Exercise offline skill packaging without writing into the repository."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

if __package__:
    from . import skill_compare, skill_pack
else:
    import skill_compare
    import skill_pack


CHECKS = Path(__file__).resolve().parent
MEMBERS = ["ai-team/SKILL.md"] + [
    f"ai-team/references/{name}.md" for name in (
        "capabilities", "git", "models", "permissions", "persistence",
        "recovery", "review", "roles", "workflow",
    )
]


class SkillPackTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "skills" / "ai-team"
        (self.source / "references").mkdir(parents=True)
        for index, member in enumerate(MEMBERS):
            self.fixture_path(member).write_bytes(f"# 文档 {index}\r\n".encode("utf-8"))
        (self.source / "SKILL.md").write_bytes(b"\xef\xbb\xbf \t# Example \t\r\n\r\n ")
        self.output = self.root / "skill.zip"

    def fixture_path(self, member):
        return self.source / member.split("/", 1)[1]

    def run_cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(skill_pack, "SKILL_ROOT", self.source):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                status = skill_pack.main(args)
        return status, stdout.getvalue(), stderr.getvalue()

    def assert_cli_failure(self, message, target=None):
        if target is None:
            target = self.output
            self.assertFalse(os.path.lexists(target))
        status, stdout, stderr = self.run_cli("--out", str(target), "--json")
        self.assertEqual(status, 2)
        self.assertEqual(stdout, "")
        self.assertIn(message, stderr)
        self.assertNotIn(str(self.root), stderr)
        self.assertNotIn("Traceback", stderr)
        if target == self.output:
            self.assertFalse(os.path.lexists(target))
        return stderr

    def set_total_bytes(self, length):
        other_bytes = sum(self.fixture_path(member).stat().st_size for member in MEMBERS[1:])
        (self.source / "SKILL.md").write_bytes(b"a" * (length - other_bytes))

    def test_reproducibility_receipt_metadata_and_raw_bytes(self):
        status, stdout, stderr = self.run_cli("--out", str(self.output), "--json")
        self.assertEqual((status, stderr), (0, ""))
        receipt = json.loads(stdout)
        second = self.root / "second.zip"
        for member in MEMBERS:
            os.utime(self.fixture_path(member), (946684800, 946684800))
        second_receipt = skill_pack.pack(self.source, str(second))
        blob = self.output.read_bytes()
        self.assertEqual(blob, second.read_bytes())
        self.assertEqual(receipt, second_receipt)
        expected_files = []
        for member in MEMBERS:
            raw = self.fixture_path(member).read_bytes()
            expected_files.append({
                "path": member, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            })
        self.assertEqual(receipt, {
            "schema": 1, "sha256": hashlib.sha256(blob).hexdigest(),
            "size": len(blob), "count": 10, "files": expected_files,
        })
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(archive.namelist(), MEMBERS)
            self.assertEqual(archive.comment, b"")
            for info in archive.infolist():
                with self.subTest(member=info.filename):
                    self.assertEqual(archive.read(info), self.fixture_path(info.filename).read_bytes())
                    self.assertEqual(info.compress_type, zipfile.ZIP_STORED)
                    self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual((info.create_version, info.extract_version), (20, 20))
                    self.assertEqual(info.external_attr, (stat.S_IFREG | 0o644) << 16)
                    self.assertEqual((info.flag_bits, info.extra, info.comment), (0, b"", b""))

    def test_repository_cli_and_compare_use_an_unrelated_working_directory(self):
        command = [sys.executable, "-B", "-X", "utf8"]
        env = dict(os.environ, PYTHONIOENCODING="ascii")
        packed = subprocess.run(
            [*command, str(CHECKS / "skill_pack.py"), "--out", self.output.name, "--json"],
            cwd=self.root, env=env, capture_output=True, encoding="utf-8", check=True,
        )
        self.assertEqual(packed.stderr, "")
        receipt = json.loads(packed.stdout)
        second = self.root / "中文第二包.zip"
        brief = subprocess.run(
            [*command, str(CHECKS / "skill_pack.py"), "--out", second.name],
            cwd=self.root, env=env, capture_output=True, encoding="utf-8", check=True,
        )
        self.assertEqual(brief.stderr, "")
        self.assertIn("技能包已创建", brief.stdout)
        self.assertIn(receipt["sha256"], brief.stdout)
        failure = subprocess.run(
            [*command, str(CHECKS / "skill_pack.py"), "--out", second.name],
            cwd=self.root, env=env, capture_output=True, encoding="utf-8",
        )
        self.assertEqual((failure.returncode, failure.stdout), (2, ""))
        self.assertIn("输出目标已存在", failure.stderr)
        result = skill_compare.compare_packages(self.output, second)
        self.assertEqual(result["summary"]["unchanged"], 10)
        self.assertEqual(result["before"]["sha256"], receipt["sha256"])
        self.assertEqual(result["after"]["sha256"], receipt["sha256"])
        _, documents = skill_compare.read_package(self.output, "技能包")
        self.assertEqual(list(documents), MEMBERS)
        for member, document in documents.items():
            self.assertEqual(document.raw, (CHECKS.parent / "skills" / member).read_bytes())

    def test_missing_and_extra_entries(self):
        skill = self.source / "SKILL.md"
        skill.unlink()
        self.assert_cli_failure("缺少白名单条目")
        skill.write_bytes(b"# restored")
        for path, directory in (
            (self.source / "SOUL.md", False),
            (self.source / "references" / "extra.md", False),
            (self.source / "nested", True),
        ):
            with self.subTest(path=path.name):
                if directory:
                    path.mkdir()
                else:
                    path.touch()
                self.assert_cli_failure("额外文件或目录")
                if directory:
                    path.rmdir()
                else:
                    path.unlink()
        (self.source / "references" / "workflow.md").unlink()
        self.assert_cli_failure("缺少白名单条目")

    def test_non_regular_source_files_and_directories(self):
        skill = self.source / "SKILL.md"
        skill.unlink()
        skill.mkdir()
        self.assert_cli_failure("必须是普通文件或目录")
        skill.rmdir()
        skill.write_bytes(b"# restored")
        references = self.source / "references"
        references.rename(self.root / "references")
        references.touch()
        self.assert_cli_failure("必须是普通文件或目录")

    @unittest.skipUnless(hasattr(os, "mkfifo"), "需要支持 FIFO 的系统")
    def test_named_pipe_is_rejected_without_opening_it(self):
        skill = self.source / "SKILL.md"
        skill.unlink()
        os.mkfifo(skill)
        self.assert_cli_failure("必须是普通文件或目录")

    def test_invalid_documents(self):
        for data, expected in (
            (b"", "为空"), (b"\xef\xbb\xbf", "为空"),
            (b" \t\r\n ", "仅含空白"),
            (b"\xef\xbb\xbf \t\r\n ", "仅含空白"),
            ("\u3000\u00a0\n".encode("utf-8"), "仅含空白"),
            (b"secret\x00content", "含 NUL"), (b"secret\xffcontent", "不是有效的 UTF-8"),
        ):
            with self.subTest(data=data):
                (self.source / "SKILL.md").write_bytes(data)
                self.assertNotIn("secret", self.assert_cli_failure(expected))

    def test_logical_line_limit(self):
        skill = self.source / "SKILL.md"
        valid = ("x\r\n" * 4095 + "尾").encode("utf-8")
        skill.write_bytes(valid)
        self.assertEqual(self.run_cli("--out", str(self.output))[0], 0)
        skill.write_bytes(valid + "\u2028x".encode("utf-8"))
        self.output.unlink()
        self.assert_cli_failure("超过 4096 个逻辑行")

    def test_zip_and_input_byte_limits(self):
        baseline, receipt = skill_pack.build_package(self.source)
        overhead = len(baseline) - sum(entry["size"] for entry in receipt["files"])
        exact = skill_pack.MAX_BYTES - overhead
        self.set_total_bytes(exact)
        self.assertEqual(skill_pack.pack(self.source, str(self.output))["size"], skill_pack.MAX_BYTES)
        self.assertEqual(self.output.stat().st_size, skill_pack.MAX_BYTES)
        self.output.unlink()
        self.set_total_bytes(exact + 1)
        self.assert_cli_failure("生成的 ZIP 超过 2 MiB")
        self.set_total_bytes(skill_pack.MAX_BYTES)
        self.assert_cli_failure("生成的 ZIP 超过 2 MiB")
        self.set_total_bytes(skill_pack.MAX_BYTES + 1)
        self.assert_cli_failure("总字节数超过 2 MiB")

    def test_output_conflicts_and_missing_parent(self):
        existing = self.root / "existing.zip"
        existing.write_bytes(b"original")
        self.assert_cli_failure("输出目标已存在", existing)
        self.assertEqual(existing.read_bytes(), b"original")
        self.assert_cli_failure("输出目标已存在", self.root / "skills")
        self.assert_cli_failure("父目录", self.root / "missing" / "skill.zip")
        self.assertFalse((self.root / "missing").exists())
        self.assert_cli_failure("父目录", existing / "skill.zip")
        self.assert_cli_failure("路径无效", str(self.root / "directory") + os.sep)
        self.assert_cli_failure("路径无效", str(self.root / "directory") + os.sep + ".")
        self.assertFalse((self.root / "directory").exists())

    def test_concurrent_creation_has_only_one_winner(self):
        def attempt():
            try:
                return skill_pack.pack(self.source, str(self.output))
            except skill_pack.PackError as error:
                return str(error)

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(lambda _: attempt(), range(2)))
        failures = [outcome for outcome in outcomes if isinstance(outcome, str)]
        self.assertEqual(failures, ["输出目标已存在。"])
        successes = [outcome for outcome in outcomes if isinstance(outcome, dict)]
        receipt, _ = skill_compare.read_package(self.output, "技能包")
        self.assertEqual([outcome["sha256"] for outcome in successes], [receipt["sha256"]])

    def test_output_ordinary_path_aliases(self):
        for destination in (
            self.source / "new.zip",
            self.source / "references" / "new.zip",
            self.root / "skills" / ".." / "skills" / "ai-team" / "new.zip",
        ):
            with self.subTest(destination=destination):
                self.assert_cli_failure("技能来源树内", destination)
                self.assertFalse(destination.exists())
        outside = self.root / "skills" / ".." / "outside.zip"
        self.assertEqual(self.run_cli("--out", str(outside))[0], 0)
        self.assertTrue((self.root / "outside.zip").is_file())

    @unittest.skipUnless(os.name == "nt", "需要 Windows 路径语义")
    def test_windows_case_device_stream_and_trailing_aliases(self):
        self.assert_cli_failure("技能来源树内", self.source.with_name("AI-TEAM") / "NEW.zip")
        for path in (
            self.root / "NUL.zip", self.root / "container:stream",
            self.source.with_name("ai-team.") / "new.zip", self.root / "new.zip ",
        ):
            with self.subTest(path=path):
                self.assert_cli_failure("路径无效", path)
        self.assertFalse((self.source / "new.zip").exists())

    def create_symlink(self, alias, target, directory=False):
        try:
            alias.symlink_to(target, target_is_directory=directory)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"无法在临时目录创建软链接（错误码 {getattr(error, 'errno', None)}）")

    def test_source_file_symlink(self):
        skill = self.source / "SKILL.md"
        target = self.root / "other.md"
        skill.rename(target)
        self.create_symlink(skill, target)
        self.assert_cli_failure("链接")

    def test_source_hardlink_to_file_outside_source_tree(self):
        path = self.source / "references" / "review.md"
        external_fixture = self.root / "other.md"
        path.unlink()
        external_fixture.write_bytes(b"# private fixture")
        os.link(external_fixture, path)
        self.assertNotIn("private fixture", self.assert_cli_failure("存在硬链接"))

    def test_source_hardlink_added_between_stat_and_open(self):
        skill = self.source / "SKILL.md"
        skill.write_bytes(b"# private fixture")
        open_source = skill_pack.open_source

        def add_link_before_open(path, flags):
            self.assertEqual(Path(path), skill)
            os.link(skill, self.root / "other.md")
            return open_source(path, flags)

        with patch.object(skill_pack, "open_source", side_effect=add_link_before_open):
            self.assertNotIn("private fixture", self.assert_cli_failure("存在硬链接"))

    def test_source_directory_symlink(self):
        references = self.source / "references"
        target = self.root / "references"
        references.rename(target)
        self.create_symlink(references, target, directory=True)
        self.assert_cli_failure("链接")

    def test_destination_symlinks(self):
        alias = self.root / "alias"
        self.create_symlink(alias, self.source / "references", directory=True)
        self.assert_cli_failure("技能来源树内", alias / "new.zip")
        self.assertFalse((self.source / "references" / "new.zip").exists())
        dangling = self.root / "dangling.zip"
        target = self.root / "missing.zip"
        self.create_symlink(dangling, target)
        self.assert_cli_failure("输出目标已存在", dangling)
        self.assertTrue(dangling.is_symlink())
        self.assertFalse(target.exists())

    @unittest.skipUnless(os.name == "nt", "需要 Windows 目录联接")
    def test_windows_junction_alias_and_linked_source(self):
        def junction(alias, target):
            result = subprocess.run(
                ["cmd.exe", "/d", "/c", "mklink", "/J", str(alias), str(target)],
                cwd=self.root, capture_output=True,
            )
            if result.returncode:
                self.skipTest("无法在临时目录创建 Windows 目录联接")

        alias = self.root / "alias"
        junction(alias, self.source / "references")
        self.assert_cli_failure("技能来源树内", alias / "new.zip")
        self.assertFalse((self.source / "references" / "new.zip").exists())

        skills = self.source.parent
        outside = self.root / "relocated"
        skills.rename(outside)
        junction(skills, outside)
        self.assert_cli_failure("重解析点")

    def test_invalid_arguments_suppress_path_and_argument_text(self):
        code, stdout, stderr = self.run_cli("--unknown", str(self.root / "private"))
        self.assertEqual((code, stdout), (2, ""))
        self.assertIn("参数无效", stderr)
        self.assertNotIn(str(self.root), stderr)
        self.assertNotIn("--unknown", stderr)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
