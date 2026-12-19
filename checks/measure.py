"""Compare like-for-like local text. No requests, downloads or session files."""

import hashlib
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

import tiktoken

BASE = "49a3793c46887c6e54e775ba31bde6fc073c2531"
ROOT = Path(__file__).resolve().parents[1]
# Use a verified local table in memory. Some Windows distributions ship CRLF.
vocab = Path(sys.argv[1]).read_bytes().replace(b"\r\n", b"\n")
if hashlib.sha256(vocab).hexdigest() != "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d":
    raise SystemExit("Expected the o200k_base.tiktoken table")
with patch("tiktoken.load.read_file_cached", return_value=vocab):
    enc = tiktoken.get_encoding("o200k_base")


def sections(doc, *headings):
    result = []
    for heading in headings:
        level = heading.index(" ")
        pattern = rf"^{re.escape(heading)}.*?(?=^#{{1,{level}}} |\Z)"
        match, = re.findall(pattern, doc, re.M | re.S)
        result.append(match)
    return "".join(result)


def scenarios(read):
    soul = read("bots/neon/SOUL.md")
    team = read("skills/ai-team/SKILL.md")
    wf, caps, git, perm, models, review, recovery = (
        read(f"skills/ai-team/references/{name}.md")
        for name in ("workflow", "capabilities", "git", "permissions", "models", "review", "recovery")
    )

    def entry(action):
        row, = [s for s in caps.splitlines(True) if s.startswith(f"| `{action}` |")]
        return [soul, team, row]

    levels, _ = sections(wf, "## 一、", "## 二、").split("### 完整 GitHub PR 交付轨")
    plan = [levels, sections(perm, "## 一、")]
    commit = sections(git, "## 一、", "## 二、")
    worker = [
        sections(wf, "## 四、", "## 七、"),
        sections(models, "## 一、", "## 二、", "## 三、", "## 四、"),
        sections(perm, "## 五、"),
    ]
    engineering = sections(review, "## 一、", "### 2. Themis", "### 3. 动态", "## 三、", "## 四、", "## 六、")
    pr = sections(wf, "### 完整 GitHub", "## 五、", "### 1. 合并后")
    gates = sections(perm, "## 三、", "## 四、")
    return {
        "Neon 常驻": [soul],
        "项目交接": [read("skills/ai-team-dispatch/SKILL.md")],
        "团队入口": [team],
        "跨会话回传": [soul, team, sections(wf, "## 八、")],
        "只读规划": entry("plan") + plan,
        "仅生成提交信息": entry("git-commit") + [commit],
        "本地后端派发": entry("develop") + plan + worker + [sections(wf, "## 三、"), sections(perm, "## 二、", "## 四、"), commit],
        "独立工程审查": entry("eng-review") + worker + [engineering],
        "PR 合并核验": entry("full-delivery") + worker + [pr, review, sections(git, "## 三、"), gates],
        "未知状态恢复": [soul, team, sections(wf, "## 七、"), sections(recovery, "## 1.", "## 2.", "## 6.")],
        "分支清理": entry("cleanup") + [sections(wf, "### 4. 任务生命周期"), gates, sections(git, "## 三、")],
        "手动模型巡检": entry("model-update") + [models, read("skills/ai-team/references/roles.md")],
    }


def count(parts):
    return sum(len(enc.encode_ordinary(p)) for p in parts)


def read_baseline(path):
    obj = f"{BASE}:{path}"
    try:
        return subprocess.check_output(["git", "--no-lazy-fetch", "cat-file", "blob", obj], cwd=ROOT).decode()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(
            f"Cannot read {obj} offline. Git with --no-lazy-fetch and local baseline objects are required."
        ) from exc


old = scenarios(read_baseline)
new = scenarios(lambda path: (ROOT / path).read_text(encoding="utf8"))
for action in old:
    before, after = count(old[action]), count(new[action])
    print(f"{action} {before} -> {after} ({after / before - 1:+.1%})")
    assert after < before, action

# Check the repository's relative Markdown links, including workflow anchors.
links = 0
for doc in [ROOT / "README.md", ROOT / "checks/README.md", *ROOT.glob("skills/**/*.md"), *ROOT.glob("bots/**/*.md")]:
    for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf8")):
        if "://" in link:
            continue
        name, _, anchor = link.partition("#")
        target = (doc.parent / name).resolve() if name else doc
        assert target.is_relative_to(ROOT) and target.is_file(), (doc, link)
        if anchor:
            titles = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf8"), re.M)
            assert anchor in [re.sub(r"[^\w -]", "", t.lower()).replace(" ", "-") for t in titles], (doc, link)
        links += 1
print("Local links checked", links)
