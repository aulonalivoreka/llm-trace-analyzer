from __future__ import annotations

from .anomaly import detect_anomalies
from .models import AnalysisResult
from .parser import parse_trace_payload
from .rca import generate_rca


async def analyze_trace_payload(payload: dict) -> AnalysisResult:
    graph = parse_trace_payload(payload)
    anomalies = detect_anomalies(graph)
    report = await generate_rca(graph, anomalies)

    services = sorted({span.service for span in graph.spans.values()})
    return AnalysisResult(
        trace_id=graph.trace_id,
        total_spans=len(graph.spans),
        services=services,
        anomalies=anomalies,
        rca_report=report,
    )
