"""시스템 지표·세션 활동·게이지 — 순수 부분 위주, 라이브는 스모크로."""
import json
from pathlib import Path

from swarmboard import sources, system
from swarmboard.render import gauge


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


def test_gauge_scales_and_colors():
    assert len(str(gauge(50, 10))) == 10
    assert "red" in gauge(95).style and "green" in gauge(10).style


def test_read_system_smoke():
    st = system.read_system()
    assert st.mem_total > 0 and 0 <= st.mem_pct <= 100 and st.ncpu >= 1
    assert isinstance(st.top, list)
