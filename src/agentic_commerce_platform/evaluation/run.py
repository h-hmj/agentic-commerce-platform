"""Command-line entry point for the offline evaluation harness."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from agentic_commerce_platform.evaluation.report import render_markdown
from agentic_commerce_platform.evaluation.runner import EvaluationRunner
from agentic_commerce_platform.settings import Settings


def main() -> int:
    """Run evaluation and print JSON or Markdown."""
    parser = argparse.ArgumentParser(description="Run offline Agent evaluation")
    parser.add_argument(
        "--dataset",
        default=None,
        help="Optional evaluation JSON path; defaults to EVALUATION_DATASET_PATH.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Output format; default json.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional output file; prints to stdout when omitted.",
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
    if args.format == "markdown":
        rendered = render_markdown(summary)
    else:
        rendered = json.dumps(
            summary.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        )
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0 if summary.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
