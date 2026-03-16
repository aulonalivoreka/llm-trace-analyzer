from __future__ import annotations

import json
import os
from collections import Counter

import httpx

from .models import Anomaly, TraceGraph


def _build_structured_context(graph: TraceGraph, anomalies: list[Anomaly]) -> dict:
    top_services = Counter([s.service for s in graph.spans.values()]).most_common()
    return {
        "trace_id": graph.trace_id,
        "span_count": len(graph.spans),
        "service_footprint": [{"service": s, "span_count": c} for s, c in top_services],
        "anomalies": [
            {
                "kind": a.kind,
                "severity": a.severity,
                "service": a.service,
                "span_id": a.span_id,
                "message": a.message,
                "details": a.details,
            }
            for a in anomalies
        ],
    }


def _fallback_rca(context: dict) -> str:
    anomalies = context["anomalies"]
    if not anomalies:
        return (
            "No major anomaly detected in the trace. All observed spans completed without clear error or "
            "significant latency deviation."
        )

    high = [a for a in anomalies if a["severity"] == "high"]
    first = high[0] if high else anomalies[0]
    service = first.get("service") or "unknown-service"

    error_services = sorted({a.get("service") for a in anomalies if a["kind"] in {"error_span", "error_propagation"} and a.get("service")})
    latency_services = sorted({a.get("service") for a in anomalies if a["kind"] == "latency_spike" and a.get("service")})

    lines = [
        f"Trace {context['trace_id']} shows {len(anomalies)} anomaly signals.",
        f"Primary impact appears in service '{service}'.",
    ]

    if error_services:
        lines.append(f"Error path includes: {', '.join(error_services)}.")
    if latency_services:
        lines.append(f"Latency spikes observed in: {', '.join(latency_services)}.")

    lines.extend(
        [
            "Most likely root cause is a downstream failure that propagated upstream.",
            "Suggested fixes: add timeout+retry budget tuning, validate dependency health, and protect critical calls with circuit breakers.",
        ]
    )
    return "\n".join(lines)


async def generate_rca(graph: TraceGraph, anomalies: list[Anomaly]) -> str:
    context = _build_structured_context(graph, anomalies)

    api_base = os.getenv("LLM_API_BASE")
    api_key = os.getenv("LLM_API_KEY")
    model = os.getenv("LLM_MODEL", "gpt-4.1-mini")

    if not api_base or not api_key:
        return _fallback_rca(context)

    prompt = (
        "You are an SRE expert. Produce a concise root cause analysis in plain English. "
        "Include: what broke, where it broke, why it likely happened, and 3 concrete remediation steps.\n\n"
        f"Incident context:\n{json.dumps(context, indent=2)}"
    )

    headers = {"Authorization": f"Bearer {api_key}"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a senior reliability engineer."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(f"{api_base.rstrip('/')}/chat/completions", headers=headers, json=payload)
            res.raise_for_status()
            data = res.json()
            return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return _fallback_rca(context)
