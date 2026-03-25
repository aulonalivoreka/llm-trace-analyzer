from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import pytest

from trace_analyzer.anomaly import detect_anomalies
from trace_analyzer.parser import parse_trace_payload
from trace_analyzer.rca import generate_rca
from trace_analyzer.service import analyze_trace_payload
from trace_analyzer.simulator import build_sample_trace


# ── Helpers ────────────────────────────────────────────────────────────────────

def run(coro):
    return asyncio.run(coro)


# ── Parser ────────────────────────────────────────────────────────────────────

def test_parser_basic():
    payload = build_sample_trace()
    graph = parse_trace_payload(payload)
    assert graph.trace_id == "trace-sim-001"
    assert len(graph.spans) == 5


def test_parser_parent_child_links():
    payload = build_sample_trace()
    graph = parse_trace_payload(payload)
    # span 2 is a child of span 1
    assert "2" in graph.children.get("1", [])


def test_parser_otlp_resource_spans():
    """Parser should ingest the OTLP resourceSpans format correctly."""
    otlp_payload = {
        "resourceSpans": [
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "svc-a"}}]},
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": "abc",
                                "spanId": "s1",
                                "name": "op-a",
                                "startTimeUnixNano": 1_000_000_000,
                                "endTimeUnixNano": 1_500_000_000,
                                "status": {"code": "STATUS_CODE_OK"},
                                "attributes": [],
                            }
                        ]
                    }
                ],
            }
        ]
    }
    graph = parse_trace_payload(otlp_payload)
    assert len(graph.spans) == 1
    span = next(iter(graph.spans.values()))
    assert span.service == "svc-a"
    assert abs(span.latency_ms - 500.0) < 1


def test_parser_sample_file():
    sample = Path(__file__).parent.parent / "examples" / "sample_trace.json"
    with open(sample) as f:
        payload = json.load(f)
    graph = parse_trace_payload(payload)
    assert graph.trace_id == "trace-example-001"
    assert len(graph.spans) == 3


# ── Anomaly detection ─────────────────────────────────────────────────────────

def test_anomaly_baseline_sim_trace():
    payload = build_sample_trace()
    graph = parse_trace_payload(payload)
    anomalies = detect_anomalies(graph)
    kinds = {a.kind for a in anomalies}
    assert "error_span" in kinds
    assert "latency_spike" in kinds
    assert "broken_chain" in kinds


def test_anomaly_no_spans():
    graph = parse_trace_payload({"traceId": "empty", "spans": []})
    assert detect_anomalies(graph) == []


def test_anomaly_cascade_failure():
    payload = {
        "traceId": "t-cascade",
        "spans": [
            {"spanId": "1", "name": "root",  "service": "gw",  "startMs": 0, "endMs": 600, "status": {"code": "ERROR"}},
            {"spanId": "2", "parentSpanId": "1", "name": "mid",  "service": "svc-b", "startMs": 10, "endMs": 580, "status": {"code": "ERROR"}},
            {"spanId": "3", "parentSpanId": "2", "name": "leaf", "service": "svc-c", "startMs": 20, "endMs": 560, "status": {"code": "ERROR"}},
        ],
    }
    graph = parse_trace_payload(payload)
    anomalies = detect_anomalies(graph)
    kinds = {a.kind for a in anomalies}
    assert "cascade_failure" in kinds
    cascade = next(a for a in anomalies if a.kind == "cascade_failure")
    assert cascade.severity == "critical"
    assert len(cascade.details["service_chain"]) == 3


def test_anomaly_high_error_rate():
    payload = {
        "traceId": "t-err-rate",
        "spans": [
            {"spanId": "1", "name": "a", "service": "flaky-svc", "startMs": 0, "endMs": 50, "status": {"code": "ERROR"}},
            {"spanId": "2", "name": "b", "service": "flaky-svc", "startMs": 0, "endMs": 60, "status": {"code": "ERROR"}},
            {"spanId": "3", "name": "c", "service": "flaky-svc", "startMs": 0, "endMs": 40, "status": {"code": "OK"}},
        ],
    }
    graph = parse_trace_payload(payload)
    anomalies = detect_anomalies(graph)
    kinds = {a.kind for a in anomalies}
    assert "high_error_rate" in kinds


def test_anomaly_slow_root_span():
    payload = {
        "traceId": "t-slow",
        "spans": [
            {"spanId": "1", "name": "root", "service": "api", "startMs": 0, "endMs": 3500, "status": {"code": "OK"}},
        ],
    }
    graph = parse_trace_payload(payload)
    anomalies = detect_anomalies(graph)
    kinds = {a.kind for a in anomalies}
    assert "slow_root_span" in kinds


# ── RCA (fallback) ────────────────────────────────────────────────────────────

def test_rca_fallback_with_anomalies():
    payload = build_sample_trace()
    graph = parse_trace_payload(payload)
    anomalies = detect_anomalies(graph)
    report = run(generate_rca(graph, anomalies))
    assert isinstance(report, str)
    assert len(report) > 20


def test_rca_fallback_clean_trace():
    payload = {
        "traceId": "t-clean",
        "spans": [
            {"spanId": "1", "name": "op", "service": "svc", "startMs": 0, "endMs": 10, "status": {"code": "OK"}},
        ],
    }
    graph = parse_trace_payload(payload)
    anomalies = detect_anomalies(graph)
    report = run(generate_rca(graph, anomalies))
    assert "No major anomaly" in report


# ── Service layer ─────────────────────────────────────────────────────────────

def test_service_analyze_trace():
    result = run(analyze_trace_payload(build_sample_trace()))
    assert result.trace_id == "trace-sim-001"
    assert result.total_spans == 5
    assert len(result.services) >= 3
    assert result.rca_report


def test_service_analyze_otlp_shape():
    otlp = {
        "resourceSpans": [
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "orders"}}]},
                "scopeSpans": [{"spans": [
                    {"traceId": "xyz", "spanId": "s1", "name": "getOrder",
                     "startTimeUnixNano": 0, "endTimeUnixNano": 200_000_000,
                     "status": {"code": "STATUS_CODE_ERROR"}, "attributes": []},
                ]}],
            }
        ]
    }
    result = run(analyze_trace_payload(otlp))
    assert result.total_spans == 1
    assert any(a.kind == "error_span" for a in result.anomalies)

