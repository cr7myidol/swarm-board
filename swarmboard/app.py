"""스웜 보드 — Textual TUI. 탭 두 장(세션 스웜 / 시스템), 키로 전환, 하단 명령줄.

키: 1 스웜 · 2 시스템 · r 새로고침 · q 종료.
명령줄: `/f <검색>` 커밋·티켓 필터 · `/swarm` `/system` 탭 이동 · `/c` 필터해제 · `/q` 종료.
(다른 세션에 메시지 보내기는 Claude Code 가 외부로 안 열어줘서 여기선 안 된다 — README 참조.)
"""
from __future__ import annotations

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Input, Static, TabbedContent, TabPane

from . import harness, render, sources, system


class SwarmApp(App):
    CSS = """
    #sessions { width: 38%; }
    #swarm-right { width: 1fr; }
    #swarm-top { height: 1fr; }
    #commits { height: 2fr; }
    #handoffs { height: 1fr; }
    #tickets { height: 11; }
    #sys-top { height: 10; }
    #procs { height: 1fr; }
    #jobs { height: 1fr; }
    #settings-bottom { height: 12; }
    TabPane { overflow-y: auto; }
    #agents { dock: bottom; height: 1; }
    #cmd { dock: bottom; border: round #5f5f5f; }
    Static { padding: 0; }
    """
    BINDINGS = [
        ("1", "swarm", "스웜"),
        ("2", "system", "시스템"),
        ("3", "settings", "설정·작업"),
        ("r", "refresh", "새로고침"),
        ("pageup", "pgup", "▲"),
        ("pagedown", "pgdn", "▼"),
        ("slash", "focus_cmd", "명령"),
        ("q", "quit", "종료"),
    ]

    def __init__(self, interval: float = 2.0) -> None:
        super().__init__()
        self.interval = interval
        self.filter = ""

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with TabbedContent(initial="tab-swarm", id="tabs"):
            with TabPane("① 세션 스웜", id="tab-swarm"):
                with Vertical():
                    with Horizontal(id="swarm-top"):
                        yield Static(id="sessions")
                        with Vertical(id="swarm-right"):
                            yield Static(id="commits")
                            yield Static(id="handoffs")
                    yield Static(id="tickets")
            with TabPane("② 시스템", id="tab-system"):
                with Vertical():
                    with Horizontal(id="sys-top"):
                        yield Static(id="mem")
                        yield Static(id="cpu")
                        yield Static(id="disk")
                    yield Static(id="procs")
            with TabPane("③ 설정·작업", id="tab-settings"):
                with Vertical():
                    yield Static(id="jobs")
                    with Horizontal(id="settings-bottom"):
                        yield Static(id="harness")
                        yield Static(id="toolbox")
        yield Static(id="agents")
        yield Input(placeholder="/f <검색>  ·  /swarm  /system  ·  /c 해제  ·  /q 종료", id="cmd")
        yield Footer()

    def on_mount(self) -> None:
        system.prime()
        self.refresh_data()
        self.set_interval(self.interval, self.refresh_data)

    # ── 데이터 갱신 ────────────────────────────────────────────────
    def refresh_data(self) -> None:
        sess = sources.read_sessions()
        names = sources.session_name_map(sess)
        acts = {s.session_id: sources.session_activity(s.session_id)
                for s in sess if s.status == "busy" and s.kind == "interactive"}
        commits = sources.recent_commits()
        handoffs = sources.recent_handoffs(names=names)
        if self.filter:
            f = self.filter.lower()
            commits = [c for c in commits if f in (c.subject + c.repo + (c.ticket or "")).lower()]
        tickets = sources.ticket_progress(commits)

        self.query_one("#sessions", Static).update(render.sessions_panel(sess, acts))
        self.query_one("#commits", Static).update(render.commits_panel(commits, names))
        self.query_one("#handoffs", Static).update(render.handoffs_panel(handoffs))
        self.query_one("#tickets", Static).update(render.tickets_panel(tickets))

        st = system.read_system()
        self.query_one("#mem", Static).update(render.mem_panel(st))
        self.query_one("#cpu", Static).update(render.cpu_panel(st))
        self.query_one("#disk", Static).update(render.disk_panel(st))
        self.query_one("#procs", Static).update(render.procs_panel(st))

        jobs = harness.read_jobs(names)
        self.query_one("#jobs", Static).update(render.jobs_panel(jobs))
        self.query_one("#harness", Static).update(render.harness_panel(harness.read_harness()))
        self.query_one("#toolbox", Static).update(
            render.agents_panel(harness.available_agents(), harness.read_harness().plugins))

        rss = system.rss_for_pids([s.pid for s in sess])
        self.query_one("#agents", Static).update(render.agents_strip(sess, rss))

    # ── 액션 ──────────────────────────────────────────────────────
    def action_swarm(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-swarm"

    def action_system(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-system"

    def action_settings(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-settings"

    def _active_pane(self):
        tabs = self.query_one("#tabs", TabbedContent)
        try:
            return tabs.get_pane(tabs.active)
        except Exception:
            return None

    def action_pgup(self) -> None:
        p = self._active_pane()
        if p:
            p.scroll_page_up()

    def action_pgdn(self) -> None:
        p = self._active_pane()
        if p:
            p.scroll_page_down()

    def action_refresh(self) -> None:
        self.refresh_data()

    def action_focus_cmd(self) -> None:
        self.query_one("#cmd", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.run_command(event.value.strip())
        event.input.value = ""

    def run_command(self, cmd: str) -> None:
        if not cmd:
            return
        low = cmd.lower()
        if low in ("/q", "/quit", "/exit"):
            self.exit()
        elif low in ("/swarm", "/1"):
            self.action_swarm()
        elif low in ("/system", "/sys", "/2"):
            self.action_system()
        elif low in ("/settings", "/set", "/3"):
            self.action_settings()
        elif low in ("/c", "/clear"):
            self.filter = ""
        elif low.startswith(("/f ", "/filter ")):
            self.filter = cmd.split(" ", 1)[1].strip()
        else:
            self.notify("명령: /f <검색> · /swarm · /system · /c · /q", timeout=4)
            return
        self.refresh_data()


def run(interval: float = 2.0) -> None:
    SwarmApp(interval=interval).run()
