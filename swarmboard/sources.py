"""로컬에서 '세션 스웜이 일하는 모습'을 읽어온다 — 전부 디스크에서, 네트워크 0.

데이터 출처(실측):
- 세션 상태 : ~/.claude/sessions/<pid>.json (name·status·cwd·sessionId·updatedAt)
- 커밋      : /Users/an/work 아래 git 레포들의 `git log` (제목의 TKT-NN, 트레일러 Claude-Session)
- 핸드오프  : ~/.claude/projects/<slug>/<sessionId>.jsonl 꼬리에서 SendMessage tool_use
- 티켓 진행 : 커밋을 TKT 별로 묶음

jsonl 은 수백 MB 라 통째로 안 읽고 꼬리(tail_bytes)만 본다.
"""
from __future__ import annotations

import glob
import json
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOME = Path.home()
SESSIONS_DIR = HOME / ".claude" / "sessions"
PROJECTS_DIR = HOME / ".claude" / "projects" / "-Users-an-work"
WORK = Path("/Users/an/work")
TICKET_RE = re.compile(r"TKT-\d+")
SESSION_TRAILER_RE = re.compile(r"Claude-Session:\s*(\S+)")
FS = "\x1f"   # 필드 구분자
RS = "\x1e"   # 레코드(커밋) 구분자


# ── 세션 ────────────────────────────────────────────────────────────
@dataclass
class Session:
    pid: int
    name: str
    status: str          # busy | idle | ...
    cwd: str
    session_id: str
    updated_at: int      # epoch ms
    status_since: int     # epoch ms
    kind: str

    @property
    def lane(self) -> str:
        return Path(self.cwd).name or self.cwd


def read_sessions(dirpath: Path = SESSIONS_DIR) -> list[Session]:
    out: list[Session] = []
    for f in glob.glob(str(Path(dirpath) / "*.json")):
        try:
            d = json.loads(Path(f).read_text())
        except Exception:
            continue
        if "sessionId" not in d:
            continue
        out.append(Session(
            pid=int(d.get("pid", 0)), name=str(d.get("name", "?")), status=str(d.get("status", "?")),
            cwd=str(d.get("cwd", "")), session_id=str(d.get("sessionId", "")),
            updated_at=int(d.get("updatedAt", 0)), status_since=int(d.get("statusUpdatedAt", 0)),
            kind=str(d.get("kind", ""))))
    # busy 먼저, 그다음 최근 활동 순
    out.sort(key=lambda s: (s.status != "busy", -s.updated_at))
    return out


def session_name_map(sessions: list[Session]) -> dict[str, str]:
    return {s.session_id: s.name for s in sessions if s.session_id}


def _fmt_tool(name: str, inp: dict) -> str:
    if name == "Bash":
        cmd = str(inp.get("command", "")).strip().splitlines()
        return "$ " + (cmd[0][:52] if cmd else "")
    if name in ("Edit", "Write", "Read", "NotebookEdit"):
        fp = inp.get("file_path") or inp.get("notebook_path") or ""
        return f"{name} {Path(str(fp)).name}"
    if name in ("Grep", "Glob"):
        return f"{name} {inp.get('pattern') or inp.get('query') or ''}"[:52]
    if name == "SendMessage":
        return f"→{inp.get('to', '?')}: {str(inp.get('summary', ''))[:28]}"
    if name in ("Task", "Agent"):
        return f"Agent {str(inp.get('description', ''))[:40]}"
    return name


def _activity_of_block(content) -> str | None:
    if not isinstance(content, list):
        return None
    for b in content:                       # 한 메시지 안에선 첫 tool_use/text 가 대표
        if not isinstance(b, dict):
            continue
        if b.get("type") == "tool_use":
            return _fmt_tool(str(b.get("name")), b.get("input") or {})
        if b.get("type") == "text" and str(b.get("text", "")).strip():
            return "· " + str(b["text"]).strip().splitlines()[0][:52]
    return None


@dataclass
class Rules:
    mode: str              # normal | plan | ...
    permission: str        # auto | default | acceptEdits | ...
    rulesets: list[str]    # CAVEMAN · PONYTAIL 등


RULESET_MARKS = {"CAVEMAN MODE ACTIVE": "CAVEMAN", "PONYTAIL MODE ACTIVE": "PONYTAIL"}


def session_rules(session_id: str, projects_dir: Path = PROJECTS_DIR, tail_bytes: int = 300_000) -> Rules:
    """전사 꼬리에서 세션의 현재 모드·권한모드·활성 룰셋(CAVEMAN/PONYTAIL)."""
    f = Path(projects_dir) / f"{session_id}.jsonl"
    try:
        with open(f, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - tail_bytes))
            text = fh.read().decode("utf-8", "ignore")
    except Exception:
        return Rules("-", "-", [])
    if size > tail_bytes and "\n" in text:
        text = text.split("\n", 1)[1]
    mode = perm = "-"
    rulesets = [name for mark, name in RULESET_MARKS.items() if mark in text]
    for ln in text.splitlines():
        if '"mode"' not in ln and '"permission-mode"' not in ln:
            continue
        try:
            d = json.loads(ln)
        except Exception:
            continue
        if d.get("type") == "mode" and d.get("mode"):
            mode = str(d["mode"])
        elif d.get("type") == "permission-mode" and d.get("permissionMode"):
            perm = str(d["permissionMode"])
    return Rules(mode=mode, permission=perm, rulesets=rulesets)


