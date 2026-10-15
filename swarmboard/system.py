"""이 기계의 자원 — 메모리·스왑·CPU·디스크·온도·무거운 프로세스.

이 맥은 16GB 라 세션 여럿이 빌드를 돌리면 swap 이 차고 전체가 느려진다(CLAUDE.md 규칙 14).
그래서 swap 과 메모리 상위 프로세스를 눈에 띄게 둔다. 온도는 맥에 표준 도구가 없어
osx-cpu-temp·istats 가 있으면 읽고 없으면 None('-' 로 표기).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field

import psutil

GB = 1024 ** 3
MB = 1024 ** 2


@dataclass
class Proc:
    pid: int
    name: str
    rss: int       # bytes
    kind: str = ""  # docker | node | java | python | claude | ""


def proc_kind(name: str) -> str:
    n = name.lower()
    if "docker" in n or "com.docker" in n or n == "dockerd":
        return "docker"
    if "claude" in n:
        return "claude"
    if n.startswith("node") or "node" in n:
        return "node"
    if "java" in n or "gradle" in n:
        return "java"
    if n.startswith("python") or "python" in n:
        return "python"
    return ""


@dataclass
class SysStat:
    mem_total: int
    mem_used: int
    mem_pct: float
    swap_used: int
    swap_total: int
    swap_pct: float
    cpu_pct: float
    load1: float
    load5: float
    load15: float
    ncpu: int
    disk_used: int
    disk_total: int
    disk_pct: float
    temp_c: float | None
    top: list[Proc] = field(default_factory=list)


def cpu_temp() -> float | None:
    """맥: osx-cpu-temp 또는 istats. 리눅스: psutil 센서. 없으면 None."""
    for cmd in (["osx-cpu-temp"], ["istats", "cpu", "temp", "--value-only"]):
        exe = shutil.which(cmd[0])
        if not exe:
            continue
        try:
            out = subprocess.run([exe] + cmd[1:], capture_output=True, text=True, timeout=3).stdout
            m = re.search(r"[\d.]+", out)
            if m:
                return float(m.group())
        except Exception:
            pass
    try:
        temps = psutil.sensors_temperatures() if hasattr(psutil, "sensors_temperatures") else {}
        for arr in temps.values():
            if arr:
                return float(arr[0].current)
    except Exception:
        pass
    return None


def _all_procs() -> list[Proc]:
    out: list[Proc] = []
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            mi = p.info["memory_info"]
            if mi:
                nm = (p.info["name"] or "?")
                out.append(Proc(pid=p.info["pid"], name=nm[:30], rss=mi.rss, kind=proc_kind(nm)))
        except Exception:
            continue
    out.sort(key=lambda x: x.rss, reverse=True)
    return out


def top_procs(n: int = 6) -> list[Proc]:
    return _all_procs()[:n]


def list_processes(limit: int = 60) -> list[Proc]:
    """RAM 많이 먹는 순 상위 프로세스(④ 프로세스 페이지·kill 대상)."""
    return _all_procs()[:limit]


def kill_pid(pid: int, force: bool = False) -> tuple[bool, str]:
    """프로세스 종료. 기본 SIGTERM, force=True 면 SIGKILL. PID 0·1 은 보호.

    되돌릴 수 없는 동작이다 — 호출부에서 반드시 사용자 확인을 받은 뒤 부른다.
    """
    if pid <= 1:
        return False, "보호된 PID(0·1)는 종료할 수 없습니다"
    try:
        p = psutil.Process(pid)
        name = p.name()
        p.kill() if force else p.terminate()
        return True, f"{name}({pid}) 에 {'SIGKILL' if force else 'SIGTERM'} 보냄"
    except psutil.NoSuchProcess:
        return False, f"{pid} 프로세스가 이미 없음"
    except psutil.AccessDenied:
        return False, f"{pid} 종료 권한 없음(sudo 필요)"
    except Exception as e:  # noqa: BLE001
        return False, f"{pid} 종료 실패: {e}"


def rss_for_pids(pids: list[int]) -> dict[int, int]:
    """pid → RSS(bytes). 죽은 pid 는 뺀다. 세션별 RAM 을 보여줄 때."""
    out: dict[int, int] = {}
    for pid in pids:
        try:
            out[pid] = psutil.Process(pid).memory_info().rss
        except Exception:
            continue
    return out


def prime() -> None:
    """psutil.cpu_percent 는 첫 호출이 0.0 이라 미리 깨워 둔다."""
    psutil.cpu_percent(interval=None)


def read_system() -> SysStat:
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    du = psutil.disk_usage("/")
    try:
        l1, l5, l15 = os.getloadavg()
    except (OSError, AttributeError):
        l1 = l5 = l15 = 0.0
    return SysStat(
        mem_total=vm.total, mem_used=vm.total - vm.available, mem_pct=vm.percent,
        swap_used=sw.used, swap_total=sw.total, swap_pct=sw.percent,
        cpu_pct=psutil.cpu_percent(interval=None), load1=l1, load5=l5, load15=l15,
        ncpu=psutil.cpu_count() or 1,
        disk_used=du.used, disk_total=du.total, disk_pct=du.percent,
        temp_c=cpu_temp(), top=top_procs())
