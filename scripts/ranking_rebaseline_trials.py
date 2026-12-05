"""Run two cold crawls against a reviewed candidate scope; never publish."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import yaml

from airfryer_rankings.models import load_sources
from airfryer_rankings.persistence import atomic_write_json
from airfryer_rankings.recovery import compare_probes
from airfryer_rankings.verticals import get_vertical

# From nonpublishing run 47500345144: retained only sources in the frozen
# catalog that fetched >=70% and supplied at least one verified rated recipe.
# This is an allowlist for this one experiment, not production config.
CANDIDATES = {
    "air_fryer": frozenset(
        """
airfryingfoodie.com tasteofhome.com skinnytaste.com delish.com theyummybowl.com
kelvinskitchen.com spendwithpennies.com wellplated.com thepioneerwoman.com
platedcravings.com kristineskitchenblog.com loveandlemons.com downshiftology.com
natashaskitchen.com pinchofyum.com
""".split()
    ),
    "slow_cooker": frozenset(
        """
tasteofhome.com delish.com spendwithpennies.com wellplated.com skinnytaste.com
thepioneerwoman.com kristineskitchenblog.com kelvinskitchen.com cookingclassy.com
recipetineats.com pinchofyum.com natashaskitchen.com downshiftology.com platedcravings.com
""".split()
    ),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vertical", choices=sorted(CANDIDATES))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.output.resolve()
    if output.is_relative_to(root):
        raise ValueError("trial outputs must be outside the checkout")
    definition = get_vertical(args.vertical, root / "config/source_discovery.yaml")
    scoped = [
        source for source in load_sources(definition.source_config_path) if source.domain in CANDIDATES[args.vertical]
    ]
    if {source.domain for source in scoped} != CANDIDATES[args.vertical]:
        raise ValueError("candidate sources did not match the current configured scope")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    candidate = output / "sources.yaml"
    candidate.write_text(
        yaml.safe_dump({"sources": [asdict(source) for source in scoped]}, sort_keys=False), encoding="utf-8"
    )
    reports = []
    for index in (1, 2):
        path = output / f"probe-{index}.json"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "airfryer_rankings.run",
                "--mode",
                "daily",
                "--recovery-probe",
                "--attempt-report",
                str(path),
                "--state",
                str(definition.state_path),
                "--sources",
                str(candidate),
                "--model-config",
                str(definition.model_config_path),
                "--storage-config",
                str(definition.storage_config_path),
                "--slo-config",
                str(root / "config/slo.yaml"),
            ],
            cwd=definition.root_path,
            env={**os.environ, "PYTHONPATH": str(root / "src")},
            check=True,
        )
        reports.append(json.loads(path.read_text(encoding="utf-8")))
    result = compare_probes(*reports)
    atomic_write_json(output / "comparison.json", result)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
