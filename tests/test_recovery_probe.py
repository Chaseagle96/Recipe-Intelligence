from copy import deepcopy

from airfryer_rankings.recovery import compare_probes, prepare_probe_state


def report(hour: int) -> dict:
    return {
        "probe_version": 1,
        "scope_hash": "a" * 64,
        "run_at": f"2026-12-05T{hour:02}:00:00+00:00",
        "finished_at": f"2026-12-05T{hour:02}:45:00+00:00",
        "model_version": 5,
        "model_semver": "5.2.0",
        "cold_quality_gate_passed": True,
        "pages_not_modified": 0,
        "ranked_count": 240,
        "ranked_sources": {f"source{i}": 30 for i in range(8)},
        "top50": [f"recipe{i}" for i in range(50)],
    }


def test_cold_seed_drops_recipe_payload_and_revalidation() -> None:
    state = {
        "url_catalog": {"url": {"source": "site", "etag": "x", "last_modified": "date"}},
        "recipes": {"old": {"evidence": "old"}},
        "rank_history": [{"top50": ["old"]}],
    }
    prepare_probe_state(state)
    assert state == {"url_catalog": {"url": {"source": "site"}}, "recipes": {}, "rank_history": []}


def test_stable_probes_pass_but_cannot_publish() -> None:
    result = compare_probes(report(10), report(11))
    assert result["passed"]
    assert result["publishes"] is False
    assert result["top50_overlap"] == 1


def test_same_attempt_cannot_be_used_twice() -> None:
    first = report(10)
    result = compare_probes(first, deepcopy(first))
    assert not result["passed"]
    assert any("separate" in failure for failure in result["failures"])


def test_scope_health_diversity_and_stability_all_matter() -> None:
    for update in (
        {"scope_hash": "b" * 64},
        {"cold_quality_gate_passed": False},
        {"pages_not_modified": 1},
        {"ranked_sources": {"one": 240}},
        {"ranked_count": 400, "ranked_sources": {f"source{i}": 50 for i in range(8)}},
        {"top50": ["duplicates"] * 50},
        {"top50": [f"distinct{i}" for i in range(50)]},
        {"model_semver": "5.3.0"},
    ):
        result = compare_probes(report(10), {**report(11), **update})
        assert not result["passed"], update
