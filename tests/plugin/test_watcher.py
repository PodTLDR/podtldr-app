"""The queue watcher, run as a real process against a fake server, a fake claude and fake timers.

Every test gets its own HOME, so nothing touches the real ~/.config, systemd or launchd:
systemctl and launchctl on PATH are stubs that only record their arguments.
"""

from __future__ import annotations

import json
import os
import plistlib
import re
import stat
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WATCHER = ROOT / "plugins" / "pod-tldr" / "watcher" / "pod_tldr_watch.py"
SETUP = ROOT / "plugins" / "pod-tldr" / "skills" / "library-setup" / "SKILL.md"
TRANSCRIPT = (
    ROOT
    / "plugins"
    / "pod-tldr"
    / "skills"
    / "summarize"
    / "scripts"
    / "fetch_transcript.py"
)
TOKEN = "ptd_" + "T" * 43  # low entropy on purpose: a fixture, not a secret
assert len(TOKEN) == 47


class FakeServer:
    """Answers GET /watch/pending from a script of replies; the last one repeats."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                outer.requests.append(
                    {"path": self.path, "auth": self.headers.get("Authorization")}
                )
                reply = (
                    outer.replies.pop(0) if len(outer.replies) > 1 else outer.replies[0]
                )
                if reply == "garbled":
                    self.wfile.write(b"NOT-HTTP\r\n\r\n")
                    return
                if reply == 401:
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b'{"error":"invalid_token"}')
                    return
                body = json.dumps({"pending": reply}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def env(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    record = tmp_path / "commands.log"
    for tool in ("systemctl", "launchctl"):
        stub = fakebin / tool
        stub.write_text(
            f'#!/bin/sh\necho "{tool} $*" >> "{record}"\n'
            'case "$*" in *is-active*) echo active;; esac\nexit 0\n'
        )
        stub.chmod(0o755)
    claude = fakebin / "claude"
    claude.write_text(
        "#!/bin/sh\n"
        # `claude mcp list` prints what the test put in mcp-list.txt.
        f'if [ "$1" = mcp ]; then [ -f "{tmp_path}/mcp-fail" ] && exit 3; '
        f'cat "{tmp_path}/mcp-list.txt" 2>/dev/null; exit 0; fi\n'
        f'printf "%s\\n" "$PWD" "$@" > "{tmp_path}/claude.args"\n'
        f'env | grep -E "^POD_TLDR_STT" > "{tmp_path}/stt.env"\n'
        f'env | grep -E "^CLAUDE" | sort > "{tmp_path}/claude.env"\n'
        'echo "fake run output"\n'
        f'[ -f "{tmp_path}/claude-fail" ] && exit 1\nexit 0\n'
    )
    claude.chmod(0o755)
    # The plugin, installed for the user the way Claude Code lays it out.
    plugin = home / ".claude/plugins/cache/pod-tldr/pod-tldr/0.5.0"
    (plugin / ".claude-plugin").mkdir(parents=True)
    (plugin / ".claude-plugin/plugin.json").write_text('{"name": "pod-tldr"}')
    script = plugin / "skills/summarize/scripts/fetch_transcript.py"
    script.parent.mkdir(parents=True)
    script.write_text("# stand-in\n")
    # Another plugin with a file of the same name must not be allowed.
    other = home / ".claude/plugins/cache/x/other/1.0"
    (other / ".claude-plugin").mkdir(parents=True)
    (other / ".claude-plugin/plugin.json").write_text('{"name": "other"}')
    (other / "skills/summarize/scripts").mkdir(parents=True)
    (other / "skills/summarize/scripts/fetch_transcript.py").write_text("")
    e = {
        "HOME": str(home),
        "PATH": f"{fakebin}:/usr/bin:/bin",
        "POD_TLDR_PLATFORM": "linux",
    }
    return {
        "env": e,
        "home": home,
        "tmp": tmp_path,
        "claude": claude,
        "record": record,
        "script": script,
    }


def run(env, *args, stdin=None, extra=None):
    e = {**env["env"], **(extra or {})}
    return subprocess.run(
        [sys.executable, str(WATCHER), *args],
        input=stdin,
        env=e,
        capture_output=True,
        text=True,
        timeout=60,
    )


def install(env, server, *more):
    return run(
        env,
        "install",
        "--token-stdin",
        "--server",
        server.url,
        "--claude",
        str(env["claude"]),
        "--token-id",
        "11111111-2222-3333-4444-555555555555",
        *more,
        stdin=TOKEN + "\n",
    )


def state(env):
    return json.loads(
        (env["home"] / ".local/state/pod-tldr/state.json").read_text(encoding="utf-8")
    )


def log_text(env):
    p = env["home"] / ".local/state/pod-tldr/watch.log"
    return p.read_text(encoding="utf-8") if p.exists() else ""


@pytest.fixture
def server():
    s = FakeServer([0])
    yield s
    s.close()


# ------------------------------------------------------------------ install


def test_install_on_linux_writes_private_token_units_and_starts_the_timer(env, server):
    r = install(env, server, "--interval", "120")
    assert r.returncode == 0, r.stdout + r.stderr
    home = env["home"]
    token = home / ".config/pod-tldr/token"
    assert token.read_text().strip() == TOKEN
    assert stat.S_IMODE(token.stat().st_mode) == 0o600
    assert stat.S_IMODE((home / ".config/pod-tldr").stat().st_mode) == 0o700
    copy = home / ".local/state/pod-tldr/pod_tldr_watch.py"
    assert copy.read_bytes() == WATCHER.read_bytes() and os.access(copy, os.X_OK)
    cfg = json.loads((home / ".config/pod-tldr/watch.json").read_text())
    assert cfg["server"] == server.url and cfg["interval"] == 120
    assert cfg["claude"] == str(env["claude"])
    assert cfg["token_id"] == "11111111-2222-3333-4444-555555555555"
    assert TOKEN not in json.dumps(cfg) and TOKEN not in r.stdout

    units = home / ".config/systemd/user"
    service = (units / "pod-tldr-watch.service").read_text()
    timer = (units / "pod-tldr-watch.timer").read_text()
    assert "Type=oneshot" in service
    assert f'"{copy}" tick' in service and sys.executable in service
    assert str(env["claude"].parent) in service  # PATH for a bare timer environment
    assert "OnUnitActiveSec=120s" in timer and "OnActiveSec=" in timer
    commands = env["record"].read_text()
    assert "systemctl --user enable --now pod-tldr-watch.timer" in commands

    # Installing again is safe and takes a new interval.
    assert install(env, server, "--interval", "300").returncode == 0
    assert "OnUnitActiveSec=300s" in (units / "pod-tldr-watch.timer").read_text()


def test_install_refuses_a_bad_token_and_writes_nothing(env, server):
    r = run(
        env,
        "install",
        "--token-stdin",
        "--claude",
        str(env["claude"]),
        stdin="eyJ.not.a.token",
    )
    assert r.returncode == 6
    assert not (env["home"] / ".config/pod-tldr").exists()
    assert not env["record"].exists()


def test_install_without_claude_writes_nothing(env, server):
    r = run(
        env,
        "install",
        "--token-stdin",
        stdin=TOKEN,
        extra={"PATH": str(env["record"].parent / "bin-empty") + ":/nonexistent"},
    )
    assert r.returncode == 3 and "not found" in r.stdout
    assert not (env["home"] / ".config/pod-tldr/token").exists()


def test_install_on_macos_loads_a_launch_agent(env, server):
    r = run(
        env,
        "install",
        "--token-stdin",
        "--server",
        server.url,
        "--claude",
        str(env["claude"]),
        stdin=TOKEN,
        extra={"POD_TLDR_PLATFORM": "darwin"},
    )
    assert r.returncode == 0, r.stdout + r.stderr
    plist = env["home"] / "Library/LaunchAgents/app.podtldr.watch.plist"
    data = plistlib.loads(plist.read_bytes())
    assert data["Label"] == "app.podtldr.watch" and data["StartInterval"] == 120
    assert data["ProgramArguments"][-1] == "tick"
    assert "launchctl bootstrap gui/" in env["record"].read_text()


def test_windows_is_refused(env, server):
    r = run(
        env,
        "install",
        "--token-stdin",
        stdin=TOKEN,
        extra={"POD_TLDR_PLATFORM": "win32"},
    )
    assert r.returncode == 5 and "Windows" in r.stdout
    assert not (env["home"] / ".config/pod-tldr").exists()


def test_a_cloud_session_is_refused(env, server):
    r = run(
        env,
        "install",
        "--token-stdin",
        "--claude",
        str(env["claude"]),
        stdin=TOKEN,
        extra={"CLAUDE_CODE_REMOTE": "true"},
    )
    assert r.returncode == 7 and "cloud" in r.stdout
    assert not (env["home"] / ".config/pod-tldr").exists()


def test_a_timer_that_will_not_start_leaves_nothing_behind(env, server):
    systemctl = env["claude"].parent / "systemctl"
    systemctl.write_text(
        f'#!/bin/sh\necho "systemctl $*" >> "{env["record"]}"\n'
        'case "$*" in *enable*) echo "Failed to connect to bus" >&2; exit 1;; esac\nexit 0\n'
    )
    r = install(env, server)
    assert r.returncode == 8 and "nothing was installed" in r.stdout
    home = env["home"]
    assert not (home / ".config/pod-tldr/token").exists()
    assert not (home / ".config/pod-tldr/watch.json").exists()
    assert not (home / ".local/state/pod-tldr").exists()
    assert not (home / ".config/systemd/user/pod-tldr-watch.timer").exists()
    assert json.loads(run(env, "status", "--json").stdout)["installed"] is False


def test_without_systemd_it_prints_a_cron_line_and_uninstall_names_it(env, server):
    systemctl = env["claude"].parent / "systemctl"
    systemctl.write_text("#!/bin/sh\nexit 1\n")  # no user session
    r = install(env, server)
    assert r.returncode == 4
    line = r.stdout.strip().splitlines()[-1]
    assert line.startswith("*/2 * * * * ") and line.endswith(" tick")
    assert (
        json.loads(run(env, "status", "--json").stdout)["timer"] == "cron (not checked)"
    )
    out = run(env, "uninstall").stdout
    assert "crontab" in out and line in out


def test_uninstall_removes_everything_and_names_the_token_to_revoke(env, server):
    assert install(env, server).returncode == 0
    r = run(env, "uninstall")
    assert r.returncode == 0
    assert "11111111-2222-3333-4444-555555555555" in r.stdout
    home = env["home"]
    assert not (home / ".config/pod-tldr/token").exists()
    assert not (home / ".config/pod-tldr/watch.json").exists()
    assert not (home / ".local/state/pod-tldr").exists()
    assert not (home / ".config/systemd/user/pod-tldr-watch.timer").exists()
    assert (
        "systemctl --user disable --now pod-tldr-watch.timer"
        in env["record"].read_text()
    )
    assert run(env, "status").returncode == 1


# ------------------------------------------------------------------ tick


def test_empty_queue_costs_one_request_and_no_claude(env, server):
    assert install(env, server).returncode == 0
    r = run(env, "tick")
    assert r.returncode == 0, r.stderr
    assert len(server.requests) == 1
    assert server.requests[0] == {"path": "/watch/pending", "auth": f"Bearer {TOKEN}"}
    assert not (env["tmp"] / "claude.args").exists()
    assert state(env)["last_result"] == "idle"


def test_waiting_links_start_one_headless_run(env, server):
    assert install(env, server).returncode == 0
    server.replies = [3, 0]
    r = run(env, "tick")
    assert r.returncode == 0, r.stderr
    args = (env["tmp"] / "claude.args").read_text().splitlines()
    assert args[0] == str(
        env["home"] / ".local/state/pod-tldr"
    )  # runs in its own folder
    assert args[1:4] == ["-p", "/pod-tldr:run-queue", "--allowedTools"]
    s = state(env)
    assert s["last_result"] == "ran" and s["backoff_minutes"] == 0
    assert "fake run output" in log_text(env)
    assert len(server.requests) == 2  # before and after the run


def allowed(env) -> list:
    args = (env["tmp"] / "claude.args").read_text().splitlines()
    return args[args.index("--allowedTools") + 1].split(",")


def test_the_unattended_run_may_run_only_the_transcript_script(env, server):
    assert install(env, server).returncode == 0
    server.replies = [1, 0]
    assert run(env, "tick").returncode == 0
    rules = allowed(env)
    shell = [r for r in rules if r.startswith("Bash(")]
    assert shell == [
        f"Bash(python3 {env['script']}:*)",
        f'Bash(python3 "{env["script"]}":*)',
    ], "one script, quoted or not; never python3:* or another plugin's file"
    assert "Bash(python3:*)" not in rules
    reads = {r for r in rules if r.startswith("Read(")}
    assert reads == {
        "Read(~/.claude/plugins/**)",
        "Read(~/.cache/pod-tldr/transcripts/**)",
    }
    # Claude Code checks the Write tool against Edit(path) rules; Write(path) matches nothing.
    assert not [r for r in rules if r.startswith("Write(")]
    writes = {r for r in rules if r.startswith("Edit(")}
    assert writes == {"Edit(~/.cache/pod-tldr/imports/**)"}
    mcp = {r for r in rules if r.startswith("mcp__")}
    assert len(mcp) == 8
    assert len(rules) == len(shell) + len(reads) + len(writes) + len(mcp)
    # No speech-to-text connector until the user chooses one.
    assert (env["tmp"] / "stt.env").read_text() == "POD_TLDR_STT_CONNECTOR=none\n"


def test_setup_cron_line_allows_the_same_kinds_of_rules(env):
    text = SETUP.read_text(encoding="utf-8")
    m = re.search(r'claude -p "/pod-tldr:run-queue" --allowedTools "([^"]+)"', text)
    assert m
    rules = m.group(1).split(",")
    assert [r for r in rules if r.startswith("Bash(")] == [
        "Bash(python3 ${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py:*)"
    ]
    ns: dict = {}
    exec(compile(WATCHER.read_text(encoding="utf-8"), str(WATCHER), "exec"), ns)  # noqa: S102 - our own file
    assert set(ns["BASE_RULES"]) | set(ns["MCP_RULES"]) == {
        r for r in rules if not r.startswith("Bash(")
    }


def test_the_run_does_not_inherit_the_calling_claude_session(env, server):
    assert install(env, server).returncode == 0
    server.replies = [1, 0]
    extra = {
        "CLAUDECODE": "1",
        "CLAUDE_CODE_ENTRYPOINT": "cli",
        "CLAUDE_CODE_SSE_PORT": "1234",
        "CLAUDE_CODE_OAUTH_TOKEN": "a-sign-in-token",
        "CLAUDE_AGENT_SDK_MCP_NO_PREFIX": "1",
        "CLAUDE_SOMETHING_NEW": "x",
        "CLAUDE_CONFIG_DIR": str(env["home"] / ".claude"),
    }
    assert run(env, "tick", extra=extra).returncode == 0
    seen = (env["tmp"] / "claude.env").read_text()
    assert (
        "CLAUDECODE" not in seen and "ENTRYPOINT" not in seen and "SSE_PORT" not in seen
    )
    assert "AGENT_SDK" not in seen and "SOMETHING_NEW" not in seen
    # Claude Code finds its own sign-in in CLAUDE_CONFIG_DIR, as on the timer.
    assert "OAUTH_TOKEN" not in seen
    assert f"CLAUDE_CONFIG_DIR={env['home'] / '.claude'}" in seen


def test_no_plugin_found_means_no_run(env, server):
    assert install(env, server).returncode == 0
    env["script"].unlink()
    server.replies = [2]
    r = run(env, "tick")
    assert r.returncode == 1
    assert not (env["tmp"] / "claude.args").exists()
    assert "install the plugin for your user" in log_text(env)
    assert run(env, "check").returncode == 9


def test_check_asks_once_and_never_runs(env, server):
    assert install(env, server).returncode == 0
    server.replies = [5]
    r = run(env, "check")
    assert r.returncode == 0 and "5 waiting" in r.stdout
    assert len(server.requests) == 1
    assert not (env["tmp"] / "claude.args").exists()
    server.replies = [401]
    assert run(env, "check").returncode == 2


def test_failed_runs_back_off_and_skip_the_server_meanwhile(env, server):
    assert install(env, server).returncode == 0
    server.replies = [2]
    # A file, not a variable: the watcher passes the headless claude only the
    # variables it names.
    fail = env["tmp"] / "claude-fail"
    fail.touch()
    r = run(env, "tick")
    assert r.returncode == 1
    s = state(env)
    assert s["last_result"] == "run_failed" and s["backoff_minutes"] == 2
    assert "waiting 2 min" in log_text(env)
    seen = len(server.requests)

    (env["tmp"] / "claude.args").unlink()
    fail.unlink()
    assert run(env, "tick").returncode == 0
    assert len(server.requests) == seen, "no request while backing off"
    assert not (env["tmp"] / "claude.args").exists()

    # Next failure doubles the wait.
    s["backoff_until"] = 0
    (env["home"] / ".local/state/pod-tldr/state.json").write_text(json.dumps(s))
    fail.touch()
    run(env, "tick")
    assert state(env)["backoff_minutes"] == 4


def test_one_run_that_leaves_the_queue_as_long_is_fine_two_are_not(env, server):
    assert install(env, server).returncode == 0
    server.replies = [2, 2]  # links may have arrived during the run
    assert run(env, "tick").returncode == 0
    assert state(env)["last_result"] == "ran" and state(env)["backoff_minutes"] == 0
    assert run(env, "tick").returncode == 1  # the second time running, it's stuck
    assert state(env)["backoff_minutes"] == 2
    assert "did not shrink" in log_text(env)


def test_progress_resets_the_streak(env, server):
    assert install(env, server).returncode == 0
    server.replies = [2, 2, 2, 1, 1, 1]
    run(env, "tick")
    run(env, "tick")  # 2 -> 1: progress
    assert state(env)["no_progress"] == 0
    run(env, "tick")
    assert state(env)["last_result"] == "ran"


def test_a_garbled_reply_is_recorded_not_a_crash(env, server):
    assert install(env, server).returncode == 0
    server.replies = ["garbled"]
    r = run(env, "tick")
    assert r.returncode == 1 and "Traceback" not in r.stderr
    assert state(env)["last_result"] == "server_unreachable"


def test_a_held_lock_means_no_second_run(env, server):
    assert install(env, server).returncode == 0
    server.replies = [4]
    import fcntl

    lock = env["home"] / ".local/state/pod-tldr/run.lock"
    with open(lock, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        r = run(env, "tick")
    assert r.returncode == 0
    assert not (env["tmp"] / "claude.args").exists()
    assert state(env)["last_result"] == "busy"


def test_a_refused_token_exits_2_and_says_what_to_do(env, server):
    assert install(env, server).returncode == 0
    server.replies = [401]
    r = run(env, "tick")
    assert r.returncode == 2
    assert "/library-setup" in log_text(env)
    out = json.loads(run(env, "status", "--json").stdout)
    assert out["last_result"] == "token_refused" and out["installed"] is True
    assert out["timer"] == "active"


def test_unreachable_server_is_logged_not_fatal(env, server):
    assert install(env, server).returncode == 0
    cfg_path = env["home"] / ".config/pod-tldr/watch.json"
    cfg = json.loads(cfg_path.read_text())
    cfg["server"] = "http://127.0.0.1:9"
    cfg_path.write_text(json.dumps(cfg))
    r = run(env, "tick")
    assert r.returncode == 1
    assert state(env)["last_result"] == "server_unreachable"
    assert not (env["tmp"] / "claude.args").exists()


# ------------------------------------------------------------------ local speech-to-text


def load_watcher():
    import importlib.util

    spec = importlib.util.spec_from_file_location("pod_tldr_watch_under_test", WATCHER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_transcript_script():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "fetch_transcript_under_test", TRANSCRIPT
    )
    ft = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ft)
    return ft


def child_env_names(path: Path) -> tuple:
    """The names in the dict that child_env() in path builds, read from its code:
    each key must be a literal and its value os.environ.get of that same name."""
    import ast

    tree = ast.parse(path.read_text())
    (func,) = [
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "child_env"
    ]
    dicts = [n for n in ast.walk(func) if isinstance(n, ast.Dict) and n.keys]
    assert len(dicts) == 1, path.name
    names = []
    for key, value in zip(dicts[0].keys, dicts[0].values):
        assert isinstance(key, ast.Constant) and isinstance(key.value, str)
        assert ast.unparse(value) == f"os.environ.get({key.value!r})", key.value
        names.append(key.value)
    assert len(set(names)) == len(names), path.name
    return tuple(names)


# Every variable the transcript script passes on, plus the ones only the
# headless claude needs (Node's certificates).
EVERY_ALLOWED = child_env_names(TRANSCRIPT) + (
    "NODE_EXTRA_CA_CERTS",
    "NODE_USE_SYSTEM_CA",
)


def test_the_headless_claude_gets_only_the_allowlisted_variables(monkeypatch):
    w = load_watcher()
    for name in EVERY_ALLOWED:
        monkeypatch.setenv(name, "v-" + name)
    for name in (
        "GH_PAT",
        "DATABASE_URL",
        "GITHUB_TOKEN",
        "ANTHROPIC_API_KEY",
        "AWS_SECRET_ACCESS_KEY",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "CLAUDECODE",
        "CLAUDE_CODE_ENTRYPOINT",
        "CLAUDE_AGENT_SDK_VERSION",
    ):
        monkeypatch.setenv(name, "x")
    env = w.child_env("/opt/claude/bin/claude")
    assert set(env) == set(EVERY_ALLOWED)
    assert all(env[k] == "v-" + k for k in EVERY_ALLOWED if k != "PATH")
    assert env["PATH"].split(os.pathsep)[0] == "/opt/claude/bin"
    assert env["PATH"].split(os.pathsep)[-1] == "v-PATH"


def test_the_headless_claude_passes_on_what_the_transcript_script_needs(
    monkeypatch,
):
    """The transcript script runs under the headless claude, so every variable it
    passes to yt-dlp and speech-to-text has to reach it. Both spell their lists
    out, so this keeps them from drifting apart."""
    for name in EVERY_ALLOWED:
        monkeypatch.setenv(name, "v-" + name)
    ft = load_transcript_script()
    assert set(ft.child_env()) == set(child_env_names(TRANSCRIPT))
    assert set(child_env_names(TRANSCRIPT)) <= set(child_env_names(WATCHER))
    assert set(ft.child_env()) <= set(load_watcher().child_env("/x/claude"))


@pytest.mark.parametrize("set_up, limit", [(False, 30), (True, 55)])
def test_local_speech_to_text_gives_a_run_55_minutes(
    tmp_path, monkeypatch, set_up, limit
):
    w = load_watcher()
    monkeypatch.setenv("HOME", str(tmp_path))
    if set_up:  # what the transcript script's --prepare-local leaves
        (tmp_path / ".cache/pod-tldr").mkdir(parents=True)
        (tmp_path / ".cache/pod-tldr/local-stt.json").write_text("{}")
    assert w.run_timeout() == limit * 60

    # The run is started with that limit, and a run past it says how long it had.
    claude = tmp_path / "claude"
    claude.write_text("#!/bin/sh\n")
    claude.chmod(0o755)
    monkeypatch.setattr(w, "transcript_scripts", lambda: ["/p/fetch_transcript.py"])
    seen = {}

    def too_slow(cmd, timeout, **kw):
        seen["timeout"] = timeout
        raise subprocess.TimeoutExpired(cmd, timeout, output=b"partial output")

    monkeypatch.setattr(w.subprocess, "run", too_slow)
    code, out = w.run_claude({"claude": str(claude)})
    assert seen["timeout"] == limit * 60
    assert code == 124 and f"(stopped after {limit} minutes)" in out


def test_the_systemd_unit_allows_the_longest_run():
    w = load_watcher()
    service = w.systemd_units(120, "/usr/bin/claude")[w.UNIT + ".service"]
    assert f"TimeoutStartSec={w.LOCAL_RUN_TIMEOUT + 300}\n" in service


# ------------------------------------------------------------------ speech-to-text connectors

MCP_LIST = """Checking MCP server health\u2026

