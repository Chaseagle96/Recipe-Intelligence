"""Read-only candidate rebaseline checks; not an authority certificate."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import SourceConfig

MIN_RECIPES = 100
MIN_RANKED_SOURCES = 8
MIN_TOP50_OVERLAP = 0.70
MIN_RECIPROCAL_RETENTION = 0.80
MAX_SOURCE_SHARE = 0.55


def scope_fingerprint(sources: list[SourceConfig], targets: list[dict]) -> str:
    payload = {
        "source_config": [asdict(s) for s in sorted(sources, key=lambda s: s.domain)],
        "targets": sorted((str(x["source"]), str(x["url"])) for x in targets),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def prepare_probe_state(state: dict) -> None:
    """Keep discovery inputs, not historical recipes or HTTP revalidation state."""
    state["recipes"] = {}
    state["rank_history"] = []
    for entry in state.get("url_catalog", {}).values():
        entry.pop("etag", None)
        entry.pop("last_modified", None)


def compare_probes(first: dict, second: dict) -> dict:
    failures: list[str] = []
    tops: list[set[str]] = []
    sizes = []
    identity: list[tuple[Any, Any, Any]] = []
    times = []
    for index, probe in enumerate((first, second), 1):
        try:
            if probe["probe_version"] != 1:
                raise ValueError("unsupported probe version")
            scope_hash = probe["scope_hash"]
            if not isinstance(scope_hash, str) or len(scope_hash) != 64 or int(scope_hash, 16) < 0:
                raise ValueError("invalid scope")
            started, ended = (datetime.fromisoformat(probe[k]) for k in ("run_at", "finished_at"))
            if started.tzinfo is None or ended.tzinfo is None or ended <= started:
                raise ValueError("invalid probe times")
            identity.append((scope_hash, probe["model_version"], probe["model_semver"]))
            times.append((started, ended))
            if probe["cold_quality_gate_passed"] is not True or probe["pages_not_modified"] != 0:
                failures.append(f"Probe {index} failed the ordinary coverage or evidence checks")
            count = probe["ranked_count"]
            sources = probe["ranked_sources"]
            top = probe["top50"]
            if (
                type(count) is not int
                or not isinstance(sources, dict)
                or not all(type(n) is int and n > 0 for n in sources.values())
                or sum(sources.values()) != count
                or not isinstance(top, list)
                or not all(isinstance(item, str) and item for item in top)
            ):
                raise ValueError("invalid ranking metrics")
            sizes.append(count)
            tops.append(set(top))
            if count < MIN_RECIPES or len(top) != 50 or len(tops[-1]) != 50:
                failures.append(f"Probe {index} did not produce a substantial unique ranking")
            if len(sources) < MIN_RANKED_SOURCES or max(sources.values(), default=0) > MAX_SOURCE_SHARE * count:
                failures.append(f"Probe {index} is too concentrated in too few publishers")
        except (KeyError, TypeError, ValueError, OverflowError):
            failures.append(f"Probe {index} is invalid")
    if len(identity) != 2 or identity[0] != identity[1]:
        failures.append("Probes did not use the same source catalog and ranking model")
    if len(times) != 2 or times[0][1] > times[1][0]:
        failures.append("Probes were not separate sequential crawls")
    overlap = len(tops[0] & tops[1]) / 50 if len(tops) == 2 else 0.0
    retention = min(sizes) / max(sizes) if len(sizes) == 2 and max(sizes) > 0 else 0.0
    if overlap < MIN_TOP50_OVERLAP:
        failures.append("Top-50 overlap between cold crawls is below 70%")
    if retention < MIN_RECIPROCAL_RETENTION:
        failures.append("Ranked size stability between cold crawls is below 80%")
    return {
        "passed": not failures,
        "probes_ranked": sizes,
        "top50_overlap": overlap,
        "reciprocal_retention": retention,
        "failures": failures,
        "publishes": False,
    }


def pending_plan(plan_path: Path, state: dict, leaderboard: Path, mode: str, capped: bool) -> dict | None:
    """Bind a single transition to the previous serving snapshot and canonical daily entry point."""
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["id"] == state.get("ranking_rebaseline_id"):
        return None
    if mode != "daily" or capped:
        raise ValueError("Pending Slow Cooker baseline requires an uncapped daily refresh")
    if (
        not leaderboard.is_file()
        or hashlib.sha256(leaderboard.read_bytes()).hexdigest() != plan["previous_leaderboard_sha256"]
    ):
        raise ValueError("Serving leaderboard changed since baseline approval")
    return plan


def review_fresh_ranking(
    plan: dict,
    *,
    observed_scope: str,
    model_version: int,
    model_semver: str,
    started: str,
    finished: str,
    ranked: list[dict],
    gate: dict,
    pages_not_modified: int,
) -> dict:
    trial = plan["probe"]
    current = {
        "probe_version": 1,
        "scope_hash": observed_scope,
        "model_version": model_version,
        "model_semver": model_semver,
        "run_at": started,
        "finished_at": finished,
        "cold_quality_gate_passed": gate["passed"],
        "pages_not_modified": pages_not_modified,
        "ranked_count": len(ranked),
        "ranked_sources": dict(Counter(str(row["source"]) for row in ranked)),
        "top50": [row["recipe_id"] for row in ranked[:50]],
    }
    comparison = compare_probes(trial, current)
    return {
        "id": plan["id"],
        "reference": plan["trial_url"],
        "artifact_sha256": plan["trial_artifact_sha256"],
        "previous_snapshot_commit": plan["previous_snapshot_commit"],
        "scope_sha256": observed_scope,
        "top50_overlap": comparison["top50_overlap"],
        "reciprocal_retention": comparison["reciprocal_retention"],
        "failures": comparison["failures"],
        "passed": comparison["passed"],
    }
