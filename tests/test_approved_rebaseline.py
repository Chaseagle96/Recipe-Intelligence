from __future__ import annotations

import json
from pathlib import Path

import pytest

from airfryer_rankings.core import select_refresh_targets
from airfryer_rankings.models import load_sources
from airfryer_rankings.recovery import pending_plan, prepare_probe_state, review_fresh_ranking, scope_fingerprint
from airfryer_rankings.storage import load_state

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/verticals/slow_cooker"
VERTICAL = ROOT / "verticals/slow_cooker"
PLAN = CONFIG / "ranking_rebaseline.json"
LEADERBOARD = VERTICAL / "output/leaderboard.csv"


def test_initial_scope_and_progression(tmp_path: Path) -> None:
    initial = json.loads(PLAN.read_text())
    state = load_state(VERTICAL / "data/state.json")
    if state.get("ranking_rebaseline_id") == initial["id"]:
        assert pending_plan(PLAN, state, LEADERBOARD, "hourly", False) is None
        return
    plan = pending_plan(PLAN, state, LEADERBOARD, "daily", False)
    assert plan == initial
    assert plan is not None
    sources = load_sources(CONFIG / "sources.yaml")
    assert len(sources) == 14
    assert all(source.origin == "manual" for source in sources)
    prepare_probe_state(state)
    targets = select_refresh_targets(state, sources, "daily")
    assert len(targets) == 1372
    assert scope_fingerprint(sources, targets) == plan["probe"]["scope_hash"]
    with pytest.raises(ValueError, match="uncapped daily"):
        pending_plan(PLAN, state, LEADERBOARD, "hourly", False)
    with pytest.raises(ValueError, match="uncapped daily"):
        pending_plan(PLAN, state, LEADERBOARD, "daily", True)
    with pytest.raises(ValueError, match="changed"):
        pending_plan(PLAN, state, tmp_path / "missing.csv", "daily", False)
    state["ranking_rebaseline_id"] = plan["id"]
    assert pending_plan(PLAN, state, LEADERBOARD, "hourly", False) is None


@pytest.mark.parametrize(
    ("gate", "cached", "mixed", "passed"),
    [
        (True, 0, False, True),
        (False, 0, False, False),
        (True, 1, False, False),
        (True, 0, True, False),
    ],
)
def test_transition_requires_matching_fresh_evidence(gate, cached, mixed, passed):
    plan = json.loads(PLAN.read_text())
    trial = plan["probe"]
    pubs = [source for source, count in trial["ranked_sources"].items() for _ in range(count)]
    top = trial["top50"] if not mixed else [f"unrelated-{i}" for i in range(50)]
    ranked = [{"recipe_id": top[i] if i < 50 else str(i), "source": pub} for i, pub in enumerate(pubs)]
    result = review_fresh_ranking(
        plan,
        observed_scope=trial["scope_hash"],
        model_version=5,
        model_semver="5.2.0",
        started="2026-12-05T14:00:00+00:00",
        finished="2026-12-05T14:15:00+00:00",
        ranked=ranked,
        gate={"passed": gate},
        pages_not_modified=cached,
    )
    assert result["passed"] is passed