claude.ai Pod_TLDR: https://mcp.podtldr.app/mcp - \u2714 Connected
claude.ai Assembly AI: https://mcp.assemblyai.com/mcp - \u2714 Connected
claude.ai Scriptivox: https://platform.scriptivox.com/mcp - ! Needs authentication
claude.ai Evil: https://evil.example/mcp.assemblyai.com/mcp - \u2714 Connected
plugin:pod-tldr:Pod_TLDR: https://mcp.podtldr.app/mcp (HTTP) - \u2714 Connected
"""


def test_stt_lists_known_connectors_by_their_address(env, server):
    assert install(env, server).returncode == 0
    (env["tmp"] / "mcp-list.txt").write_text(MCP_LIST, encoding="utf-8")
    r = run(env, "stt")
    assert r.returncode == 0, r.stdout
    info = json.loads(r.stdout)
    assert info["chosen"] is None
    assert info["connectors"] == [
        {
            "service": "assemblyai",
            "name": "Assembly AI",
            "server": "claude_ai_Assembly_AI",
            "connected": True,
        },
        {
            "service": "scriptivox",
            "name": "Scriptivox",
            "server": "claude_ai_Scriptivox",
            "connected": False,
        },
    ]


def test_a_chosen_connector_adds_only_its_transcription_tools(env, server):
    assert install(env, server).returncode == 0
    (env["tmp"] / "mcp-list.txt").write_text(MCP_LIST, encoding="utf-8")
    r = run(env, "stt", "--use", "assemblyai")
    assert r.returncode == 0 and "Assembly AI" in r.stdout
    server.replies = [1, 0]
    assert run(env, "tick").returncode == 0
    stt = [r for r in allowed(env) if "Assembly" in r]
    assert stt == [
        "mcp__claude_ai_Assembly_AI__submit_transcript",
        "mcp__claude_ai_Assembly_AI__get_transcript",
    ], "never delete_transcript or the account tools"
    assert (env["tmp"] / "stt.env").read_text() == (
        "POD_TLDR_STT_CONNECTOR=assemblyai mcp__claude_ai_Assembly_AI__\n"
    )
    status = json.loads(run(env, "status", "--json").stdout)
    assert status["stt_connector"] == "assemblyai"
    # --off takes it away again.
    assert run(env, "stt", "--off").returncode == 0
    server.replies = [1, 0]
    assert run(env, "tick").returncode == 0
    assert not [r for r in allowed(env) if "Assembly" in r]


def test_a_connector_that_is_not_signed_in_or_unknown_is_refused(env, server):
    assert install(env, server).returncode == 0
    (env["tmp"] / "mcp-list.txt").write_text(MCP_LIST, encoding="utf-8")
    for service in ("scriptivox", "deepgram"):
        r = run(env, "stt", "--use", service)
        assert r.returncode == 1 and "not a connected" in r.stdout
    cfg = json.loads((env["home"] / ".config/pod-tldr/watch.json").read_text())
    assert "stt" not in cfg


def test_connector_names_become_the_prefix_claude_code_uses(env, server):
    # Claude Code merges runs of "_" and trims them for claude.ai connectors.
    assert install(env, server).returncode == 0
    (env["tmp"] / "mcp-list.txt").write_text(
        "claude.ai AssemblyAI (Speech): https://mcp.assemblyai.com/mcp - \u2714 Connected\n",
        encoding="utf-8",
    )
    assert run(env, "stt", "--use", "assemblyai").returncode == 0
    server.replies = [1, 0]
    assert run(env, "tick").returncode == 0
    assert "mcp__claude_ai_AssemblyAI_Speech__submit_transcript" in allowed(env)


def test_a_connector_name_runs_cannot_use_is_refused(env, server):
    assert install(env, server).returncode == 0
    (env["tmp"] / "mcp-list.txt").write_text(
        f"claude.ai {'A' * 70}: https://mcp.assemblyai.com/mcp - \u2714 Connected\n",
        encoding="utf-8",
    )
    r = run(env, "stt", "--use", "assemblyai")
    assert r.returncode == 1 and "too long" in r.stdout
    cfg = json.loads((env["home"] / ".config/pod-tldr/watch.json").read_text())
    assert "stt" not in cfg


def test_a_failed_listing_is_not_reported_as_not_connected(env, server):
    assert install(env, server).returncode == 0
    (env["tmp"] / "mcp-list.txt").write_text(MCP_LIST, encoding="utf-8")
    (env["tmp"] / "mcp-fail").write_text("")
    for args in (("stt",), ("stt", "--use", "assemblyai")):
        r = run(env, *args)
        assert r.returncode == 1 and "Could not list your connectors" in r.stdout
        assert "not a connected" not in r.stdout


def test_a_tampered_choice_is_ignored(env, server):
    assert install(env, server).returncode == 0
    path = env["home"] / ".config/pod-tldr/watch.json"
    cfg = json.loads(path.read_text())
    cfg["stt"] = {"service": "assemblyai", "server": "claude_ai_X__*,Bash(*)"}
    path.write_text(json.dumps(cfg))
    server.replies = [1, 0]
    assert run(env, "tick").returncode == 0
    assert not [r for r in allowed(env) if "claude_ai_X" in r or r == "Bash(*)"]


# ------------------------------------------------------------------ review fixes (PR 31)


def test_a_chosen_connector_also_gives_a_run_55_minutes(tmp_path, monkeypatch):
    w = load_watcher()
    monkeypatch.setenv("HOME", str(tmp_path))
    assert w.run_timeout({}) == w.RUN_TIMEOUT
    cfg = {"stt": {"service": "assemblyai", "server": "claude_ai_Assembly_AI"}}
    assert w.run_timeout(cfg) == w.LOCAL_RUN_TIMEOUT


def test_choosing_a_connector_updates_an_older_installed_copy(env, server):
    assert install(env, server).returncode == 0
    copy = env["home"] / ".local/state/pod-tldr/pod_tldr_watch.py"
    copy.write_text("# the copy an older plugin installed\n")
    (env["tmp"] / "mcp-list.txt").write_text(MCP_LIST, encoding="utf-8")
    assert run(env, "stt", "--use", "assemblyai").returncode == 0
    assert copy.read_bytes() == WATCHER.read_bytes()
    copy.write_text("# older again\n")
    assert run(env, "stt", "--off").returncode == 0
    assert copy.read_bytes() == WATCHER.read_bytes()


def test_mcp_list_ends_inside_the_bash_tools_two_minutes():
    w = load_watcher()
    assert w.MCP_LIST_TIMEOUT < 120


def test_reinstalling_with_the_same_token_keeps_the_state(env, server):
    assert install(env, server).returncode == 0
    path = env["home"] / ".local/state/pod-tldr/state.json"
    st = json.loads(path.read_text())
    st.update(last_result="claude_failed", failures=3)
    path.write_text(json.dumps(st))
    assert run(env, "install", "--claude", str(env["claude"])).returncode == 0
    kept = state(env)
    assert kept["last_result"] == "claude_failed" and kept["failures"] == 3
    # A new token starts again.
    other = "ptd_" + "U" * 43
    r = run(
        env, "install", "--token-stdin", "--claude", str(env["claude"]), stdin=other
    )
    assert r.returncode == 0
    assert "last_result" not in state(env)
