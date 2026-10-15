"""하네스 쪽 로컬 상태 — 세션 잡 상태·설정·에이전트 타입. 전부 ~/.claude 에서 읽는다.

- 잡 상태 : ~/.claude/jobs/<sessionId 앞 8자>/state.json (state·tokens·inFlight·blocked 사유)
- 설정    : ~/.claude/settings.json (model·autoMode·권한모드·테마·플러그인·hooks)
- 에이전트: ~/.claude/agents/*.md (Agent 도구로 쓸 수 있는 하위에이전트 타입)
"""
from __future__ import annotations

import glob
import json
from dataclasses import dataclass, field
from pathlib import Path

CLAUDE = Path.home() / ".claude"
JOBS_DIR = CLAUDE / "jobs"
AGENTS_DIR = CLAUDE / "agents"
SETTINGS = CLAUDE / "settings.json"


@dataclass
class Job:
    session_id: str
    name: str
    state: str           # running | blocked | idle | failed | ...
    tokens: int
    inflight: int
    queued: int
    detail: str


def read_jobs(names: dict[str, str]) -> list[Job]:
    """jobs/<prefix>/state.json. 디렉터리명은 sessionId 앞부분이라 prefix 로 세션 이름 매칭."""
    out: list[Job] = []
    for d in glob.glob(str(JOBS_DIR / "*")):
        p = Path(d) / "state.json"
        if not p.exists():
            continue
        try:
            s = json.loads(p.read_text())
        except Exception:
            continue
        prefix = Path(d).name
        sid = next((k for k in names if k.startswith(prefix)), prefix)
        inf = s.get("inFlight") or {}
        out.append(Job(
            session_id=sid, name=names.get(sid, prefix),
            state=str(s.get("state", "?")), tokens=int(s.get("tokens", 0) or 0),
            inflight=int(inf.get("tasks", 0) or 0), queued=int(inf.get("queued", 0) or 0),
            detail=str(s.get("detail") or s.get("needs") or "")))
    out.sort(key=lambda j: j.tokens, reverse=True)
    return out


@dataclass
class Harness:
    model: str
    auto_mode: str
    perm_mode: str
    theme: str
    switch_models: bool
    plugins: list[str] = field(default_factory=list)
    hooks: list[str] = field(default_factory=list)


def read_harness(path: Path = SETTINGS) -> Harness:
    try:
        d = json.loads(Path(path).read_text())
    except Exception:
        d = {}
    perms = d.get("permissions") or {}
    am = d.get("autoMode")
    return Harness(
        model=str(d.get("model", "-")),
        auto_mode="구성됨" if isinstance(am, dict) else str(am if am is not None else "-"),
        perm_mode=str(perms.get("defaultMode", "-")),
        theme=str(d.get("theme", "-")),
        switch_models=bool(d.get("switchModelsOnFlag", False)),
        plugins=list((d.get("enabledPlugins") or {}).keys()) if isinstance(d.get("enabledPlugins"), dict)
        else list(d.get("enabledPlugins") or []),
        hooks=sorted((d.get("hooks") or {}).keys()) if isinstance(d.get("hooks"), dict) else [])


def available_agents(dirpath: Path = AGENTS_DIR) -> list[str]:
    return sorted(Path(p).stem for p in glob.glob(str(Path(dirpath) / "*.md")))
