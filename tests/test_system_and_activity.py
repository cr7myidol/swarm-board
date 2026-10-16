"""시스템 지표·세션 활동·게이지 — 순수 부분 위주, 라이브는 스모크로."""
import json
from pathlib import Path

from swarmboard import sources, system
from swarmboard.render import agents_strip, gauge


def test_fmt_tool_bash_takes_first_line():
    s = sources._fmt_tool("Bash", {"command": "cd /x && make\nsecond line"})
    assert s.startswith("$ cd /x && make") and "second" not in s


def test_fmt_tool_file_and_send():
    assert sources._fmt_tool("Edit", {"file_path": "/a/b/stats.py"}) == "Edit stats.py"
    assert sources._fmt_tool("SendMessage", {"to": "work-e0", "summary": "완료"}) == "→work-e0: 완료"


def test_session_activity_reads_last_tool_use(tmp_path: Path):
    f = tmp_path / "sid.jsonl"
    lines = [
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "/x/a.py"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result"}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "pytest -q"}}]}},
    ]
    f.write_text("\n".join(json.dumps(x) for x in lines))
    assert sources.session_activity("sid", tmp_path) == "$ pytest -q"   # 마지막 것


def test_session_activity_missing_file(tmp_path: Path):
    assert sources.session_activity("nope", tmp_path) == ""


def test_session_rules(tmp_path: Path):
    f = tmp_path / "sid.jsonl"
    lines = [
        {"type": "mode", "mode": "normal"},
        {"type": "permission-mode", "permissionMode": "auto"},
        {"type": "user", "message": {"content": "CAVEMAN MODE ACTIVE — level: full"}},
        {"type": "mode", "mode": "plan"},     # 나중 것이 이긴다
    ]
    f.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in lines))
    r = sources.session_rules("sid", tmp_path)
    assert r.mode == "plan" and r.permission == "auto" and r.rulesets == ["CAVEMAN"]


def test_gauge_scales_and_colors():
    assert len(str(gauge(50, 10))) == 10
    assert "red" in gauge(95).style and "green" in gauge(10).style


def test_agents_strip_shows_names_and_ram():
    S = sources.Session
    sess = [S(pid=10, name="work-39", status="busy", cwd="/x", session_id="a", updated_at=0, status_since=0, kind="interactive"),
            S(pid=11, name="work-e0", status="idle", cwd="/y", session_id="b", updated_at=0, status_since=0, kind="interactive")]
    txt = str(agents_strip(sess, {10: 500 * system.MB, 11: 600 * system.MB}))
    assert "work-39" in txt and "work-e0" in txt and "500M" in txt and "1 busy / 2" in txt


def test_rss_for_pids_smoke():
    import os
    out = system.rss_for_pids([os.getpid(), 99999999])
    assert out.get(os.getpid(), 0) > 0 and 99999999 not in out


def test_read_system_smoke():
    st = system.read_system()
    assert st.mem_total > 0 and 0 <= st.mem_pct <= 100 and st.ncpu >= 1
    assert isinstance(st.top, list)


def test_proc_kind():
    assert system.proc_kind("com.docker.backend") == "docker"
    assert system.proc_kind("claude.exe") == "claude"
    assert system.proc_kind("java") == "java"
    assert system.proc_kind("Finder") == ""


def test_kill_pid_terminates_and_guards():
    import subprocess
    import time

    p = subprocess.Popen(["sleep", "30"])
    ok, _ = system.kill_pid(p.pid)
    assert ok
    for _ in range(60):
        if p.poll() is not None:
            break
        time.sleep(0.05)
    assert p.poll() is not None               # 실제로 죽었다
    assert system.kill_pid(1)[0] is False      # 보호된 PID 거부
    assert system.kill_pid(p.pid)[0] is False  # 이미 없는 pid
