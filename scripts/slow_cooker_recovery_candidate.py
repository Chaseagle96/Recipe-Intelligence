"""Build a disposable Slow Cooker candidate config; never modify production scope."""

import sys
from dataclasses import asdict
from pathlib import Path

import yaml

from airfryer_rankings.models import load_sources

# Each origin yielded no pages in two complete GitHub Actions daily attempts
# (47472222356 and 47478514943), with 402 or 403 access denials. This is not a
# permanent policy decision: keep their historic evidence and archives intact.
DENIED = frozenset(
    """
allrecipes.com eatingwell.com temeculablogs.com therecipecritic.com
lecremedelacrumb.com forktospoon.com diethood.com simplyrecipes.com
rachelcooks.com thestayathomechef.com dinneratthezoo.com
therealfooddietitians.com foodandwine.com melskitchencafe.com budgetbytes.com
iheartnaptime.net seriouseats.com eatingbirdfood.com twopeasandtheirpod.com
wholesomeyum.com ambitiouskitchen.com
""".split()
)


def build_candidate(path: Path) -> dict:
    # Keep discovered sources that are not explicitly suspended, and preserve all
    # matching rules, selectors, input URLs and throttles in the effective config.
    return {"sources": [asdict(source) for source in load_sources(path) if source.domain not in DENIED]}


if __name__ == "__main__":
    target = Path(sys.argv[1])
    source = Path("config/verticals/slow_cooker/sources.yaml")
    target.write_text(yaml.safe_dump(build_candidate(source), sort_keys=False), encoding="utf-8")
