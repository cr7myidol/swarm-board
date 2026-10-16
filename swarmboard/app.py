"""스웜 보드 — Textual TUI. 탭 두 장(세션 스웜 / 시스템), 키로 전환, 하단 명령줄.

키: 1 스웜 · 2 시스템 · r 새로고침 · q 종료.
명령줄: `/f <검색>` 커밋·티켓 필터 · `/swarm` `/system` 탭 이동 · `/c` 필터해제 · `/q` 종료.
(다른 세션에 메시지 보내기는 Claude Code 가 외부로 안 열어줘서 여기선 안 된다 — README 참조.)
"""
from __future__ import annotations

import os

from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Static, TabbedContent, TabPane

from . import harness, outbox, render, sources, system


class ConfirmKill(ModalScreen[bool]):
    """프로세스 종료 확인 — kill 은 되돌릴 수 없어 한 번 더 묻는다."""

    CSS = """
    ConfirmKill { align: center middle; }
    #box { width: 60; height: auto; border: round #d75f5f; background: $panel; padding: 1 2; }
    #warn { color: #ffaf00; }
    #hint { color: #808080; }
    #btns { height: auto; align-horizontal: right; }
    Button { margin-left: 1; }
    Button:focus { text-style: bold reverse; }   /* 지금 커서가 어느 버튼인지 확실히 */
    """
    BINDINGS = [("escape", "cancel", "취소"), ("n", "cancel", "취소"), ("y", "confirm", "종료"),
                ("left", "focus_previous", ""), ("right", "focus_next", "")]

    def __init__(self, pid: int, name: str, warn: str = "") -> None:
        super().__init__()
        self._pid, self._name, self._warn = pid, name, warn

    def compose(self) -> ComposeResult:
        with Vertical(id="box"):
            yield Label("프로세스 종료 (SIGTERM)")
            yield Label(f"{self._name}  (PID {self._pid})")
            if self._warn:
                yield Label(self._warn, id="warn")
            yield Label("Y 종료 · N 또는 Esc 취소  (←→ 로도 이동)", id="hint")
            with Horizontal(id="btns"):
                yield Button("취소 (N)", id="no")
                yield Button("종료 (Y)", variant="error", id="yes")

    def on_mount(self) -> None:
        self.query_one("#no", Button).focus()   # 커서는 안전한 「취소」에서 시작

    def on_button_pressed(self, e: Button.Pressed) -> None:
        self.dismiss(e.button.id == "yes")

    def action_cancel(self) -> None:
        self.dismiss(False)

    def action_confirm(self) -> None:
        self.dismiss(True)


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
    #rules { height: 9; }
    #settings-bottom { height: 12; }
    #proctable { height: 1fr; }
    TabPane { overflow-y: auto; }
    #agents { dock: bottom; height: 1; }
    #cmd { dock: bottom; border: round #5f5f5f; }
    Static { padding: 0; }
    """
    BINDINGS = [
        ("1", "swarm", "스웜"),
        ("2", "system", "시스템"),
        ("3", "settings", "설정·작업"),
        ("4", "procs_tab", "프로세스"),
        ("k", "kill", "kill"),
        ("r", "refresh", "새로고침"),
        ("pageup", "pgup", "▲"),
        ("pagedown", "pgdn", "▼"),
        ("slash", "focus_cmd", "명령"),
        ("escape", "unfocus", "포커스해제"),
        ("q", "quit", "종료"),
    ]

    def __init__(self, interval: float = 2.0) -> None:
        super().__init__()
        self.interval = interval
        self.filter = ""
        self._last_alerts: set[str] = set()
        self.title = "SWARM BOARD"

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
                    yield Static(id="rules")
                    with Horizontal(id="settings-bottom"):
                        yield Static(id="harness")
                        yield Static(id="toolbox")
            with TabPane("④ 프로세스", id="tab-procs"):
                yield DataTable(id="proctable", cursor_type="row", zebra_stripes=True)
        yield Static(id="agents")
        yield Input(placeholder="/f <검색> · @<세션명>::<메시지> 전송 · /swarm /system /settings /procs · /q", id="cmd")
        yield Footer()

    def on_mount(self) -> None:
        system.prime()
        self.proc_rows: list[tuple[int, str]] = []
        table = self.query_one("#proctable", DataTable)
        table.add_columns("PID", "RAM", "종류", "이름")
        self.refresh_tick()
        self.set_interval(self.interval, self.refresh_tick)
        self.set_focus(None)   # 시작부터 Input 에 포커스가 가면 숫자키가 글자로 먹힌다

    # ── 데이터 갱신 ────────────────────────────────────────────────
    # IO(git log·jsonl·psutil)는 무거워 UI 스레드에서 돌리면 입력이 끊긴다.
    # 그래서 스레드 워커가 모으고(_gather), 결과만 메인에서 그린다(_apply).
    @work(thread=True, exclusive=True)
    def refresh_tick(self) -> None:
        data = self._gather()
        self.call_from_thread(self._apply, data)

    def _gather(self) -> dict:
        sess = sources.read_sessions()
        names = sources.session_name_map(sess)
        commits = sources.recent_commits()
        if self.filter:
            f = self.filter.lower()
            commits = [c for c in commits if f in (c.subject + c.repo + (c.ticket or "")).lower()]
        h = harness.read_harness()
        return {
            "sess": sess, "names": names,
            "acts": {s.session_id: sources.session_activity(s.session_id)
                     for s in sess if s.status == "busy" and s.kind == "interactive"},
            "commits": commits,
            "handoffs": sources.recent_handoffs(names=names),
            "tickets": sources.ticket_progress(commits),
            "st": system.read_system(),
            "rss": system.rss_for_pids([s.pid for s in sess]),
            "jobs": harness.read_jobs(names), "harness": h,
            "agents": harness.available_agents(), "procs": system.list_processes(),
            "rules": [(s, sources.session_rules(s.session_id))
                      for s in sess if s.kind == "interactive"],
            "outbox": len(outbox.pending()),
        }

    def _alerts(self, d: dict) -> list[str]:
        st = d["st"]
        a = []
        if st.swap_pct > 80 or st.swap_used > 3 * system.GB:
            a.append(f"SWAP {st.swap_pct:.0f}%")
        if st.mem_pct > 92:
            a.append(f"RAM {st.mem_pct:.0f}%")
        if st.load1 > st.ncpu * 1.5:
            a.append(f"LOAD {st.load1:.1f}")
        return a

    def _apply(self, d: dict) -> None:
        self.query_one("#sessions", Static).update(render.sessions_panel(d["sess"], d["acts"]))
        self.query_one("#commits", Static).update(render.commits_panel(d["commits"], d["names"]))
        self.query_one("#handoffs", Static).update(render.handoffs_panel(d["handoffs"]))
        self.query_one("#tickets", Static).update(render.tickets_panel(d["tickets"]))
        self.query_one("#mem", Static).update(render.mem_panel(d["st"]))
        self.query_one("#cpu", Static).update(render.cpu_panel(d["st"]))
        self.query_one("#disk", Static).update(render.disk_panel(d["st"]))
        self.query_one("#procs", Static).update(render.procs_panel(d["st"]))
        self.query_one("#jobs", Static).update(render.jobs_panel(d["jobs"]))
        self.query_one("#harness", Static).update(render.harness_panel(d["harness"]))
        self.query_one("#toolbox", Static).update(render.agents_panel(d["agents"], d["harness"].plugins))
        self.query_one("#rules", Static).update(render.rules_panel(d["rules"]))
        self.query_one("#agents", Static).update(render.agents_strip(d["sess"], d["rss"], d["outbox"]))
        self._fill_proctable(d["procs"])

        alerts = self._alerts(d)
        self.sub_title = "⚠ " + " · ".join(alerts) if alerts else "로컬 전용 · 네트워크 0"
        new = set(alerts) - self._last_alerts
        if new:
            self.notify("⚠ " + " · ".join(sorted(new)), severity="warning", timeout=5)
        self._last_alerts = set(alerts)

    def _fill_proctable(self, procs: list) -> None:
        table = self.query_one("#proctable", DataTable)
        keep = table.cursor_row                      # 갱신 후 커서 유지
        table.clear()
        self.proc_rows = []
        for p in procs:
            table.add_row(str(p.pid), f"{p.rss / system.MB:.0f}M", p.kind or "-", p.name)
            self.proc_rows.append((p.pid, p.name))
        if self.proc_rows and keep is not None:
            table.move_cursor(row=min(keep, len(self.proc_rows) - 1))

    # ── 액션 ──────────────────────────────────────────────────────
    def action_swarm(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-swarm"
        self.set_focus(None)

    def action_system(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-system"
        self.set_focus(None)

    def action_settings(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-settings"
        self.set_focus(None)

    def action_procs_tab(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-procs"
        self.query_one("#proctable", DataTable).focus()   # ↑↓ 로 고르게

    def action_kill(self) -> None:
        if self.query_one("#tabs", TabbedContent).active != "tab-procs":
            self.notify("프로세스 탭(4)에서 ↑↓ 로 고른 뒤 k", timeout=3)
            return
        row = self.query_one("#proctable", DataTable).cursor_row
        if row is None or row >= len(self.proc_rows):
            return
        pid, name = self.proc_rows[row]
        if pid == os.getpid():
            self.notify("보드 자신은 종료하지 않는다", severity="warning", timeout=3)
            return
        warn = ""
        low = name.lower()
        if "claude" in low:
            warn = "⚠ Claude 세션이다 — 그 세션의 작업이 날아간다"
        elif "docker" in low:
            warn = "⚠ Docker — 올라온 컨테이너가 멈출 수 있다"
        self.push_screen(ConfirmKill(pid, name, warn), lambda ok, pid=pid: self._do_kill(ok, pid))

    def _do_kill(self, ok: bool, pid: int) -> None:
        if not ok:
            return
        done, msg = system.kill_pid(pid)
        self.notify(msg, severity="information" if done else "error", timeout=4)
        self.refresh_tick()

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
        self.refresh_tick()

    def action_focus_cmd(self) -> None:
        self.query_one("#cmd", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.run_command(event.value.strip())
        event.input.value = ""
        self._restore_focus()   # 명령 끝나면 포커스를 풀어 1/2/3/4·k 가 다시 먹게

    def _restore_focus(self) -> None:
        # 프로세스 탭이면 표에 포커스(↑↓), 아니면 포커스 해제(앱 단축키가 먹음).
        if self.query_one("#tabs", TabbedContent).active == "tab-procs":
            self.query_one("#proctable", DataTable).focus()
        else:
            self.set_focus(None)

    def action_unfocus(self) -> None:
        self._restore_focus()

    def run_command(self, cmd: str) -> None:
        if not cmd:
            return
        low = cmd.lower()
        if cmd.startswith("@") or low.startswith("/send "):
            body = cmd[1:] if cmd.startswith("@") else cmd[6:]
            if "::" in body:
                to, msg = (x.strip() for x in body.split("::", 1))
            else:
                parts = body.split(" ", 1)
                to, msg = parts[0].strip(), (parts[1].strip() if len(parts) > 1 else "")
            if to and msg:
                outbox.append(to, msg)
                self.notify(f"outbox 큐: {to} ← {msg[:30]} (relay 세션이 전달)", timeout=4)
            else:
                self.notify("형식: @<세션명>::<메시지>", severity="warning", timeout=4)
            return
        if low in ("/q", "/quit", "/exit"):
            self.exit()
        elif low in ("/swarm", "/1"):
            self.action_swarm()
        elif low in ("/system", "/sys", "/2"):
            self.action_system()
        elif low in ("/settings", "/set", "/3"):
            self.action_settings()
        elif low in ("/procs", "/proc", "/4"):
            self.action_procs_tab()
        elif low in ("/c", "/clear"):
            self.filter = ""
        elif low.startswith(("/f ", "/filter ")):
            self.filter = cmd.split(" ", 1)[1].strip()
        else:
            self.notify("명령: /f <검색> · /swarm · /system · /c · /q", timeout=4)
            return
        self.refresh_tick()


def run(interval: float = 2.0) -> None:
    SwarmApp(interval=interval).run()
