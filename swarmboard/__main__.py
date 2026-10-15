"""`python -m swarmboard` 진입점. --once 는 한 프레임만 그리고 끝(스모크·스샷용)."""
from __future__ import annotations

import argparse

from . import app


def main() -> None:
    ap = argparse.ArgumentParser(prog="swarmboard", description="Claude 세션 스웜 관제 TUI")
    ap.add_argument("--interval", type=float, default=2.0, help="갱신 주기(초)")
    ap.add_argument("--once", action="store_true", help="한 프레임만 그리고 종료")
    args = ap.parse_args()

    if args.once:
        from rich.console import Console
        Console().print(app.build(app.make_layout()))
        return
    app.run(interval=args.interval)


if __name__ == "__main__":
    main()
