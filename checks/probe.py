"""Offline Codex CLI 0.179.0 probe. Pass the native executable, not a shell wrapper."""

import json
import os
from pathlib import Path
import subprocess
import sys

home = Path(__file__).resolve().parent
exe = Path(sys.argv[1]).resolve(strict=True)
if (home / "config.toml").exists() or (home / "auth.json").exists():
    raise SystemExit("Use the dedicated fixture directory only")

# Only this process tree sees the fixture. Never inherit account or provider settings.
env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "PATH") if k in os.environ}
env.update(dict.fromkeys(("CODEX_HOME", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP"), str(home)))


def codex(*args):
    return subprocess.run([exe, *args], cwd=home, env=env, capture_output=True,
                          encoding="utf8", check=True, timeout=15).stdout


if codex("--version").strip() != "codex-cli 0.179.0":
    raise SystemExit("Recheck CLI flags and fixture isolation for this version first")

tools = ("--disable", "apps", "--disable", "plugins", "--disable", "multi_agent")
for flags in [(), (*tools, "--enable", "memories", "--enable", "tool_search")]:
    rows = codex(*flags, "features", "list").splitlines()
    for row in rows:
        if row.split()[0] in {"memories", "apps", "plugins", "multi_agent", "tool_search",
                              "incremental_tools", "mcp_lazy_stdio_startup"}:
            print(" ".join(row.split()))

for label, flags in [
    ("control", ()),
    ("profile", ("--profile", "worker")),
    ("memory-on", ("--enable", "memories", "-c", "memories.use_memories=true", "-c", "memories.generate_memories=false")),
    ("memory-off", ("--disable", "memories", "-c", "memories.use_memories=false", "-c", "memories.generate_memories=false")),
    ("tools", tools),
]:
    data = json.loads(codex(*flags, "debug", "prompt-input", "AI_TEAM_INPUT_MARKER"))
    content = [item.get("text", "") for msg in data for item in msg.get("content", [])]
    joined = "".join(content)
    assert joined.count("AI_TEAM_INPUT_MARKER") == 1
    assert joined.count("AI_TEAM_SYNTHETIC_PROFILE_MARKER") == (label == "profile")
    print(label, "text chars", len(joined), "memory marker", joined.count("AI_TEAM_SYNTHETIC_MEMORY_MARKER"))
