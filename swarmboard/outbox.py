"""세션에 보낼 메시지 큐 — 보드가 쌓고(append), relay 세션이 비운다(pending→mark_sent).

독립 TUI 는 다른 Claude 세션에 직접 메시지를 못 넣는다(CC 가 소켓을 안 열어줌). 그래서
보드는 '보낼 의도'만 파일에 적고, SendMessage 를 가진 **relay Claude 세션**이 그걸 읽어
실제로 보낸다(RELAY.md 참조).

레이스 회피: 새 의도는 outbox.jsonl 에 append-only, 보낸 id 는 outbox.sent 에 append-only.
pending = outbox 에 있으나 sent 에 없는 것. 둘 다 덮어쓰기 없음.

주의: 이 큐는 평문 파일이다 — 비밀번호·OTP·토큰 같은 소유 증명 값은 넣지 말 것.
"""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

OUTBOX = Path.home() / ".claude" / "swarm-outbox.jsonl"
SENT = Path.home() / ".claude" / "swarm-outbox.sent"


def append(to: str, message: str, outbox: Path = OUTBOX) -> str:
    iid = uuid.uuid4().hex[:12]
    rec = {"id": iid, "ts": datetime.now(timezone.utc).isoformat(), "to": to, "message": message}
    with open(outbox, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return iid


def _sent_ids(sent: Path = SENT) -> set[str]:
    try:
        return {ln.strip() for ln in sent.read_text().splitlines() if ln.strip()}
    except FileNotFoundError:
        return set()


def pending(outbox: Path = OUTBOX, sent: Path = SENT) -> list[dict]:
    done = _sent_ids(sent)
    out: list[dict] = []
    try:
        for ln in outbox.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                r = json.loads(ln)
            except Exception:
                continue
            if r.get("id") not in done:
                out.append(r)
    except FileNotFoundError:
        pass
    return out


def mark_sent(iid: str, sent: Path = SENT) -> None:
    with open(sent, "a", encoding="utf-8") as f:
        f.write(iid + "\n")


def main() -> None:
    import sys
    args = sys.argv[1:]
    cmd = args[0] if args else "pending"
    if cmd == "pending":
        print(json.dumps(pending(), ensure_ascii=False, indent=2))
    elif cmd == "mark" and len(args) > 1:
        mark_sent(args[1])
        print(f"marked {args[1]}")
    elif cmd == "send" and len(args) > 2:
        print(append(args[1], " ".join(args[2:])))
    elif cmd == "count":
        print(len(pending()))
    else:
        print("usage: python -m swarmboard.outbox [pending|count|mark <id>|send <to> <msg...>]")
        print(f"       (now {time.strftime('%H:%M')}, {len(pending())} pending)")


if __name__ == "__main__":
    main()
