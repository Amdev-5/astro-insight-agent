#!/usr/bin/env python3
"""Run scripted assessment and export CSV artifacts."""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.astro.eval_harness import EvalRunConfig, run_assessment


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Astro scripted evaluation.")
    parser.add_argument(
        "--scripts",
        default="tests/eval/assessment_queries_2_histories_5_queries.json",
        help="Path to JSON conversation scripts.",
    )
    parser.add_argument(
        "--provider",
        default="gemini",
        help="LLM provider for chat + judge (default: gemini).",
    )
    parser.add_argument(
        "--sleep-seconds",
        type=int,
        default=10,
        help="Delay between queries to respect API rate limits.",
    )
    parser.add_argument(
        "--api-base-url",
        default=None,
        help="Optional live API base URL (for example: http://localhost:8000). "
             "If omitted, runs against the in-process FastAPI app.",
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help="Directory where CSV and markdown artifacts are written.",
    )
    parser.add_argument(
        "--output-prefix",
        default="assessment_eval",
        help="Prefix for output files.",
    )
    return parser.parse_args()


async def _main() -> int:
    args = parse_args()
    scripts_path = Path(args.scripts).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")

    turns_csv = output_dir / f"{args.output_prefix}_turns_{timestamp}.csv"
    summary_csv = output_dir / f"{args.output_prefix}_summary_{timestamp}.csv"
    markdown_report = output_dir / f"{args.output_prefix}_report_{timestamp}.md"

    config = EvalRunConfig(
        scripts_path=scripts_path,
        turns_csv=turns_csv,
        summary_csv=summary_csv,
        markdown_report=markdown_report,
        llm_provider=args.provider,
        sleep_seconds=max(args.sleep_seconds, 0),
        api_base_url=args.api_base_url,
    )

    result = await run_assessment(config)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
