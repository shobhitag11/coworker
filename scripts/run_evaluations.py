"""Run the capability evaluation harness against the configured model provider.

Usage:
    python scripts/run_evaluations.py [--dataset tests/evaluations/datasets/data-request-management.yaml]
                                      [--output var/evaluations/report.json]

Uses COWORKER_MODEL_PROVIDER (scripted by default). Exit code 1 when any
threshold in the dataset is not met.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from coworker_core.settings import get_settings  # noqa: E402
from coworker_model_gateway import build_gateway  # noqa: E402
from tests.evaluations.harness import run  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path,
                        default=ROOT / "tests" / "evaluations" / "datasets" / "data-request-management.yaml")
    parser.add_argument("--output", type=Path, default=ROOT / "var" / "evaluations" / "report.json")
    args = parser.parse_args()
    report, thresholds = run(args.dataset, build_gateway(get_settings()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(asdict(report), indent=2, default=str), encoding="utf-8")
    print(f"dataset={report.dataset} provider={report.provider}")
    for name, value in sorted(report.scores.items()):
        threshold = thresholds.get(name)
        print(f"  {name:32s} {value:6.2f}" + (f"  (threshold {threshold})" if threshold is not None else ""))
    for failure in report.failures:
        print(f"  FAILURE: {failure}")
    ok = report.passed(thresholds)
    print("RESULT:", "PASS" if ok else "FAIL", f"- report written to {args.output}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
