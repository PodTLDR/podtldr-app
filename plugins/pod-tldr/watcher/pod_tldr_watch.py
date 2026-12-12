#!/usr/bin/env python3
"""Pod TLDR queue watcher: run /run-queue on this computer when links are waiting.

Usage:
  pod_tldr_watch.py install --token-stdin [--token-id ID] [--interval SECONDS]
                            [--server URL] [--claude PATH]
  pod_tldr_watch.py tick
  pod_tldr_watch.py check
  pod_tldr_watch.py status [--json]
  pod_tldr_watch.py stt [--use SERVICE | --off]
  pod_tldr_watch.py uninstall

A timer runs `tick` every couple of minutes. Each tick asks the Pod TLDR server
how many of the user's links are waiting (GET /watch/pending, with a device
token that can read nothing else). Only when that number is above zero, and no
run is already going, does it start Claude Code headless:

  claude -p "/pod-tldr:run-queue" --allowedTools ...

An empty queue costs one small HTTP request and no Claude usage. A run that
fails, or two runs in a row that leave the queue no shorter, make the next ones
wait 2, 4, 8 ... up to 60 minutes, so a lapsed sign-in cannot start Claude
every two minutes. `check` asks the server once and starts nothing.

The headless run reads transcripts, which are untrusted text, with nobody
watching. So it may run exactly one command, the plugin's own transcript
script, and read only the plugin's files and the folder that script writes
long transcripts to; it never gets a general shell.

`stt` lists the speech-to-text connectors the user has added in claude.ai
that this watcher knows (from `claude mcp list`), and `stt --use <service>`
lets queue runs use one for podcast episodes with no transcript in their feed.
Runs may then call only that connector's transcription tools (never its
delete or account tools), and spend the user's credit with that service.
`stt --off` stops that.

Files (XDG_CONFIG_HOME and XDG_STATE_HOME are respected):
  ~/.config/pod-tldr/token          the device token, mode 0600
  ~/.config/pod-tldr/watch.json     server, interval, claude path, token id
  ~/.local/state/pod-tldr/          this script's installed copy, state.json,
                                    watch.log, run.lock; Claude runs here
Timer: systemd user units pod-tldr-watch.{service,timer} on Linux, a
LaunchAgent (app.podtldr.watch) on macOS. Windows is not supported yet.

Standard library only; Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_SERVER = "https://mcp.podtldr.app"
DEFAULT_INTERVAL = 120
RUN_TIMEOUT = 30 * 60
# With local speech-to-text set up, a run may need 5 rounds of 8
# minutes and a summary; this lets it end with save_summary or fail_job inside
# the 1-hour claim instead of being stopped half way.
LOCAL_RUN_TIMEOUT = 55 * 60
MAX_BACKOFF_MINUTES = 60
MCP_LIST_TIMEOUT = 90
LOG_LIMIT = 256 * 1024
TOKEN_RE = re.compile(r"^ptd_[A-Za-z0-9_-]{43}$")
UNIT = "pod-tldr-watch"
LABEL = "app.podtldr.watch"
SCRIPT_NAME = "pod_tldr_watch.py"

# What the headless run may use without asking: the plugin's own files, the
# folder fetch_transcript.py writes long transcripts to, the folder a short
# connector result is saved to, that one script (and nothing else through the
# shell), and the four queue tools under both names a
# headless run can see them by (the claude.ai connector's, and the plugin's own).
QUEUE_TOOLS = ("get_settings", "claim_next", "save_summary", "fail_job")
BASE_RULES = (
    "Read(~/.claude/plugins/**)",
    "Read(~/.cache/pod-tldr/transcripts/**)",
    # A short connector result comes back inline; the run saves it here for --import.
    # Edit(...) rules govern the Write tool too; a Write(path) rule matches nothing.
    "Edit(~/.cache/pod-tldr/imports/**)",
)
MCP_RULES = tuple(
    ["mcp__claude_ai_Pod_TLDR__" + t for t in QUEUE_TOOLS]
    + ["mcp__plugin_pod-tldr_Pod_TLDR__" + t for t in QUEUE_TOOLS]
)
TRANSCRIPT_SCRIPT = Path("skills", "summarize", "scripts", "fetch_transcript.py")
# Speech-to-text connectors a queue run may use, by their MCP address's host, with
# the tools it needs: start a job, wait for it, read the result. Nothing else.
STT_CONNECTORS = {
    "assemblyai": ("mcp.assemblyai.com", ("submit_transcript", "get_transcript")),
    "scriptivox": (
        "platform.scriptivox.com",
        ("transcribe_url", "transcribe_status", "get_transcript", "export_transcript"),
    ),
    "transcribe.so": (
        "transcribe.so",
        (
            "transcribe",
            "waitForTranscription",
            "getTranscriptionResult",
            "getTranscript",
            "getSubtitles",
        ),
    ),
}
SERVER_RE = re.compile(r"^claude_ai_[A-Za-z0-9_-]{1,64}$")
RUN_PROMPT = "/pod-tldr:run-queue"

# Exit codes the setup skill reads.
OK, FAILED, TOKEN_REFUSED, NO_CLAUDE, NO_TIMER, UNSUPPORTED, BAD_TOKEN = (
    0,
    1,
    2,
    3,
    4,
    5,
    6,
)
REMOTE, TIMER_FAILED, NO_PLUGIN = 7, 8, 9


class TokenRefused(Exception):
    pass


# ------------------------------------------------------------------ paths


def _home() -> Path:
    return Path(os.environ.get("HOME") or Path.home())


def _config_home() -> Path:
    v = os.environ.get("XDG_CONFIG_HOME")
    return Path(v) if v and os.path.isabs(v) else _home() / ".config"


def config_dir() -> Path:
    return _config_home() / "pod-tldr"


def state_dir() -> Path:
    v = os.environ.get("XDG_STATE_HOME")
    base = Path(v) if v and os.path.isabs(v) else _home() / ".local/state"
    return base / "pod-tldr"


def token_path() -> Path:
    return config_dir() / "token"


def config_path() -> Path:
    return config_dir() / "watch.json"


def state_path() -> Path:
    return state_dir() / "state.json"


def log_path() -> Path:
    return state_dir() / "watch.log"


def installed_script() -> Path:
    return state_dir() / SCRIPT_NAME


def systemd_dir() -> Path:
    return _config_home() / "systemd" / "user"


def launch_agent() -> Path:
    return _home() / "Library" / "LaunchAgents" / (LABEL + ".plist")


def platform_name() -> str:
    # POD_TLDR_PLATFORM lets the tests render another system's files.
    p = os.environ.get("POD_TLDR_PLATFORM") or sys.platform
    if p.startswith("linux"):
        return "linux"
    if p == "darwin":
        return "darwin"
    if p.startswith(("win", "cygwin", "msys")):
        return "windows"
    return p


# ------------------------------------------------------------------ small helpers


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _write_json(path: Path, data: dict) -> None:
    _write_private(path, json.dumps(data, indent=2, sort_keys=True) + "\n")


def _now_iso(t: float | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t))


def log(message: str) -> None:
    path = log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > LOG_LIMIT:
            os.replace(path, path.with_name(path.name + ".1"))
        with path.open("a", encoding="utf-8") as f:
            for line in message.rstrip().splitlines() or [""]:
                f.write(f"{_now_iso()} {line}\n")
    except OSError:
        pass


def load_config() -> dict:
    cfg = _read_json(config_path())
    cfg.setdefault("server", DEFAULT_SERVER)
    cfg.setdefault("interval", DEFAULT_INTERVAL)
    return cfg


def read_token() -> str | None:
    try:
        token = token_path().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return token if TOKEN_RE.match(token) else None


# ------------------------------------------------------------------ the server


def fetch_pending(server: str, token: str, timeout: float = 20) -> int:
    req = urllib.request.Request(
        server.rstrip("/") + "/watch/pending",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "User-Agent": "pod-tldr-watch",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.loads(r.read(4096).decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise TokenRefused() from e
        raise
    except http.client.HTTPException as e:  # a cut-off or garbled reply
        raise OSError(f"bad reply: {type(e).__name__}") from e
    n = body.get("pending") if isinstance(body, dict) else None
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise ValueError("unexpected answer from the server")
    return n


# ------------------------------------------------------------------ tick


class Lock:
    """An exclusive, non-blocking lock that the OS releases if this process dies."""

    def __init__(self, path: Path):
        self.path, self.fd = path, None  # type: Path, Optional[int]

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:  # no flock (Windows): the file's existence is the lock
            os.close(fd)
            try:
                fd = os.open(str(self.path) + ".x", os.O_CREAT | os.O_EXCL)
            except FileExistsError:
                return False
        except OSError:
            os.close(fd)
            return False
        self.fd = fd
        return True

    def release(self) -> None:
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
            try:
                os.unlink(str(self.path) + ".x")
            except OSError:
                pass


def claude_dir() -> Path:
    v = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(v) if v and os.path.isabs(v) else _home() / ".claude"


def transcript_scripts() -> list:
    """The pod-tldr plugin's transcript script in every installed copy of the plugin.

    Found again on every run, so a plugin update that moves the files is picked up.
    """
    found = []
    for script in sorted(
        (claude_dir() / "plugins").glob("**/" + str(TRANSCRIPT_SCRIPT))
    ):
        root = script.parents[3]
        manifest = _read_json(root / ".claude-plugin" / "plugin.json")
        if manifest.get("name") == "pod-tldr" and " " not in str(script):
            found.append(str(script))
    return found


def stt_choice(cfg: dict) -> tuple | None:
    """(service, server) the user chose with `stt --use`, if it is still a known one."""
    c = cfg.get("stt") if isinstance(cfg.get("stt"), dict) else {}
    service, server = c.get("service"), c.get("server")
    if (
        service in STT_CONNECTORS
        and isinstance(server, str)
        and SERVER_RE.match(server)
    ):
        return service, server
    return None


def allowed_tools(scripts: list, stt: tuple | None = None) -> str:
    rules = list(BASE_RULES)
    for s in scripts:
        # Claude may quote the path or not; both forms run only this script.
        rules += [f"Bash(python3 {s}:*)", f'Bash(python3 "{s}":*)']
    rules += list(MCP_RULES)
    if stt:
        service, server = stt
        rules += [f"mcp__{server}__{t}" for t in STT_CONNECTORS[service][1]]
    return ",".join(rules)


def server_name(display: str) -> str:
    """How a headless run names a claude.ai connector's tools: mcp__<server>__<tool>.

    Claude Code turns the server name "claude.ai <display>" into its tool prefix by
    replacing each character outside [A-Za-z0-9_-] with "_", and, for claude.ai
    connectors, merging runs of "_" and trimming them from the ends:
    "AssemblyAI (Speech)" -> claude_ai_AssemblyAI_Speech."""
    name = re.sub(r"[^A-Za-z0-9_-]", "_", "claude.ai " + display.strip())
    return re.sub(r"_+", "_", name).strip("_")


class ListFailed(Exception):
    """`claude mcp list` could not be run or did not finish."""


def connected_stt(claude: str) -> list:
    """The known speech-to-text connectors `claude mcp list` shows as connected.

    Raises ListFailed when the listing itself fails, so that is not mistaken for
    "no connector"."""
    try:
        p = subprocess.run(
            [claude, "mcp", "list"],
            cwd=str(state_dir()) if state_dir().is_dir() else None,
            env=child_env(claude),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            # Inside the Bash tool's 2-minute limit, so `stt` always prints its answer.
            timeout=MCP_LIST_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ListFailed(str(e) or type(e).__name__) from None
    if p.returncode != 0:
        raise ListFailed(f"claude mcp list exited with {p.returncode}")
    found = []
    for line in p.stdout.decode("utf-8", "replace").splitlines():
        m = re.match(r"^claude\.ai (.+?): (https://\S+) - (.*)$", line.strip())
        if not m:
            continue
        host = (urllib.parse.urlsplit(m.group(2)).hostname or "").lower()
        for service, (h, _) in STT_CONNECTORS.items():
            if host == h:
                found.append(
                    {
                        "service": service,
                        "name": m.group(1),
                        "server": server_name(m.group(1)),
                        "connected": "Connected" in m.group(3),
                    }
                )
    return found


def child_env(claude: str) -> dict:
    # The headless `claude` gets only the variables named here: every one the
    # transcript script passes to its own programs (it runs under this `claude`;
    # a test keeps the two lists in step), plus Node's certificate settings:
    # where things are, language, proxy and certificates, the speech model cache and
    # this plugin's settings. No key and no sign-in: Claude Code finds its own in
    # CLAUDE_CONFIG_DIR (claude.ai login, settings.json `env`, apiKeyHelper) and in
    # ~/.aws or gcloud, as it does on the timer, whose unit sets only PATH. Every
    # other CLAUDE* variable is left out: ones set by a Claude session that ran
    # `tick` by hand (CLAUDECODE, CLAUDE_CODE_*, ...) can change what the child sees,
    # even rename its MCP tools so the allow rules stop matching.
    env = {
        "PATH": os.environ.get("PATH"),
        "HOME": os.environ.get("HOME"),
        "USER": os.environ.get("USER"),
        "LOGNAME": os.environ.get("LOGNAME"),
        "SHELL": os.environ.get("SHELL"),
        "TERM": os.environ.get("TERM"),
        "TMPDIR": os.environ.get("TMPDIR"),
        "TMP": os.environ.get("TMP"),
        "TEMP": os.environ.get("TEMP"),
        "LANG": os.environ.get("LANG"),
        "LANGUAGE": os.environ.get("LANGUAGE"),
        "LC_ALL": os.environ.get("LC_ALL"),
        "LC_CTYPE": os.environ.get("LC_CTYPE"),
        "LC_MESSAGES": os.environ.get("LC_MESSAGES"),
        "XDG_CONFIG_HOME": os.environ.get("XDG_CONFIG_HOME"),
        "XDG_CACHE_HOME": os.environ.get("XDG_CACHE_HOME"),
        "XDG_DATA_HOME": os.environ.get("XDG_DATA_HOME"),
        "XDG_STATE_HOME": os.environ.get("XDG_STATE_HOME"),
        "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR"),
        "DBUS_SESSION_BUS_ADDRESS": os.environ.get("DBUS_SESSION_BUS_ADDRESS"),
        "HTTP_PROXY": os.environ.get("HTTP_PROXY"),
        "HTTPS_PROXY": os.environ.get("HTTPS_PROXY"),
        "NO_PROXY": os.environ.get("NO_PROXY"),
        "ALL_PROXY": os.environ.get("ALL_PROXY"),
        "http_proxy": os.environ.get("http_proxy"),
        "https_proxy": os.environ.get("https_proxy"),
        "no_proxy": os.environ.get("no_proxy"),
        "all_proxy": os.environ.get("all_proxy"),
        "SSL_CERT_FILE": os.environ.get("SSL_CERT_FILE"),
        "SSL_CERT_DIR": os.environ.get("SSL_CERT_DIR"),
        "REQUESTS_CA_BUNDLE": os.environ.get("REQUESTS_CA_BUNDLE"),
        "CURL_CA_BUNDLE": os.environ.get("CURL_CA_BUNDLE"),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT"),
        "USERPROFILE": os.environ.get("USERPROFILE"),
        "APPDATA": os.environ.get("APPDATA"),
        "LOCALAPPDATA": os.environ.get("LOCALAPPDATA"),
        "HF_HOME": os.environ.get("HF_HOME"),
        "HF_HUB_CACHE": os.environ.get("HF_HUB_CACHE"),
        "HF_HUB_OFFLINE": os.environ.get("HF_HUB_OFFLINE"),
        "HF_ENDPOINT": os.environ.get("HF_ENDPOINT"),
        "CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH"),
        "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
        "CLAUDE_CONFIG_DIR": os.environ.get("CLAUDE_CONFIG_DIR"),
        "POD_TLDR_ALLOW_PRIVATE": os.environ.get("POD_TLDR_ALLOW_PRIVATE"),
        "POD_TLDR_MAX_AUDIO_MB": os.environ.get("POD_TLDR_MAX_AUDIO_MB"),
        "POD_TLDR_LOCAL_STT_TIMEOUT": os.environ.get("POD_TLDR_LOCAL_STT_TIMEOUT"),
        "POD_TLDR_LOCAL_MODEL": os.environ.get("POD_TLDR_LOCAL_MODEL"),
        "POD_TLDR_LOCAL_DEVICE": os.environ.get("POD_TLDR_LOCAL_DEVICE"),
        "NODE_EXTRA_CA_CERTS": os.environ.get("NODE_EXTRA_CA_CERTS"),
        "NODE_USE_SYSTEM_CA": os.environ.get("NODE_USE_SYSTEM_CA"),
    }
    env = {k: v for k, v in env.items() if v is not None}
    extra = [os.path.dirname(claude), os.path.dirname(sys.executable)]
    env["PATH"] = os.pathsep.join(
        extra + [os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin"]
    )
    return env


def local_stt() -> bool:
    """True once local speech-to-text is set up: --prepare-local leaves this file
    once faster-whisper is installed."""
    return (_home() / ".cache" / "pod-tldr" / "local-stt.json").is_file()


def run_timeout(cfg: dict | None = None) -> int:
    """Long enough for podcast speech-to-text, local or through a connector."""
    slow = local_stt() or bool(stt_choice(cfg or {}))
    return LOCAL_RUN_TIMEOUT if slow else RUN_TIMEOUT


def run_claude(cfg: dict) -> tuple:
    """Start the headless queue run. Returns (exit code, last lines of its output)."""
    claude = cfg.get("claude") or shutil.which("claude")
    if not claude or not os.path.exists(claude):
        return NO_CLAUDE, "claude was not found; run /library-setup again"
    scripts = transcript_scripts()
    if not scripts:
        return NO_PLUGIN, (
            f"The pod-tldr plugin's {TRANSCRIPT_SCRIPT} was not found under "
            f"{claude_dir() / 'plugins'}; install the plugin for your user."
        )
    env = child_env(claude)
    stt = stt_choice(cfg)
    # fetch_transcript.py --check reports this, so the run knows which connector it may use.
    env["POD_TLDR_STT_CONNECTOR"] = f"{stt[0]} mcp__{stt[1]}__" if stt else "none"
    limit = run_timeout(cfg)
    cwd = state_dir()
    cwd.mkdir(parents=True, exist_ok=True)
    try:
        p = subprocess.run(
            [claude, "-p", RUN_PROMPT, "--allowedTools", allowed_tools(scripts, stt)],
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=limit,
        )
    except subprocess.TimeoutExpired as e:
        out = e.output.decode("utf-8", "replace") if e.output else ""
        return 124, out[-2000:] + f"\n(stopped after {limit // 60} minutes)"
    except OSError as e:
        return NO_CLAUDE, f"could not start claude: {e}"
    return p.returncode, p.stdout.decode("utf-8", "replace")[-2000:]


def tick() -> int:
    cfg, state = load_config(), _read_json(state_path())
    now = time.time()
    if float(state.get("backoff_until") or 0) > now:
        return OK  # waiting after a failed run; no request, no log line
    token = read_token()
    if not token:
        log("No device token. Run /library-setup again to set up the watcher.")
        state.update(last_tick=_now_iso(now), last_result="no_token")
        _write_json(state_path(), state)
        return TOKEN_REFUSED

    state["last_tick"] = _now_iso(now)
    try:
        before = fetch_pending(cfg["server"], token)
    except TokenRefused:
        log(
            "The server refused the device token (revoked or unknown). "
            "Run /library-setup again to set up the watcher."
        )
        state["last_result"] = "token_refused"
        _write_json(state_path(), state)
        return TOKEN_REFUSED
    except (OSError, ValueError) as e:  # URLError and timeouts are OSErrors
        log(f"Could not reach {cfg['server']}: {e}")
        state["last_result"] = "server_unreachable"
        _write_json(state_path(), state)
        return FAILED

    state["last_pending"] = before
    if before == 0:
        state["last_result"] = "idle"
        _write_json(state_path(), state)
        return OK

    lock = Lock(state_dir() / "run.lock")
    if not lock.acquire():
        state["last_result"] = "busy"
        _write_json(state_path(), state)
        return OK
    try:
        log(f"{before} waiting: starting {RUN_PROMPT}")
        state.update(last_run=_now_iso(), last_result="running")
        _write_json(state_path(), state)
        code, output = run_claude(cfg)
        if output.strip():
            log(output)
        try:
            after: int | None = fetch_pending(cfg["server"], token)
        except (TokenRefused, OSError, ValueError):
            after = None
    finally:
        lock.release()

    state = _read_json(state_path())
    state["last_run_exit"] = code
    # One run that leaves the queue as long is not proof of trouble: links may have
    # arrived during it. Two in a row are (a lapsed sign-in looks exactly like this).
    stuck = code == 0 and after is not None and after >= before
    streak = int(state.get("no_progress") or 0) + 1 if stuck else 0
    state["no_progress"] = streak
    if code == 0 and streak < 2:
        state.update(last_result="ran", backoff_minutes=0, backoff_until=0)
        log(f"Run finished; {after if after is not None else '?'} still waiting.")
    else:
        minutes = min(
            max(2, int(state.get("backoff_minutes") or 0) * 2), MAX_BACKOFF_MINUTES
        )
        why = (
            f"exit code {code}"
            if code
            else f"queue did not shrink ({before} -> {after})"
        )
        state.update(
            last_result="run_failed",
            backoff_minutes=minutes,
            backoff_until=time.time() + minutes * 60,
        )
        log(f"Run did not help ({why}); waiting {minutes} min before the next try.")
    _write_json(state_path(), state)
    return OK if state["last_result"] == "ran" else FAILED


# ------------------------------------------------------------------ install


def check() -> int:
    """Ask the server once and report; never starts a run. For setup to verify an install."""
    cfg, token = load_config(), read_token()
    if not token:
        print("No device token installed.")
        return TOKEN_REFUSED
    try:
        n = fetch_pending(cfg["server"], token)
    except TokenRefused:
        print("The server refused the device token (revoked or unknown).")
        return TOKEN_REFUSED
    except (OSError, ValueError) as e:
        print(f"Could not reach {cfg['server']}: {e}")
        return FAILED
    print(f"Reached {cfg['server']}: {n} waiting.")
    scripts = transcript_scripts()
    if not scripts:
        print(
            f"But the pod-tldr plugin's {TRANSCRIPT_SCRIPT} was not found under {claude_dir() / 'plugins'}."
        )
        return NO_PLUGIN
    return OK


def in_cloud_session() -> bool:
    return os.environ.get("CLAUDE_CODE_REMOTE", "").lower() not in ("", "0", "false")


def _remove_install_files() -> None:
    for p in (token_path(), config_path()):
        if p.exists():
            p.unlink()
    if state_dir().exists():
        shutil.rmtree(str(state_dir()), ignore_errors=True)


def find_claude(given: str | None) -> str | None:
    candidates = [given] if given else []
    found = shutil.which("claude")
    if found:
        candidates.append(found)
    home = _home()
    candidates += [
        str(home / ".local/bin/claude"),
        str(home / ".claude/local/claude"),
        "/usr/local/bin/claude",
        "/opt/homebrew/bin/claude",
    ]
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return os.path.abspath(c)
    return None


def _path_for(claude: str) -> str:
    dirs = [os.path.dirname(claude), os.path.dirname(sys.executable)]
    dirs += ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"]
    seen: list = []
    for d in dirs:
        if d and d not in seen:
            seen.append(d)
    return ":".join(seen)


def systemd_units(interval: int, claude: str) -> dict:
    exe, script = sys.executable, installed_script()
    service = (
        "[Unit]\n"
        "Description=Pod TLDR queue watcher (runs /run-queue when links are waiting)\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        f'ExecStart="{exe}" "{script}" tick\n'
        f'Environment="PATH={_path_for(claude)}"\n'
        f"TimeoutStartSec={LOCAL_RUN_TIMEOUT + 300}\n"
        "SuccessExitStatus=1 2 3\n"
    )
    timer = (
        "[Unit]\n"
        "Description=Check the Pod TLDR queue every few minutes\n\n"
        "[Timer]\n"
        "OnActiveSec=30s\n"
        "OnBootSec=2min\n"
        f"OnUnitActiveSec={interval}s\n"
        "AccuracySec=15s\n\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )
    return {UNIT + ".service": service, UNIT + ".timer": timer}


def launch_agent_plist(interval: int, claude: str) -> bytes:
    return plistlib.dumps(
        {
            "Label": LABEL,
            "ProgramArguments": [sys.executable, str(installed_script()), "tick"],
            "StartInterval": interval,
            "RunAtLoad": True,
            "ProcessType": "Background",
            "EnvironmentVariables": {"PATH": _path_for(claude)},
            "StandardOutPath": str(state_dir() / "launchd.log"),
            "StandardErrorPath": str(state_dir() / "launchd.log"),
        }
    )


def _cmd(args: list) -> tuple:
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as e:
        return 127, str(e)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip()


def _has_systemd_user() -> bool:
    if not shutil.which("systemctl"):
        return False
    code, _ = _cmd(["systemctl", "--user", "show-environment"])
    return code == 0


def cron_line() -> str:
    return f'*/2 * * * * "{sys.executable}" "{installed_script()}" tick'


def install(args: argparse.Namespace) -> int:
    plat = platform_name()
    if in_cloud_session():
        print(
            "This is a Claude Code cloud session: YouTube blocks transcript fetches "
            "here. Install the watcher from Claude Code on your own computer."
        )
        return REMOTE
    if plat == "windows":
        print(
            "The watcher does not support Windows yet. Use a scheduled /run-queue "
            "instead (see /library-setup)."
        )
        return UNSUPPORTED
    if args.token_stdin:
        token = sys.stdin.read().strip()
        if not TOKEN_RE.match(token):
            print(
                "That is not a Pod TLDR device token (ptd_...). Nothing was installed."
            )
            return BAD_TOKEN
    else:
        token = read_token() or ""
        if not token:
            print("No device token: pass one with --token-stdin.")
            return BAD_TOKEN
    interval = max(60, min(int(args.interval), 3600))
    claude = find_claude(args.claude)
    if not claude:
        print(
            "Claude Code (claude) was not found on this computer. Install it, or "
            "pass its path with --claude. Nothing was installed."
        )
        return NO_CLAUDE

    same_token = token == read_token()
    _write_private(token_path(), token + "\n")
    cfg = load_config() if config_path().exists() else {}
    cfg.update(
        server=(args.server or cfg.get("server") or DEFAULT_SERVER).rstrip("/"),
        interval=interval,
        claude=claude,
        installed_at=_now_iso(),
        timer="cron",
    )
    if args.token_id:
        cfg["token_id"] = args.token_id
    if plat == "linux" and _has_systemd_user():
        cfg["timer"] = "systemd"
    elif plat == "darwin":
        cfg["timer"] = "launchd"
    _write_json(config_path(), cfg)
    state_dir().mkdir(parents=True, exist_ok=True)
    os.chmod(state_dir(), 0o700)
    here = Path(__file__).resolve()
    if here != installed_script().resolve():
        shutil.copyfile(str(here), str(installed_script()))
    os.chmod(installed_script(), 0o755)
    # A new token starts with a clean slate; the same one (an update) keeps its state.
    state = _read_json(state_path()) if same_token else {}
    _write_json(state_path(), dict(state, installed_at=cfg["installed_at"]))

    if plat == "linux" and _has_systemd_user():
        d = systemd_dir()
        d.mkdir(parents=True, exist_ok=True)
        for name, text in systemd_units(interval, claude).items():
            (d / name).write_text(text, encoding="utf-8")
        _cmd(["systemctl", "--user", "daemon-reload"])
        code, out = _cmd(["systemctl", "--user", "enable", "--now", UNIT + ".timer"])
        if code != 0:
            for name in (UNIT + ".service", UNIT + ".timer"):
                (d / name).unlink()
            _cmd(["systemctl", "--user", "daemon-reload"])
            _remove_install_files()
            print(f"Could not start the systemd timer, so nothing was installed: {out}")
            return TIMER_FAILED
        # Restart so a changed interval takes effect now.
        _cmd(["systemctl", "--user", "restart", UNIT + ".timer"])
        print(f"Installed: systemd user timer {UNIT}.timer, every {interval} s.")
    elif plat == "darwin":
        plist = launch_agent()
        plist.parent.mkdir(parents=True, exist_ok=True)
        plist.write_bytes(launch_agent_plist(interval, claude))
        domain = f"gui/{os.getuid()}"
        _cmd(["launchctl", "bootout", f"{domain}/{LABEL}"])
        code, out = _cmd(["launchctl", "bootstrap", domain, str(plist)])
        if code != 0:
            plist.unlink()
            _remove_install_files()
            print(f"Could not load the LaunchAgent, so nothing was installed: {out}")
            return TIMER_FAILED
        print(f"Installed: LaunchAgent {LABEL}, every {interval} s.")
    else:
        print(
            "No supported timer here (systemd user session or macOS launchd). "
            "Add this line to your crontab (crontab -e) to check every 2 minutes:"
        )
        print(cron_line())
        return NO_TIMER
    print(f"Log: {log_path()}")
    return OK


def uninstall(_: argparse.Namespace) -> int:
    cfg = load_config()
    plat = platform_name()
    if plat == "linux" and shutil.which("systemctl"):
        _cmd(["systemctl", "--user", "disable", "--now", UNIT + ".timer"])
        _cmd(["systemctl", "--user", "stop", UNIT + ".service"])
        removed = False
        for name in (UNIT + ".service", UNIT + ".timer"):
            p = systemd_dir() / name
            if p.exists():
                p.unlink()
                removed = True
        if removed:
            _cmd(["systemctl", "--user", "daemon-reload"])
    elif plat == "darwin":
        _cmd(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"])
        if launch_agent().exists():
            launch_agent().unlink()
    _remove_install_files()
    print("Removed the watcher, its timer and its token file from this computer.")
    if cfg.get("timer") == "cron":
        print("Also remove this line from your crontab (crontab -e):")
        print(cron_line())
    if cfg.get("token_id"):
        print(f"Revoke its token on the server too: token_id {cfg['token_id']}")
    return OK


# ------------------------------------------------------------------ status


def timer_state() -> str:
    plat = platform_name()
    if load_config().get("timer") == "cron":
        return "cron (not checked)"
    if plat == "linux":
        if not (systemd_dir() / (UNIT + ".timer")).exists():
            return "not installed"
        code, out = _cmd(["systemctl", "--user", "is-active", UNIT + ".timer"])
        return out or ("active" if code == 0 else "unknown")
    if plat == "darwin":
        if not launch_agent().exists():
            return "not installed"
        code, _ = _cmd(["launchctl", "print", f"gui/{os.getuid()}/{LABEL}"])
        return "loaded" if code == 0 else "not loaded"
    return "not supported"


def status(args: argparse.Namespace) -> int:
    cfg, state = load_config(), _read_json(state_path())
    installed = config_path().exists() and read_token() is not None
    backoff_until = float(state.get("backoff_until") or 0)
    info: dict[str, Any] = {
        "installed": installed,
        "timer": timer_state(),
        "server": cfg.get("server"),
        "interval_seconds": cfg.get("interval"),
        "claude": cfg.get("claude"),
        "token_id": cfg.get("token_id"),
        "stt_connector": (stt_choice(cfg) or (None,))[0],
        "last_tick": state.get("last_tick"),
        "last_result": state.get("last_result"),
        "last_pending": state.get("last_pending"),
        "last_run": state.get("last_run"),
        "last_run_exit": state.get("last_run_exit"),
        "waiting_until": _now_iso(backoff_until)
        if backoff_until > time.time()
        else None,
        "log": str(log_path()),
    }
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        for k, v in info.items():
            print(f"{k}: {'-' if v is None else v}")
    return OK if installed else FAILED


# ------------------------------------------------------------------ stt


def refresh_installed_copy() -> None:
    """Put this copy where the timer runs it, so a choice made here takes effect.

    A watcher installed by an older plugin keeps running its own copy, which
    knows nothing of what this one writes to config.json."""
    here = Path(__file__).resolve()
    target = installed_script()
    if not target.parent.is_dir() or here == target.resolve():
        return
    try:
        if target.exists() and target.read_bytes() == here.read_bytes():
            return
        shutil.copyfile(str(here), str(target))
        os.chmod(target, 0o755)
    except OSError as e:
        print(f"note: could not update {target}: {e}", file=sys.stderr)


def stt(args: argparse.Namespace) -> int:
    """List the known speech-to-text connectors; --use one for queue runs, or --off."""
    if not config_path().exists():
        print("The watcher is not installed. Run /library-setup first.")
        return FAILED
    cfg = load_config()
    if args.off:
        cfg.pop("stt", None)
        _write_json(config_path(), cfg)
        refresh_installed_copy()
        print("Queue runs will not use a speech-to-text connector.")
        return OK
    claude = cfg.get("claude") or shutil.which("claude")
    if not claude or not os.path.exists(claude):
        print("claude was not found; run /library-setup again.")
        return NO_CLAUDE
    try:
        found = connected_stt(claude)
    except ListFailed as e:
        print(f"Could not list your connectors ({e}). Try again in a minute.")
        return FAILED
    if not args.use:
        chosen = stt_choice(cfg)
        print(
            json.dumps(
                {"chosen": chosen[0] if chosen else None, "connectors": found},
                indent=2,
            )
        )
        return OK
    want = args.use.strip().lower()
    match = next((c for c in found if c["service"] == want and c["connected"]), None)
    if not match:
        names = ", ".join(sorted(STT_CONNECTORS))
        print(
            f"{args.use!r} is not a connected speech-to-text connector here "
            f"(known: {names}). Add it in claude.ai under Settings > Connectors, "
            "sign in, then try again."
        )
        return FAILED
    new = dict(cfg, stt={"service": match["service"], "server": match["server"]})
    if not stt_choice(new):
        print(
            f"The connector name {match['name']!r} is too long or unusual for queue "
            "runs to use. Rename it in claude.ai under Settings > Connectors "
            "(up to 64 letters, digits, spaces, - or _), then try again."
        )
        return FAILED
    _write_json(config_path(), new)
    refresh_installed_copy()
    print(
        f"Queue runs will use {match['name']} for podcast episodes with no "
        "transcript in their feed."
    )
    return OK


# ------------------------------------------------------------------ main


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(prog=SCRIPT_NAME, description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install", help="install or update the watcher and its timer")
    i.add_argument(
        "--token-stdin", action="store_true", help="read the device token from stdin"
    )
    i.add_argument("--token-id", help="the token's id, kept so uninstall can name it")
    i.add_argument(
        "--interval",
        type=int,
        default=DEFAULT_INTERVAL,
        help="seconds between checks (60-3600)",
    )
    i.add_argument("--server", help=f"server address (default {DEFAULT_SERVER})")
    i.add_argument("--claude", help="path to the claude executable")
    sub.add_parser("tick", help="check once; run the queue if anything is waiting")
    sub.add_parser("check", help="ask the server once; never starts a run")
    s = sub.add_parser("status", help="show what is installed and the last check")
    s.add_argument("--json", action="store_true")
    t = sub.add_parser(
        "stt", help="list speech-to-text connectors; choose one for queue runs"
    )
    g = t.add_mutually_exclusive_group()
    g.add_argument("--use", metavar="SERVICE", help=", ".join(sorted(STT_CONNECTORS)))
    g.add_argument("--off", action="store_true")
    sub.add_parser("uninstall", help="remove the timer, the token file and the state")
    args = ap.parse_args(argv)
    return {
        "install": install,
        "tick": lambda _: tick(),
        "check": lambda _: check(),
        "status": status,
        "stt": stt,
        "uninstall": uninstall,
    }[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
