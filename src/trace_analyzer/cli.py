from __future__ import annotations

import argparse
import asyncio
import json

from .service import analyze_trace_payload


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze a trace JSON and generate RCA")
    parser.add_argument("input", help="Path to JSON trace file")
    return parser.parse_args()


async def _run(path: str) -> None:
    with open(path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    result = await analyze_trace_payload(payload)

    print(f"Trace ID: {result.trace_id}")
    print(f"Total spans: {result.total_spans}")
    print(f"Services: {', '.join(result.services)}")
    print("\nAnomalies:")
    if not result.anomalies:
        print("- none")
    for a in result.anomalies:
        print(f"- [{a.severity}] {a.kind} @ {a.service or 'n/a'}: {a.message}")

    print("\nRCA Report:\n")
    print(result.rca_report)


def main() -> None:
    args = _parse_args()
    asyncio.run(_run(args.input))


if __name__ == "__main__":
    main()
