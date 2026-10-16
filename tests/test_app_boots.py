"""헤드리스 부팅 — CSS 파싱·compose·on_mount(refresh_data)가 실제로 뜨는지.

--once 는 Textual 을 안 거치므로 CSS 오류를 못 잡는다. 이 테스트가 앱을 headless 로
띄워(run_test) CSS·마운트 예외를 잡는다. 라이브 디스크를 읽지만 읽기 전용이라 안전.
"""
import asyncio


def test_app_boots_headless():
    from swarmboard.app import SwarmApp

    async def go():
        app = SwarmApp(interval=999)      # 타이머 재실행 안 되게 길게
        async with app.run_test() as pilot:
            await pilot.pause()
            await app.workers.wait_for_complete()   # 스레드 refresh 워커가 데이터 채울 때까지
            await pilot.pause()
            # 탭 전환·명령도 한 번씩 — 액션 경로가 안 터지는지
            await pilot.press("2")
            await pilot.press("3")
            await pilot.press("pagedown")
            await pilot.press("pageup")
            await pilot.press("4")       # 프로세스 탭
            await pilot.press("k")       # kill 확인모달 열림
            await pilot.press("escape")  # 취소(실제 종료 안 함)
            await pilot.press("slash")   # 명령줄 포커스
            await pilot.press("escape")  # 포커스 해제 → 숫자키 복귀
            await pilot.press("2")       # 포커스 해제 후 탭 전환 되는지
            await pilot.press("1")
            app.run_command("/f TKT")
            app.run_command("/c")
            app.run_command("@::")        # 전송 파서 가드(빈 값 → 큐 안 함)

    asyncio.run(go())
