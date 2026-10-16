# 세션 전송 relay

swarm-board 는 다른 Claude 세션에 메시지를 **직접 못 넣는다**(Claude Code 가 세션 소켓을
외부로 안 열어줌). 그래서 보드는 '보낼 의도'만 `~/.claude/swarm-outbox.jsonl` 에 쌓고,
`SendMessage` 를 가진 **relay Claude 세션**이 그걸 읽어 실제로 보낸다.

```
보드(@세션::메시지)  ──append──▶  ~/.claude/swarm-outbox.jsonl  ──drain──▶  relay 세션 ──SendMessage──▶ 대상 세션
```

## 1) 보드에서 큐에 넣기

하단 명령줄에:

```
@work-e0::빌드 끝나면 알려줘
@OCPP HTTP와 websocket 서버 구축::D2 결과 공유 부탁
```

세션 이름에 공백이 있어 **`::` 로 메시지와 가른다**. 넣으면 하단 AGENTS 띠에 `outbox N` 표시.

## 2) relay 세션 띄우기 (한 번)

전용 Claude Code 세션을 하나 열고 아래를 `/loop` 로 건다(10초 주기 예):

```
/loop 10s  ~/.claude/swarm-outbox.jsonl 을 비우는 relay 역할.
매 주기:
1. `python -m swarmboard.outbox pending` 실행(스웜보드 .venv 파이썬으로:
   /Users/an/work/swarm-board/.venv/bin/python -m swarmboard.outbox pending).
2. 나온 각 항목에 대해 SendMessage(to=항목.to, message=항목.message).
3. 보낸 항목마다 `python -m swarmboard.outbox mark <id>` 로 표시.
pending 이 비면 아무것도 하지 말 것. 보고는 보낸 건수 한 줄만.
```

> relay 는 사용자 자신의 세션들에게, 사용자가 보드에 입력한 메시지를 전달할 뿐이다.
> 큐는 평문 파일이므로 **비밀번호·OTP·토큰 같은 소유 증명 값은 보드에 넣지 말 것**.

## CLI (relay 세션이 쓰는 것)

```
python -m swarmboard.outbox pending      # 대기 목록 JSON
python -m swarmboard.outbox mark <id>    # 전달 완료 표시
python -m swarmboard.outbox count        # 대기 수
python -m swarmboard.outbox send <to> <msg...>   # 수동 큐잉(테스트)
```
