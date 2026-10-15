"""하네스 소스 — 잡 상태·설정·에이전트 타입 파싱."""
import json
from pathlib import Path

from swarmboard import harness


def test_read_harness(tmp_path: Path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({
        "model": "opusplan", "autoMode": "on", "theme": "dark", "switchModelsOnFlag": True,
        "permissions": {"defaultMode": "acceptEdits"},
        "enabledPlugins": {"caveman@x": True, "superpowers@y": True},
        "hooks": {"SessionStart": [], "UserPromptSubmit": []}}))
    h = harness.read_harness(p)
    assert h.model == "opusplan" and h.perm_mode == "acceptEdits" and h.switch_models is True
    assert set(h.plugins) == {"caveman@x", "superpowers@y"}
    assert h.hooks == ["SessionStart", "UserPromptSubmit"]


def test_read_harness_missing_file(tmp_path: Path):
    h = harness.read_harness(tmp_path / "nope.json")
    assert h.model == "-" and h.plugins == [] and h.hooks == []


def test_read_jobs_matches_prefix(tmp_path: Path, monkeypatch):
    jobs = tmp_path / "jobs" / "908aabe6"
    jobs.mkdir(parents=True)
    (jobs / "state.json").write_text(json.dumps({
        "state": "blocked", "tokens": 2317449, "detail": "사용자 확인 대기",
        "inFlight": {"tasks": 1, "queued": 2}}))
    monkeypatch.setattr(harness, "JOBS_DIR", tmp_path / "jobs")
    js = harness.read_jobs({"908aabe6-7d71-full-id": "work-39"})
    assert len(js) == 1
    j = js[0]
    assert j.name == "work-39" and j.state == "blocked" and j.tokens == 2317449
    assert j.inflight == 1 and j.queued == 2 and "대기" in j.detail


def test_available_agents(tmp_path: Path):
    (tmp_path / "a.md").write_text("x")
    (tmp_path / "b.md").write_text("y")
    (tmp_path / "notmd.txt").write_text("z")
    assert harness.available_agents(tmp_path) == ["a", "b"]
