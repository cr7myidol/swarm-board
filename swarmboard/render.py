"""Rich 패널 렌더 — 데이터(dataclass)를 받아 Panel 로. 로직 없음, 그리기만.

세션마다 색 고정(이름 해시) — 점·커밋·핸드오프가 같은 색이라 눈이 '누구'를 색으로 좇는다.
빈 값은 어디서든 「-」(없음과 못 불러옴을 구분).
"""
from __future__ import annotations

import time
from datetime import datetime

from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from . import harness, sources, system

JOB_STATE_STYLE = {"running": "green", "active": "green", "blocked": "yellow",
                   "waiting": "yellow", "idle": "grey58", "failed": "red", "error": "red"}

PALETTE = ["cyan", "green", "magenta", "yellow", "blue", "bright_cyan",
           "bright_green", "bright_magenta", "bright_blue", "orange1", "spring_green2", "deep_pink2"]


def color_for(name: str) -> str:
    return PALETTE[sum(map(ord, name)) % len(PALETTE)]


def ago(epoch_sec: float) -> str:
    d = max(0, int(time.time() - epoch_sec))
    if d < 60:
        return f"{d}s"
    if d < 3600:
        return f"{d // 60}m"
    if d < 86400:
        return f"{d // 3600}h"
    return f"{d // 86400}d"


def iso_ago(iso: str) -> str:
    try:
        return ago(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())
    except Exception:
        return "?"


def hhmm(epoch_sec: float) -> str:
    return datetime.fromtimestamp(epoch_sec).strftime("%H:%M")


def gauge(pct: float, width: int = 16) -> Text:
    pct = max(0.0, min(100.0, pct))
    fill = round(pct / 100 * width)
    color = "green" if pct < 70 else "yellow" if pct < 90 else "red"
    return Text("█" * fill + "·" * (width - fill), style=color)


def _gb(n: int) -> str:
    return f"{n / system.GB:.1f}G"


# ── 스웜 페이지 ─────────────────────────────────────────────────────
def sessions_panel(sessions: list[sources.Session], activities: dict[str, str] | None = None) -> Panel:
    activities = activities or {}
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=2)
    t.add_column(ratio=1, no_wrap=True)
    shown = [s for s in sessions if s.kind == "interactive"][:14]
    for s in shown:
        busy = s.status == "busy"
        col = color_for(s.name)
        dot = Text("●" if busy else "○", style="bold green" if busy else "grey50")
        head = Text()
        head.append(s.name[:24], style=col + (" bold" if busy else ""))
        head.append(f"  {s.lane[:12]} {ago(s.status_since / 1000)}", style="grey58")
        t.add_row(dot, head)
        act = activities.get(s.session_id, "")
        if busy and act:
            t.add_row("", Text("  " + act[:46], style="grey42"))
    if not shown:
        t.add_row("", Text("세션 없음", style="grey50"))
    live = sum(1 for s in shown if s.status == "busy")
    return Panel(t, title=f"SESSIONS  [green]{live} busy[/] / {len(shown)}", title_align="left",
                 border_style="grey37", padding=(0, 1))


def commits_panel(commits: list[sources.Commit], names: dict[str, str]) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=5, style="grey58")
    t.add_column(width=14, no_wrap=True)
    t.add_column(width=7, style="grey42")
    t.add_column(width=7, no_wrap=True)
    t.add_column(ratio=1, no_wrap=True)
    for c in commits[:18]:
        who = names.get(c.session_id or "", "")
        col = color_for(who) if who else "grey50"
        tk = Text(c.ticket or "-", style="bold " + (col if c.ticket else "grey42"))
        subj = Text(c.subject[:46], style="grey74")
        if who:
            subj.append(f"  @{who[:10]}", style=col)
        t.add_row(hhmm(c.ts), Text(c.repo[:14], style="grey66"), c.sha, tk, subj)
    if not commits:
        t.add_row("", "", "", "", Text("최근 커밋 없음", style="grey50"))
    return Panel(t, title="COMMIT TICKER", title_align="left", border_style="grey37", padding=(0, 1))


def handoffs_panel(handoffs: list[sources.Handoff]) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=4, style="grey58")
    t.add_column(ratio=1, no_wrap=True)
    for h in handoffs[:12]:
        line = Text()
        line.append(h.frm[:10], style=color_for(h.frm))
        line.append(" → ", style="grey42")
        line.append(h.to[:12], style=color_for(h.to))
        line.append(f"  {h.summary[:40]}", style="grey74")
        t.add_row(iso_ago(h.ts), line)
    if not handoffs:
        t.add_row("", Text("핸드오프 없음", style="grey50"))
    return Panel(t, title="HANDOFFS  (세션 간 보고·위임)", title_align="left", border_style="grey37", padding=(0, 1))