def session_activity(session_id: str, projects_dir: Path = PROJECTS_DIR, tail_bytes: int = 120_000) -> str:
    """세션 전사 꼬리에서 '지금 뭐 하는지' 한 줄 — 마지막 assistant tool_use(또는 text)."""
    f = Path(projects_dir) / f"{session_id}.jsonl"
    try:
        with open(f, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - tail_bytes))
            text = fh.read().decode("utf-8", "ignore")
    except Exception:
        return ""
    if size > tail_bytes and "\n" in text:
        text = text.split("\n", 1)[1]
    last = ""
    for ln in text.splitlines():
        if '"assistant"' not in ln:
            continue
        try:
            d = json.loads(ln)
        except Exception:
            continue
        if d.get("type") != "assistant":
            continue
        a = _activity_of_block((d.get("message") or {}).get("content"))
        if a:
            last = a
    return last


# ── 커밋 ────────────────────────────────────────────────────────────
@dataclass
class Commit:
    ts: int              # epoch sec
    repo: str
    sha: str
    ticket: str | None
    subject: str
    session_id: str | None


def find_repos(root: Path = WORK, depth: int = 2) -> list[Path]:
    """root 바로 아래와 그 한 단계 아래(예: crm/crm-api)에서 .git 를 가진 디렉터리."""
    repos: list[Path] = []
    root = Path(root)
    if not root.exists():
        return repos
    for p in sorted(root.iterdir()):
        if not p.is_dir() or p.name.startswith(".wt-"):   # 워크트리는 본 레포가 --all 로 이미 본다
            continue
        if (p / ".git").exists():
            repos.append(p)
        elif depth > 1:
            for q in sorted(p.iterdir()):
                if q.is_dir() and not q.name.startswith(".wt-") and (q / ".git").exists():
                    repos.append(q)
    return repos


def parse_commit_record(rec: str, repo: str) -> Commit | None:
    rec = rec.strip("\n")
    if not rec:
        return None
    parts = rec.split(FS)
    if len(parts) < 3:
        return None
    ts, sha, subject = parts[0], parts[1], parts[2]
    body = parts[3] if len(parts) > 3 else ""
    if not ts.isdigit():
        return None
    m = TICKET_RE.search(subject)
    sm = SESSION_TRAILER_RE.search(body)
    return Commit(ts=int(ts), repo=repo, sha=sha[:7], ticket=m.group(0) if m else None,
                  subject=subject, session_id=sm.group(1) if sm else None)


def recent_commits(repos: list[Path] | None = None, since: str = "3 days ago", per: int = 50) -> list[Commit]:
    repos = repos if repos is not None else find_repos()
    fmt = f"%ct{FS}%H{FS}%s{FS}%b{RS}"
    out: list[Commit] = []
    for r in repos:
        try:
            res = subprocess.run(["git", "-C", str(r), "log", "--all", "--since", since, "-n", str(per),
                                  f"--format={fmt}"], capture_output=True, text=True, timeout=6)
        except Exception:
            continue
        for rec in res.stdout.split(RS):
            c = parse_commit_record(rec, r.name)
            if c:
                out.append(c)
    # 같은 SHA 가 여러 레포/워크트리에서 보이면 한 번만(공유 object store).
    seen: set[str] = set()
    uniq = [c for c in out if not (c.sha in seen or seen.add(c.sha))]
    uniq.sort(key=lambda c: c.ts, reverse=True)
    return uniq


# ── 핸드오프(세션 간 메시지) ────────────────────────────────────────
@dataclass
class Handoff:
    ts: str              # ISO
    frm: str
    to: str
    summary: str


def extract_handoffs(text: str, from_name: str) -> list[Handoff]:
    out: list[Handoff] = []
    for ln in text.splitlines():
        if '"SendMessage"' not in ln:
            continue
        try:
            d = json.loads(ln)
        except Exception:
            continue
        content = (d.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for b in content:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "SendMessage":
                inp = b.get("input") or {}
                summ = inp.get("summary") or (str(inp.get("message", ""))[:60])
                out.append(Handoff(ts=str(d.get("timestamp", "")), frm=from_name,
                                   to=str(inp.get("to", "?")), summary=str(summ)))
    return out


def recent_handoffs(projects_dir: Path = PROJECTS_DIR, tail_bytes: int = 400_000,
                    limit: int = 50, names: dict[str, str] | None = None,
                    max_age_days: float = 3.0) -> list[Handoff]:
    names = names if names is not None else session_name_map(read_sessions())
    cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).isoformat()
    out: list[Handoff] = []
    for f in glob.glob(str(Path(projects_dir) / "*.jsonl")):
        sid = Path(f).stem
        try:
            with open(f, "rb") as fh:
                fh.seek(0, 2)
                size = fh.tell()
                fh.seek(max(0, size - tail_bytes))
                raw = fh.read()
        except Exception:
            continue
        text = raw.decode("utf-8", "ignore")
        if size > tail_bytes and "\n" in text:
            text = text.split("\n", 1)[1]   # 잘린 첫 줄 버림
        out += extract_handoffs(text, names.get(sid, sid[:8]))
    out = [h for h in out if h.ts >= cutoff]   # 오래된 핸드오프는 버린다(꼬리에 옛 메시지가 섞인다)
    out.sort(key=lambda h: h.ts, reverse=True)
    return out[:limit]


# ── 티켓 진행 ───────────────────────────────────────────────────────
@dataclass
class Ticket:
    ticket: str
    commits: int
    last_ts: int
    last_repo: str


def ticket_progress(commits: list[Commit]) -> list[Ticket]:
    agg: dict[str, Ticket] = {}
    for c in commits:
        if not c.ticket:
            continue
        t = agg.get(c.ticket)
        if t is None:
            agg[c.ticket] = Ticket(c.ticket, 1, c.ts, c.repo)
        else:
            t.commits += 1
            if c.ts > t.last_ts:
                t.last_ts, t.last_repo = c.ts, c.repo
    return sorted(agg.values(), key=lambda t: t.last_ts, reverse=True)
