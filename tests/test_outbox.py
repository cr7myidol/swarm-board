"""outbox 큐 — append / pending / mark_sent 라이프사이클."""
from pathlib import Path

from swarmboard import outbox


def test_append_pending_mark(tmp_path: Path):
    ob = tmp_path / "outbox.jsonl"
    sent = tmp_path / "outbox.sent"
    i1 = outbox.append("work-e0", "안녕::테스트", ob)
    i2 = outbox.append("OCPP 서버 구축", "D2 결과", ob)

    p = outbox.pending(ob, sent)
    assert [r["to"] for r in p] == ["work-e0", "OCPP 서버 구축"]
    assert p[0]["message"] == "안녕::테스트" and p[0]["id"] == i1

    outbox.mark_sent(i1, sent)
    p2 = outbox.pending(ob, sent)
    assert [r["id"] for r in p2] == [i2]      # 보낸 건 빠진다

    outbox.mark_sent(i2, sent)
    assert outbox.pending(ob, sent) == []


def test_pending_empty_when_no_files(tmp_path: Path):
    assert outbox.pending(tmp_path / "none.jsonl", tmp_path / "none.sent") == []