def tickets_panel(tickets: list[sources.Ticket]) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=8, no_wrap=True)
    t.add_column(width=22, no_wrap=True)
    t.add_column(ratio=1, no_wrap=True)
    mx = max((tk.commits for tk in tickets), default=1)
    for tk in tickets[:6]:
        bar = "█" * max(1, round(tk.commits / mx * 18))
        t.add_row(Text(tk.ticket, style="bold cyan"), Text(f"{bar} {tk.commits}", style="cyan"),
                  Text(f"{tk.last_repo[:14]} · {ago(tk.last_ts)} 전", style="grey58"))
    if not tickets:
        t.add_row("", Text("티켓 커밋 없음", style="grey50"), "")
    return Panel(t, title="TICKETS  (커밋 수)", title_align="left", border_style="grey37", padding=(0, 1))


# ── 시스템 페이지 ───────────────────────────────────────────────────
def mem_panel(st: system.SysStat) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=6, style="grey66")
    t.add_column(ratio=1)
    t.add_row("RAM", Text.assemble(gauge(st.mem_pct), f"  {_gb(st.mem_used)}/{_gb(st.mem_total)} ({st.mem_pct:.0f}%)"))
    sw = st.swap_pct
    sw_line = Text.assemble(gauge(sw), f"  {_gb(st.swap_used)}/{_gb(st.swap_total)} ({sw:.0f}%)")
    if st.swap_used > 2 * system.GB:
        sw_line.append("  ⚠ 빌드 분산 필요", style="bold red")
    t.add_row("SWAP", sw_line)
    return Panel(t, title="MEMORY", title_align="left", border_style="grey37", padding=(1, 1))


def cpu_panel(st: system.SysStat) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=6, style="grey66")
    t.add_column(ratio=1)
    t.add_row("CPU", Text.assemble(gauge(st.cpu_pct), f"  {st.cpu_pct:.0f}%  ({st.ncpu} core)"))
    load_style = "red" if st.load1 > st.ncpu else "yellow" if st.load1 > st.ncpu * 0.7 else "green"
    t.add_row("LOAD", Text(f"{st.load1:.2f} · {st.load5:.2f} · {st.load15:.2f}  (1·5·15m)", style=load_style))
    temp = f"{st.temp_c:.0f}°C" if st.temp_c is not None else "-  (osx-cpu-temp 설치 시 표시)"
    t.add_row("TEMP", Text(temp, style="grey66"))
    return Panel(t, title="CPU", title_align="left", border_style="grey37", padding=(1, 1))


def disk_panel(st: system.SysStat) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=6, style="grey66")
    t.add_column(ratio=1)
    t.add_row("DISK /", Text.assemble(gauge(st.disk_pct), f"  {_gb(st.disk_used)}/{_gb(st.disk_total)} ({st.disk_pct:.0f}%)"))
    return Panel(t, title="DISK", title_align="left", border_style="grey37", padding=(1, 1))


def agents_strip(sessions: list[sources.Session], rss: dict[int, int], outbox_pending: int = 0) -> Text:
    """하단 상시 띠 — 활성 세션(agent/worker)과 각 RAM. 양쪽 탭에서 늘 보인다."""
    shown = [s for s in sessions if s.kind == "interactive"]
    busy = sum(1 for s in shown if s.status == "busy")
    total = sum(rss.get(s.pid, 0) for s in shown)
    line = Text()
    line.append(" AGENTS ", style="bold white on grey23")
    line.append(f" {busy} busy / {len(shown)} · 합 {total / system.GB:.1f}G", style="grey66")
    if outbox_pending:
        line.append(f" · outbox {outbox_pending}", style="bold yellow")
    line.append("  │ ", style="grey66")
    for s in shown:
        mem = rss.get(s.pid)
        dot = "●" if s.status == "busy" else "○"
        line.append(f"{dot}{s.name[:10]} ",
                    style=color_for(s.name) + ("" if s.status == "busy" else " dim"))
        line.append(f"{(mem / system.MB):.0f}M " if mem else "-M ", style="grey58")
    return line


def procs_panel(st: system.SysStat) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=8, justify="right", style="grey58")
    t.add_column(ratio=1, no_wrap=True)
    for p in st.top:
        nm = Text(p.name)
        nm.append(f"  {p.pid}", style="grey42")
        t.add_row(f"{p.rss / system.MB:.0f}M", nm)
    if not st.top:
        t.add_row("", Text("프로세스 없음", style="grey50"))
    return Panel(t, title="MEMORY 상위 프로세스", title_align="left", border_style="grey37", padding=(0, 1))


