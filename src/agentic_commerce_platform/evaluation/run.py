"""Command-line entry point for the offline evaluation harness."""

from __future__ import annotations

import argparse
import json

from agentic_commerce_platform.evaluation.runner import EvaluationRunner
from agentic_commerce_platform.settings import Settings


def main() -> int:
    """Run evaluation and print a serializable JSON summary."""
    parser = argparse.ArgumentParser(description="Run offline Agent evaluation")
    parser.add_argument(
        "--dataset",
        default=None,
        help="Optional evaluation JSON path; defaults to EVALUATION_DATASET_PATH.",
    )
    args = parser.parse_args()
    settings = Settings(
        _env_file=None,
        app_env="test",
        log_level="ERROR",
        llm_provider="mock",
        use_real_adapters=False,
        redis_enabled=False,
        security_check_enabled=True,
        prompt_risk_mode="block",
        evaluation_enabled=True,
    )
    summary = EvaluationRunner(
        dataset_path=args.dataset,
        settings=settings,
    ).run()
    print(json.dumps(summary.model_dump(mode="json"), ensure_ascii=False, indent=2))
    return 0 if summary.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
