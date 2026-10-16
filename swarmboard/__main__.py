"""`python -m swarmboard` 진입점. --once 는 두 페이지를 한 번 그려 콘솔에 찍는다(스샷·확인용)."""
from __future__ import annotations

import argparse


def render_once() -> None:
    from rich.console import Console
    from rich.rule import Rule

    from . import harness, render, sources, system
    system.prime()
    c = Console()
    sess = sources.read_sessions()
    names = sources.session_name_map(sess)
    acts = {s.session_id: sources.session_activity(s.session_id) for s in sess if s.status == "busy"}
    commits = sources.recent_commits()
    c.print(Rule("① 세션 스웜"))
    c.print(render.sessions_panel(sess, acts))
    c.print(render.commits_panel(commits, names))
    c.print(render.handoffs_panel(sources.recent_handoffs(names=names)))
    c.print(render.tickets_panel(sources.ticket_progress(commits)))
    st = system.read_system()
    c.print(Rule("② 시스템"))
    c.print(render.mem_panel(st))
    c.print(render.cpu_panel(st))
    c.print(render.disk_panel(st))
    c.print(render.procs_panel(st))
    c.print(Rule("③ 설정·작업"))
    h = harness.read_harness()
    c.print(render.jobs_panel(harness.read_jobs(names)))
    c.print(render.rules_panel([(s, sources.session_rules(s.session_id)) for s in sess if s.kind == "interactive"]))
    c.print(render.harness_panel(h))
    c.print(render.agents_panel(harness.available_agents(), h.plugins))
    c.print(Rule("④ 프로세스"))
    c.print(render.processes_panel(system.list_processes()))
    c.print(render.agents_strip(sess, system.rss_for_pids([s.pid for s in sess])))


def main() -> None:
    ap = argparse.ArgumentParser(prog="swarmboard", description="Claude 세션 스웜 관제 TUI")
    ap.add_argument("--interval", type=float, default=2.0, help="갱신 주기(초)")
    ap.add_argument("--once", action="store_true", help="한 프레임만 그리고 종료(스샷·확인)")
    args = ap.parse_args()
    if args.once:
        render_once()
        return
    from . import app
    app.run(interval=args.interval)


if __name__ == "__main__":
    main()