# ── 작업·설정·도구 페이지 ───────────────────────────────────────────
def jobs_panel(jobs: list[harness.Job]) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(ratio=1, no_wrap=True)       # name
    t.add_column(width=9, no_wrap=True)        # state
    t.add_column(width=7, justify="right")     # tokens
    t.add_column(width=5, justify="right")     # inflight
    t.add_column(ratio=2, no_wrap=True)        # detail
    for j in jobs[:12]:
        stl = JOB_STATE_STYLE.get(j.state.lower(), "grey66")
        tok = f"{j.tokens / 1000:.0f}k" if j.tokens else "-"
        inf = f"{j.inflight}+{j.queued}" if (j.inflight or j.queued) else "-"
        t.add_row(Text(j.name[:18], style=color_for(j.name)), Text(j.state, style=stl),
                  Text(tok, style="grey58"), Text(inf, style="grey58"),
                  Text((j.detail or "-")[:40], style="grey50"))
    if not jobs:
        t.add_row(Text("잡 없음", style="grey50"), "", "", "", "")
    return Panel(t, title="SESSION JOBS  (state·토큰·진행중+대기·blocked 사유)",
                 title_align="left", border_style="grey37", padding=(0, 1))


def harness_panel(h: harness.Harness) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=10, style="grey66")
    t.add_column(ratio=1, no_wrap=True)
    t.add_row("model", Text(h.model, style="bold cyan"))
    t.add_row("fallback", Text(f"switchModelsOnFlag={h.switch_models}", style="grey66"))
    t.add_row("autoMode", Text(h.auto_mode, style="grey66"))
    t.add_row("권한모드", Text(h.perm_mode, style="grey66"))
    t.add_row("theme", Text(h.theme, style="grey66"))
    t.add_row("hooks", Text(", ".join(h.hooks) or "-", style="grey58"))
    t.add_row("plugins", Text(f"{len(h.plugins)}개  " + ", ".join(p.split("@")[0] for p in h.plugins[:6]), style="grey58"))
    return Panel(t, title="HARNESS  (~/.claude/settings.json)", title_align="left",
                 border_style="grey37", padding=(1, 1))


KIND_STYLE = {"docker": "blue", "claude": "magenta", "node": "green", "java": "yellow", "python": "cyan"}


def processes_panel(procs: list[system.Proc], limit: int = 24) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=7, justify="right", style="grey58")
    t.add_column(width=8, justify="right", style="grey58")
    t.add_column(width=8, no_wrap=True)
    t.add_column(ratio=1, no_wrap=True)
    for p in procs[:limit]:
        t.add_row(str(p.pid), f"{p.rss / system.MB:.0f}M",
                  Text(p.kind or "", style=KIND_STYLE.get(p.kind, "grey42")), Text(p.name, style="grey74"))
    if not procs:
        t.add_row("", "", "", Text("프로세스 없음", style="grey50"))
    return Panel(t, title="PROCESSES  (RAM 순 — TUI 에선 ↑↓ 선택 후 k 로 종료)",
                 title_align="left", border_style="grey37", padding=(0, 1))


def rules_panel(rows: list[tuple[sources.Session, sources.Rules]]) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(ratio=1, no_wrap=True)
    t.add_column(width=7, no_wrap=True)
    t.add_column(width=7, no_wrap=True)
    t.add_column(ratio=1, no_wrap=True)
    for s, r in rows:
        t.add_row(Text(s.name[:16], style=color_for(s.name)),
                  Text(r.mode, style="grey66"), Text(r.permission, style="grey66"),
                  Text(" ".join(r.rulesets) or "-", style="grey58"))
    if not rows:
        t.add_row(Text("세션 없음", style="grey50"), "", "", "")
    return Panel(t, title="SESSION RULES  (모드·권한·룰셋)", title_align="left",
                 border_style="grey37", padding=(0, 1))


def agents_panel(agents: list[str], plugins: list[str]) -> Panel:
    body = Text()
    body.append(f"Agent 도구로 쓸 수 있는 에이전트 타입 {len(agents)}개\n", style="grey66")
    body.append("  " + ", ".join(agents) + "\n\n", style="grey58")
    body.append(f"플러그인 {len(plugins)}개\n", style="grey66")
    body.append("  " + (", ".join(p.split("@")[0] for p in plugins) or "-"), style="grey58")
    return Panel(body, title="AGENTS · TOOLS  (에이전트 타입·플러그인)", title_align="left",
                 border_style="grey37", padding=(1, 1))
