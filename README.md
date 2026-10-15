# swarm-board

여러 Claude Code 세션이 한 티켓을 **나눠 짓는 모습**을 실시간으로 보는 터미널 TUI.
블룸버그 터미널처럼 패널을 쪼개, "지금 누가 무엇을 하고, 무엇이 커밋되고, 누가 누구에게
일을 넘겼는지"를 한 화면에서 본다. **전부 로컬 디스크에서 읽는다 — 네트워크 호출 0.**

```
┌ SWARM BOARD  여러 Claude 세션이 한 티켓을 나눠 짓는 모습 ───────────────┐
├ SESSIONS ─────────────┬ COMMIT TICKER ─────────────────────────────────┤
│ ● work-39  crm-api 4s │ 18:01 crm-web   50f5d92 TKT-67 변경이력 @work-39 │
│ ○ work-e0  crm    2m  │ 18:00 crm-api   a0f627f TKT-67 refresh  @work-e0 │
│ ● OCPP     work   1m  │ 17:56 crm-flyway d167a01 TKT-67 trigger @work-39 │
│                       ├ HANDOFFS (세션 간 보고·위임) ────────────────────┤
│                       │ 2m work-39 → work-e0  변경이력 완료 보고          │
│                       │ 5m work-e0 → work-39  stats 하위작업 떼줌         │
├ TICKETS (커밋 수) ─────┴──────────────────────────────────────────────────┤
│ TKT-67  ████████████ 12   crm-web · 1m 전                                  │
│ TKT-66  ████ 4            csms-api · 2h 전                                 │
└ Ctrl-C 종료 · 2초마다 갱신 · 전부 로컬(네트워크 0) ───────────────────────┘
```

## 보는 것

| 패널 | 출처 |
|---|---|
| **SESSIONS** | `~/.claude/sessions/<pid>.json` — 이름·busy/idle·레인(cwd)·마지막 활동 |
| **COMMIT TICKER** | `/Users/an/work` 아래 git 레포들의 `git log` — 제목의 `TKT-NN`, 트레일러 `Claude-Session` 으로 세션 매칭 |
| **HANDOFFS** | 세션 전사(`~/.claude/projects/.../<sessionId>.jsonl`) 꼬리에서 `SendMessage` |
| **TICKETS** | 커밋을 `TKT-NN` 별로 묶은 진행 막대 |

세션마다 **색을 고정**한다 — 점·커밋·핸드오프가 같은 색이라 눈이 '누구'를 색 하나로 좇는다.

## 쓰기

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python -m swarmboard            # 실시간(2초 갱신), Ctrl-C 종료
python -m swarmboard --once     # 한 프레임만(스샷·확인용)
python -m swarmboard --interval 1
```

## 시험

```bash
pytest -q
```

## 한계

- 세션 이름·상태는 Claude Code 가 쓰는 `~/.claude/sessions/*.json` 스키마에 기댄다(버전 바뀌면 키 확인).
- 핸드오프는 전사 **꼬리**(기본 400KB)만 본다 — 오래된 메시지는 안 보인다.
- 커밋은 `/Users/an/work` 아래 1~2단계 레포만 훑는다.
