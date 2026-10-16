# swarm-board

여러 Claude Code 세션이 한 티켓을 **나눠 짓는 모습**과 **이 기계의 자원**을 실시간으로 보는
터미널 TUI(Textual). 블룸버그 터미널처럼 패널을 쪼개 "지금 누가 무엇을 하고, 무엇이
커밋되고, 누가 누구에게 일을 넘겼는지"를 한 화면에서 본다. **전부 로컬 디스크에서 읽는다 —
네트워크 호출 0.**

## 네 페이지 (탭)

### ① 세션 스웜
- **SESSIONS** — 세션 이름·●busy/○idle·레인(cwd)·마지막 활동. busy 세션은 **지금 뭐 하는지** 한 줄(마지막 도구 실행: `$ pytest -q`, `Edit stats.py`, `→work-e0: 완료` 등).
- **COMMIT TICKER** — 전 레포 커밋 실시간, `TKT-NN`·세션(`@이름`) 색으로.
- **HANDOFFS** — 세션 간 보고·위임(최근 3일).
- **TICKETS** — `TKT-NN` 별 커밋 수 막대.

### ② 시스템
- **MEMORY** — RAM·SWAP 게이지(이 맥은 16·24G라 SWAP 2G↑면 `⚠ 빌드 분산 필요`, CLAUDE.md 규칙 14).
- **CPU** — 사용률·load(1·5·15m)·온도(`osx-cpu-temp`/`istats` 있으면, 없으면 `-`).
- **DISK** — `/` 사용률.
- **MEMORY 상위 프로세스** — RAM 많이 먹는 프로세스(claude 세션들이 여기 뜬다).

### ③ 설정·작업
- **SESSION JOBS** — `~/.claude/jobs/<sid>/state.json`: 세션별 state(running/blocked…)·토큰·진행중+대기 작업·blocked 사유. **막히거나 멈춘 작업**이 여기 보인다.
- **HARNESS** — `settings.json`: model·fallback(switchModelsOnFlag)·autoMode·권한모드·theme·hooks·plugins(ponytail·caveman·superpowers… = 세션 규칙의 출처).
- **AGENTS · TOOLS** — `~/.claude/agents/*.md` 에이전트 타입 + 플러그인.
- **SESSION RULES** — 전사에서 뽑은 세션별 mode·권한모드·활성 룰셋(CAVEMAN·PONYTAIL).

**알림**: SWAP>80%·RAM>92%·LOAD>코어×1.5 면 헤더에 `⚠` 표시 + 새 경보만 토스트.

### ④ 프로세스
- 이 기계에서 **메모리에 올라와 도는 것**(docker·node·java·claude 등)을 RAM 순으로. `종류` 태그.
- **↑↓ 로 고르고 `k` 로 종료**(SIGTERM) — 되돌릴 수 없어 **확인 모달**을 먼저 띄운다. Claude 세션·Docker 는 경고. PID 0·1·보드 자신은 보호.

하단 **AGENTS 띠**(모든 탭): 활성 세션과 각 RAM·busy 수·합계.

세션마다 **색 고정**(이름 해시) — 점·커밋·핸드오프가 같은 색이라 눈이 '누구'를 색으로 좇는다.
빈 값은 어디서든 `-`. 무거운 IO(git·jsonl·psutil)는 **백그라운드 스레드**에서 모아 입력이 끊기지 않는다.

## 조작

| 키 | |
|---|---|
| `1` `2` `3` `4` | 스웜 / 시스템 / 설정·작업 / 프로세스 탭 |
| `↑` `↓` | (④) 프로세스 선택 |
| `k` | (④) 고른 프로세스 종료(확인 후) |
| `PageUp` `PageDown` | 활성 탭 스크롤 |
| `r` | 지금 새로고침(평소 2초 자동) |
| `/` | 하단 명령줄로 포커스 |
| `q` | 종료 |

**명령줄**: `/f <검색>` 커밋·티켓 필터 · `/c` 해제 · `/swarm` `/system` `/settings` `/procs` 탭 이동 · `/q` 종료.

## 데이터 출처 (전부 로컬)

| 패널 | 출처 |
|---|---|
| SESSIONS·활동 | `~/.claude/sessions/<pid>.json` + 세션 전사 `…/<sessionId>.jsonl` 꼬리의 마지막 tool_use |
| COMMIT TICKER | `/Users/an/work` 아래 git 레포 `git log`(제목 `TKT-NN`·트레일러 `Claude-Session`), SHA 중복 제거 |
| HANDOFFS | 전사 jsonl 꼬리의 `SendMessage`(최근 3일) |
| TICKETS | 커밋을 `TKT-NN` 별로 묶음 |
| 시스템·프로세스 | `psutil`(mem·swap·cpu·disk·procs·kill)·`os.getloadavg`·온도 도구 |
| 설정·작업 | `~/.claude/jobs/*/state.json`·`settings.json`·`agents/*.md` |

## 쓰기

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python -m swarmboard            # 실시간 TUI, q 종료
python -m swarmboard --once     # 두 페이지 한 번만(스샷·확인)
pytest -q
```

## 안 되는 것 — 다른 세션에 명령 보내기

`<세션명> <명령>` 으로 다른 세션에 **직접 메시지를 넣는 건 지금 안 넣었다.** Claude Code 는
그걸 외부로 안 열어준다: `claude --resume`는 이미 돌고 있는 세션엔 **사본을 새로 뜨고**(라이브
주입 아님), `/tmp/cc-socks/*.sock` 직통은 세션별 auth 키 + 비공개 규격이라 버전마다 깨진다.
필요하면 **outbox 파일 + 전담 relay 세션** 방식으로 붙일 수 있다(별도 작업).

## 한계

- 세션 이름·상태는 `~/.claude/sessions/*.json` 스키마에 기댄다(CC 버전 바뀌면 키 확인).
- 핸드오프·활동은 전사 **꼬리**(수백 KB)만 본다.
- 온도는 맥에 표준 도구가 없다 — `brew install osx-cpu-temp` 하면 뜬다.
