"""Exercise the offline comparison CLI against isolated, synthetic ZIPs."""

import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile
import zlib


REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "checks" / "skill_compare.py"
TEMPLATE = SCRIPT.with_suffix(".html")
SKILL = "ai-team/SKILL.md"
DATA_START = '<script id="compare-data" type="application/json">'
MARKER = "__COMPARE_JSON__"


def metadata(raw):
    return {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}


class SkillCompareTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.before = self.make_zip("old.zip", {SKILL: "同一份技能\n"})

    def make_zip(self, filename, entries, compression=zipfile.ZIP_STORED):
        path = self.root / filename
        pairs = entries.items() if isinstance(entries, dict) else entries
        with zipfile.ZipFile(path, "w", compression=compression) as archive:
            for key, content in pairs:
                archive.writestr(key, content)
        return path

    def cli(self, before, after, *args, cwd=REPO, script=SCRIPT):
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), str(before), str(after), *map(str, args)],
            cwd=cwd, capture_output=True, encoding="utf-8", timeout=15,
        )

    def report(self, before, after, code, *args, **kwargs):
        result = self.cli(before, after, "--json", *args, **kwargs)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def rejected(self, before, after, *args, **kwargs):
        result = self.cli(before, after, "--json", *args, **kwargs)
        self.assertEqual(result.returncode, 2, result.stdout or result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertRegex(result.stderr, r"[\u4e00-\u9fff]")
        for private in (str(self.root), "Traceback", "private-payload"):
            self.assertNotIn(private, result.stderr)
        return result.stderr

    def test_identical_zip_json_and_chinese_brief(self):
        report = self.report(self.before, self.before, 0)
        digest = hashlib.sha256(self.before.read_bytes()).hexdigest()
        self.assertEqual(report["schema"], 1)
        self.assertEqual(report["before"], {"name": "old.zip", "sha256": digest, "count": 1})
        self.assertEqual(report["after"], report["before"])
        self.assertEqual(report["summary"], {"added": 0, "removed": 0, "modified": 0, "unchanged": 1})
        side = metadata("同一份技能\n".encode())
        self.assertEqual(report["files"], [{
            "path": SKILL, "status": "unchanged", "before": side, "after": side,
            "additions": 0, "deletions": 0, "format_only": False, "diff": [],
        }])
        result = self.cli(self.before, self.before)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        for phrase in ("无变化 1", "静态源文件对比", "已安装、已加载或权限已生效", "JSON 和 HTML 报告包含文档差异"):
            self.assertIn(phrase, result.stdout)

    def test_json_survives_windows_code_page_redirection(self):
        after = self.make_zip("changed.zip", {SKILL: "新内容 🎉\n"})
        expected = self.report(self.before, after, 1)
        output = self.root / "cp936.html"
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(self.before), str(after), "--json", "--html", str(output)],
            env={**os.environ, "PYTHONIOENCODING": "cp936:strict"},
            cwd=self.root, capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertEqual(json.loads(result.stdout), expected)
        self.assertIn("+新内容 🎉", expected["files"][0]["diff"])
        embedded = output.read_text(encoding="utf-8").split(DATA_START)[1].split("</script>")[0]
        self.assertEqual(json.loads(embedded), expected)

    def test_repacking_and_directory_entries_do_not_change_file_bytes(self):
        guide = "ai-team/参考/使用.MD"
        before = self.make_zip("before.zip", [(SKILL, "技能\n"), (guide, "指南\n")])
        after = self.make_zip("after.zip", [(guide, "指南\n"), ("ai-team/参考/", b""),
                                           ("ai-team/", b""), (SKILL, "技能\n")], zipfile.ZIP_DEFLATED)
        report = self.report(before.name, after.name, 0, cwd=self.root)
        self.assertEqual(report["summary"], {"added": 0, "removed": 0, "modified": 0, "unchanged": 2})
        self.assertNotEqual(report["before"]["sha256"], report["after"]["sha256"])
        self.assertEqual([item["path"] for item in report["files"]], [SKILL, guide])

    def test_all_file_statuses_and_reverse_direction(self):
        removed, added = "ai-team/旧说明.md", "ai-team/新说明.md"
        same = "ai-team/保留.md"
        old_text = "标题\n-- 旧文\n+ 上下文\n结尾\n".encode()
        new_text = "标题\n++ 新文\n+ 上下文\n结尾\n".encode()
        before = self.make_zip("before.zip", {SKILL: old_text, removed: "旧\n文档\n", same: "一致"})
        after = self.make_zip("新版.zip", {same: "一致", added: "新\n文档\n", SKILL: new_text})
        report = self.report(before, after, 1)
        self.assertEqual(report["after"]["name"], after.name)
        expected_summary = {"added": 1, "removed": 1, "modified": 1, "unchanged": 1}
        self.assertEqual(report["summary"], expected_summary)
        self.assertEqual([item["path"] for item in report["files"]], sorted((SKILL, same, added, removed)))
        files = {item["path"]: item for item in report["files"]}
        self.assertEqual(files[SKILL], {
            "path": SKILL, "status": "modified", "before": metadata(old_text), "after": metadata(new_text),
            "additions": 1, "deletions": 1, "format_only": False,
            "diff": ["@@ -1,4 +1,4 @@", " 标题", "--- 旧文", "+++ 新文", " + 上下文", " 结尾"],
        })
        self.assertIsNone(files[added]["before"])
        self.assertEqual(files[added]["status"], "added")
        self.assertEqual(files[added]["diff"], ["@@ -0,0 +1,2 @@", "+新", "+文档"])
        self.assertIsNone(files[removed]["after"])
        self.assertEqual(files[removed]["status"], "removed")
        self.assertEqual(files[removed]["diff"], ["@@ -1,2 +0,0 @@", "-旧", "-文档"])

        reverse = self.report(after, before, 1)
        self.assertEqual(reverse["summary"], expected_summary)
        self.assertEqual(reverse["before"], report["after"])
        self.assertEqual(reverse["after"], report["before"])
        for item in reverse["files"]:
            original = files[item["path"]]
            self.assertEqual(item["before"], original["after"])
            self.assertEqual(item["after"], original["before"])
            self.assertEqual(item["additions"], original["deletions"])
            self.assertEqual(item["deletions"], original["additions"])
        reversed_files = {item["path"]: item for item in reverse["files"]}
        self.assertEqual(reversed_files[SKILL]["diff"][2:4], ["-++ 新文", "+-- 旧文"])
        self.assertEqual(reversed_files[added]["status"], "removed")
        self.assertEqual(reversed_files[removed]["status"], "added")

    def test_bom_line_endings_final_newline_and_empty_files(self):
        newline = "ai-team/newline.md"
        final = "ai-team/final.md"
        empty_added, empty_removed = "ai-team/empty-added.md", "ai-team/empty-removed.md"
        before = self.make_zip("before.zip", {SKILL: "汉字\n", newline: "甲\n乙\n", final: "结束\n",
                                              empty_removed: b""})
        after = self.make_zip("after.zip", {SKILL: "\ufeff汉字\n", newline: "甲\r\n乙\r\n", final: "结束",
                                            empty_added: b""})
        report = self.report(before, after, 1)
        self.assertEqual(report["summary"], {"added": 1, "removed": 1, "modified": 3, "unchanged": 0})
        files = {item["path"]: item for item in report["files"]}
        for path in (SKILL, newline, final):
            item = files[path]
            self.assertEqual(item["status"], "modified")
            self.assertNotEqual(item["before"]["sha256"], item["after"]["sha256"])
            self.assertTrue(item["format_only"])
        for path in (empty_added, empty_removed):
            self.assertFalse(files[path]["format_only"])
        for item in files.values():
            self.assertEqual((item["additions"], item["deletions"], item["diff"]), (0, 0, []))

    def test_unified_diff_preserves_bounded_context_for_each_hunk(self):
        old = [f"第{i}行" for i in range(16)]
        new = old.copy()
        new[1], new[14] = "首段修改", "末段修改"
        before = self.make_zip("before.zip", {SKILL: "\u2028".join(old)})
        after = self.make_zip("after.zip", {SKILL: "\n".join(new)})
        item, = self.report(before, after, 1)["files"]
        self.assertEqual(item["diff"], ["@@ -1,5 +1,5 @@", " 第0行", "-第1行", "+首段修改",
                                       " 第2行", " 第3行", " 第4行", "@@ -12,5 +12,5 @@",
                                       " 第11行", " 第12行", " 第13行", "-第14行", "+末段修改", " 第15行"])
        self.assertEqual((item["additions"], item["deletions"]), (2, 2))

    def test_invalid_arguments_and_input_files_return_sanitized_errors(self):
        garbled = self.root / "private-payload.zip"
        garbled.write_bytes(b"private-payload")
        truncated = self.root / "truncated.zip"
        truncated.write_bytes(self.before.read_bytes()[:-8])
        for path in (self.root / "missing.zip", self.root, garbled, truncated):
            with self.subTest(path=path.name):
                self.assertIn("新包", self.rejected(self.before, path))
        self.assertIn("旧包", self.rejected(garbled, self.before))
        self.assertIn("参数无效", self.rejected(self.before, self.before, "--private-payload"))

    def test_invalid_paths_and_non_utf8_markdown_are_rejected(self):
        for name in ("/ai-team/file.md", "C:/ai-team/file.md", "AI-team/file.md", "ai-team/../file.md",
                     "ai-team/./file.md", "ai-team//file.md", "ai-team/file.md:stream", "ai-team/NUL.md",
                     "ai-team/file.md ", "ai-team/file.txt", "elsewhere/file.md",
                     "ai-team/x\n.md", "ai-team", "elsewhere/"):
            with self.subTest(name=name):
                bad = self.make_zip("bad.zip", {SKILL: "技能", name: ""})
                self.rejected(self.before, bad)

        bad = self.make_zip("bad.zip", {SKILL: "技能", "ai-team/file!.md": ""})
        original = bad.read_bytes()
        # On Windows ZipInfo normalizes backslashes when it writes a fixture.
        for safe, invalid in ((b"file!.md", b"file\0.md"), (b"ai-team/file!", b"ai-team\\file!")):
            bad.write_bytes(original.replace(safe, invalid))
            self.rejected(self.before, bad)
        for entries in ({"ai-team/usage.md": "说明"}, {"ai-team/skill.md": "技能"},
                        {SKILL: b"private-payload\xff"}, {SKILL: b"private-payload\0"}):
            self.rejected(self.before, self.make_zip("bad.zip", entries))

    def test_duplicate_case_and_file_directory_conflicts(self):
        cases = (
            [SKILL, SKILL], [SKILL, "ai-team/skill.md"],
            [SKILL, "ai-team/ref/a.md", "ai-team/Ref/b.md"],
            [SKILL, "ai-team/ref.md", "ai-team/ref.md/b.md"],
            [SKILL, "ai-team/ref.md/", "ai-team/ref.md"],
            [SKILL, "ai-team/ref/", "ai-team/ref/"],
        )
        for names in cases:
            with self.subTest(names=names), warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="Duplicate name:", category=UserWarning)
                bad = self.make_zip("bad.zip", [(name, b"") for name in names])
                self.rejected(self.before, bad)

    def test_special_encrypted_and_corrupted_entries_are_rejected(self):
        for kind in (stat.S_IFLNK, stat.S_IFIFO, stat.S_IFDIR):
            entry = zipfile.ZipInfo("ai-team/special.md")
            entry.create_system = 3
            entry.external_attr = (kind | 0o644) << 16
            bad = self.make_zip("bad.zip", [(SKILL, b"ok"), (entry, b"outside")])
            self.rejected(self.before, bad)
        bad = self.make_zip("bad.zip", {SKILL: "技能", "ai-team/ref/": "数据"})
        self.rejected(self.before, bad)

        original = self.make_zip("bad.zip", {SKILL: b"private-payload"}).read_bytes()
        central = original.index(b"PK\x01\x02")
        for offset in (6, central + 8):
            with self.subTest(offset=offset):
                encrypted = bytearray(original)
                encrypted[offset] |= 0x01
                bad.write_bytes(encrypted)
                self.rejected(self.before, bad)
        bad.write_bytes(original.replace(b"private-payload", b"changed-payload"))
        self.rejected(self.before, bad)

        deflated = self.make_zip("bad.zip", {SKILL: "actual content"}, zipfile.ZIP_DEFLATED)
        forged = bytearray(deflated.read_bytes())
        central = forged.index(b"PK\x01\x02")
        for crc_offset, size_offset in ((14, 22), (central + 16, central + 24)):
            struct.pack_into("<I", forged, crc_offset, zlib.crc32(b"actual"))
            struct.pack_into("<I", forged, size_offset, len(b"actual"))
        deflated.write_bytes(forged)
        self.rejected(self.before, deflated)

    def test_streamed_deflate_and_small_zip64_packages_are_supported(self):
        class Unseekable(io.BytesIO):
            def seek(self, *_args):
                raise io.UnsupportedOperation("seek")

        buffer = Unseekable()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            with archive.open(SKILL, "w", force_zip64=True) as stream:
                stream.write("同一份技能\n".encode())
        streamed = self.root / "streamed.zip"
        streamed.write_bytes(buffer.getvalue())
        self.report(self.before, streamed, 0)

    def test_zip_size_entry_count_unpacked_size_path_and_line_limits(self):
        big_zip = self.root / "big.zip"
        big_zip.write_bytes(b"\0" * (2 * 1024 * 1024 + 1))
        many_entries = {f"ai-team/{index}/": b"" for index in range(128)}
        many_entries[SKILL] = b"ok"
        too_many = self.make_zip("many.zip", many_entries)
        expanded = self.make_zip("expanded.zip", {SKILL: b"a" * (1024 * 1024),
                                                   "ai-team/extra.md": b"b" * (1024 * 1024 + 1)},
                                 zipfile.ZIP_DEFLATED)
        lines = self.make_zip("lines.zip", {SKILL: b"a\n" * 4097})
        long_path = self.make_zip("path.zip", {SKILL: b"ok", "ai-team/" + "a/" * 253 + "b.md": b""})
        for package in (big_zip, too_many, expanded, lines, long_path):
            with self.subTest(package=package.name):
                self.assertIn("上限", self.rejected(self.before, package))

    def test_real_template_escapes_embedded_data_and_matches_json(self):
        after = self.make_zip("新版&技能.zip", {SKILL: "</script><script>alert(1)</script> & 新文\n"})
        output = self.root / "对比.html"
        report = self.report(self.before, after, 1, "--html", output, cwd=self.root)
        encoded = output.read_bytes()
        self.assertFalse(encoded.startswith(b"\xef\xbb\xbf"))
        html = encoded.decode("utf-8")
        embedded = re.findall(re.escape(DATA_START) + r"(.*?)</script>", html, flags=re.DOTALL)
        self.assertEqual(len(embedded), 1)
        self.assertEqual(json.loads(embedded[0]), report)
        for unsafe, escape in (("<", r"\u003c"), (">", r"\u003e"), ("&", r"\u0026")):
            self.assertNotIn(unsafe, embedded[0])
            self.assertIn(escape, embedded[0])
        self.assertNotIn(MARKER, html)
        self.assertNotIn("</script><script>alert(1)</script>", html)
        self.assertEqual(html, TEMPLATE.read_text(encoding="utf-8").replace(MARKER, embedded[0]))

    def test_html_refuses_to_overwrite_and_uses_an_existing_parent(self):
        after = self.make_zip("after.zip", {SKILL: "修改"})
        output = self.root / "existing.html"
        output.write_bytes(b"original")
        self.assertIn("已存在", self.rejected(self.before, after, "--html", output))
        self.assertEqual(output.read_bytes(), b"original")
        old_zip = self.before.read_bytes()
        self.rejected(self.before, after, "--html", self.before)
        self.assertEqual(self.before.read_bytes(), old_zip)
        missing_parent = self.root / "missing" / "out.html"
        self.rejected(self.before, after, "--html", missing_parent)
        self.assertFalse(missing_parent.parent.exists())
        created = self.root / "new.html"
        result = self.cli(self.before, after, "--html", created)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("修改 1", result.stdout)
        self.assertTrue(created.is_file())

    def test_html_refuses_dangling_output_link(self):
        output, target = self.root / "report.html", self.root / "unexpected.html"
        try:
            output.symlink_to(target)
        except (OSError, NotImplementedError) as error:
            self.skipTest(str(error))
        self.rejected(self.before, self.before, "--html", output)
        self.assertTrue(output.is_symlink())
        self.assertFalse(target.exists())

    def test_template_requires_exactly_one_complete_marker(self):
        script = self.root / SCRIPT.name
        script.write_bytes(SCRIPT.read_bytes())
        shared = SCRIPT.with_name("skill_audit.py")
        (self.root / shared.name).write_bytes(shared.read_bytes())
        template = script.with_suffix(".html")
        output = self.root / "new.html"
        complete = DATA_START + MARKER + "</script>"
        self.rejected(self.before, self.before, "--html", output, script=script)
        for body in ("", MARKER, complete * 2, complete + MARKER, DATA_START + MARKER):
            with self.subTest(body=body):
                template.write_text(body, encoding="utf-8")
                error = self.rejected(self.before, self.before, "--html", output, script=script)
                self.assertIn("完整的数据标记", error)
                self.assertFalse(output.exists())

    def test_broken_stdout_returns_a_chinese_output_error(self):
        # Use an unconnected pipe as stdout in case the child starts immediately.
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        with os.fdopen(write_fd, "wb") as stdout:
            result = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(SCRIPT), str(self.before), str(self.before), "--json"],
                cwd=REPO, stdout=stdout, stderr=subprocess.PIPE, encoding="utf-8", timeout=15,
            )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stderr.strip(), "无法写入标准输出。")


if __name__ == "__main__":
    unittest.main()
