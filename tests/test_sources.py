"""순수 파서 시험 — 라이브 디스크 없이 고정 입력으로."""
import json
from pathlib import Path

from swarmboard import sources
from swarmboard.render import ago, color_for

FS = sources.FS


def test_parse_commit_record_with_ticket_and_session():
    rec = FS.join(["1792000000", "abcdef1234567", "[ADD][TKT-67] 상담 변경이력",
                   "본문\n\nCo-Authored-By: x\nClaude-Session: 908aabe6-7d71"])
    c = sources.parse_commit_record(rec, "crm-api")
    assert c and c.ts == 1792000000 and c.sha == "abcdef1" and c.ticket == "TKT-67"
    assert c.session_id == "908aabe6-7d71" and c.repo == "crm-api"


def test_parse_commit_record_no_ticket_no_session():
    rec = FS.join(["1792000001", "deadbeef00", "chore: tidy", ""])
    c = sources.parse_commit_record(rec, "r")
    assert c and c.ticket is None and c.session_id is None


def test_parse_commit_record_rejects_garbage():
    assert sources.parse_commit_record("", "r") is None
    assert sources.parse_commit_record("not-a-record", "r") is None
    assert sources.parse_commit_record(FS.join(["notdigit", "sha", "subj"]), "r") is None


def test_extract_handoffs():
    line = json.dumps({
        "timestamp": "2026-10-15T09:00:00.000Z", "type": "assistant",
        "message": {"content": [
            {"type": "text", "text": "..."},
            {"type": "tool_use", "name": "SendMessage",
             "input": {"to": "work-e0", "summary": "완료 보고", "message": "..."}},
        ]},
    })
    hs = sources.extract_handoffs(line + "\n", from_name="work-39")
    assert len(hs) == 1 and hs[0].frm == "work-39" and hs[0].to == "work-e0" and hs[0].summary == "완료 보고"


def test_extract_handoffs_ignores_other_lines():
    assert sources.extract_handoffs('{"type":"user"}\nnot json\n', "x") == []


def test_ticket_progress_aggregates_and_sorts():
    cs = [
        sources.Commit(ts=10, repo="a", sha="1", ticket="TKT-1", subject="", session_id=None),
        sources.Commit(ts=30, repo="b", sha="2", ticket="TKT-1", subject="", session_id=None),
        sources.Commit(ts=20, repo="c", sha="3", ticket="TKT-2", subject="", session_id=None),
        sources.Commit(ts=5, repo="d", sha="4", ticket=None, subject="", session_id=None),
    ]
    tp = sources.ticket_progress(cs)
    assert [t.ticket for t in tp] == ["TKT-1", "TKT-2"]      # 최근 커밋순(TKT-1 last_ts=30)
    t1 = next(t for t in tp if t.ticket == "TKT-1")
    assert t1.commits == 2 and t1.last_ts == 30 and t1.last_repo == "b"


def test_read_sessions(tmp_path: Path):
    (tmp_path / "100.json").write_text(json.dumps({
        "pid": 100, "sessionId": "sid-1", "name": "work-39", "status": "busy",
        "cwd": "/Users/an/work/crm/crm-api", "updatedAt": 2, "statusUpdatedAt": 2, "kind": "interactive"}))
    (tmp_path / "101.json").write_text(json.dumps({
        "pid": 101, "sessionId": "sid-2", "name": "work-e0", "status": "idle",
        "cwd": "/Users/an/work", "updatedAt": 1, "statusUpdatedAt": 1, "kind": "interactive"}))
    (tmp_path / "bad.json").write_text("{not json")
    ss = sources.read_sessions(tmp_path)
    assert [s.name for s in ss] == ["work-39", "work-e0"]     # busy 먼저
    assert ss[0].lane == "crm-api"
    assert sources.session_name_map(ss) == {"sid-1": "work-39", "sid-2": "work-e0"}


def test_color_for_is_stable():
    assert color_for("work-39") == color_for("work-39")
    assert isinstance(ago(0), str)
