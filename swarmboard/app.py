"""스웜 보드 TUI — 블룸버그 터미널풍 4패널 실시간 화면.

세션별로 색을 고정한다(점·커밋·핸드오프가 같은 색) — 눈이 '누구'를 색 하나로 좇게.
키 입력 처리는 안 한다(Ctrl-C 로 종료). 단순한 폴링 Live 루프.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from rich.align import Align
from rich.console import Group
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from . import sources

# 세션 색 팔레트 — 이름 해시로 고정 배정. 회색/빨강은 상태 표시에 쓰니 뺀다.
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
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return ago(t.timestamp())
    except Exception:
        return "?"


def hhmm(epoch_sec: float) -> str:
    return datetime.fromtimestamp(epoch_sec).strftime("%H:%M")


# ── 패널 렌더 ───────────────────────────────────────────────────────
def sessions_panel(sessions: list[sources.Session]) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=2)
    t.add_column(ratio=1, no_wrap=True)
    t.add_column(justify="right", no_wrap=True)
    shown = [s for s in sessions if s.kind == "interactive"][:14]
    for s in shown:
        busy = s.status == "busy"
        dot = Text("●" if busy else "○", style="bold green" if busy else "grey50")
        name = Text(s.name[:22], style=color_for(s.name) + (" bold" if busy else ""))
        meta = Text(f"{s.lane[:14]} {ago(s.status_since / 1000)}", style="grey58")
        t.add_row(dot, name, meta)
    if not shown:
        t.add_row("", Text("세션 없음", style="grey50"), "")
    live = sum(1 for s in shown if s.status == "busy")
    return Panel(t, title=f"SESSIONS  [green]{live} busy[/] / {len(shown)}", title_align="left",
                 border_style="grey37", padding=(0, 1))


def commits_panel(commits: list[sources.Commit], names: dict[str, str]) -> Panel:
    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(width=5, style="grey58")      # time
    t.add_column(width=14, no_wrap=True)        # repo
    t.add_column(width=7, style="grey42")       # sha
    t.add_column(width=7, no_wrap=True)         # ticket
    t.add_column(ratio=1, no_wrap=True)         # subject · session
    for c in commits[:16]:
        who = names.get(c.session_id or "", "")
        col = color_for(who) if who else "grey50"
        tk = Text(c.ticket or "-", style="bold " + (col if c.ticket else "grey42"))
        subj = Text(c.subject[:48], style="grey74")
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
        line.append(f"{h.frm[:10]}", style=color_for(h.frm))
        line.append(" → ", style="grey42")
        line.append(f"{h.to[:12]}", style=color_for(h.to))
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
        t.add_row(Text(tk.ticket, style="bold cyan"),
                  Text(f"{bar} {tk.commits}", style="cyan"),
                  Text(f"{tk.last_repo[:14]} · {ago(tk.last_ts)} 전", style="grey58"))
    if not tickets:
        t.add_row("", Text("티켓 커밋 없음", style="grey50"), "")
    return Panel(t, title="TICKETS  (커밋 수)", title_align="left", border_style="grey37", padding=(0, 1))


def header() -> Panel:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    txt = Text.assemble(("  SWARM BOARD ", "bold white on grey23"),
                        ("  여러 Claude 세션이 한 티켓을 나눠 짓는 모습", "grey70"),
                        ("    " + now, "grey50"))
    return Panel(Align.left(txt), border_style="grey23", padding=0)


def build(layout: Layout) -> Layout:
    sess = sources.read_sessions()
    names = sources.session_name_map(sess)
    commits = sources.recent_commits()
    handoffs = sources.recent_handoffs(names=names)
    tickets = sources.ticket_progress(commits)

    layout["header"].update(header())
    layout["sessions"].update(sessions_panel(sess))
    layout["commits"].update(commits_panel(commits, names))
    layout["handoffs"].update(handoffs_panel(handoffs))
    layout["tickets"].update(tickets_panel(tickets))
    layout["footer"].update(Align.center(Text("Ctrl-C 종료 · 2초마다 갱신 · 전부 로컬(네트워크 0)", style="grey42")))
    return layout


def make_layout() -> Layout:
    root = Layout()
    root.split_column(
        Layout(name="header", size=3),
        Layout(name="body", ratio=1),
        Layout(name="tickets", size=9),
        Layout(name="footer", size=1),
    )
    root["body"].split_row(Layout(name="sessions", ratio=2), Layout(name="right", ratio=3))
    root["right"].split_column(Layout(name="commits", ratio=3), Layout(name="handoffs", ratio=2))
    return root


def run(interval: float = 2.0) -> None:
    layout = make_layout()
    with Live(build(layout), refresh_per_second=4, screen=True) as live:
        try:
            while True:
                time.sleep(interval)
                live.update(build(layout))
        except KeyboardInterrupt:
            pass
