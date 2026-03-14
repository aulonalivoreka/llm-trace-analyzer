from __future__ import annotations

from typing import Any

from .models import Span, TraceGraph


def _to_ms(value: int | float, unit: str | None = None) -> float:
    if unit == "ns":
        return float(value) / 1_000_000
    if unit == "us":
        return float(value) / 1_000
    if unit == "ms" or unit is None:
        return float(value)
    if unit == "s":
        return float(value) * 1000
    return float(value)


def _normalize_span(raw: dict[str, Any], default_trace_id: str | None = None) -> Span:
    trace_id = str(raw.get("traceId") or raw.get("trace_id") or default_trace_id or "unknown-trace")
    span_id = str(raw.get("spanId") or raw.get("span_id"))
    parent_span_id = raw.get("parentSpanId") or raw.get("parent_span_id")
    if parent_span_id:
        parent_span_id = str(parent_span_id)

    service = (
        raw.get("service")
        or raw.get("resource", {}).get("service.name")
        or raw.get("resource", {}).get("attributes", {}).get("service.name")
        or raw.get("attributes", {}).get("service.name")
        or "unknown-service"
    )

    name = str(raw.get("name") or "unnamed-span")

    start = raw.get("startMs")
    end = raw.get("endMs")

    if start is None:
        start = raw.get("start_time_ms")
    if end is None:
        end = raw.get("end_time_ms")

    if start is None and raw.get("startTimeUnixNano") is not None:
        start = _to_ms(raw["startTimeUnixNano"], "ns")
    if end is None and raw.get("endTimeUnixNano") is not None:
        end = _to_ms(raw["endTimeUnixNano"], "ns")

    if start is None or end is None:
        duration = raw.get("durationMs") or raw.get("duration_ms") or 0
        start = float(raw.get("timestampMs") or raw.get("timestamp_ms") or 0)
        end = start + float(duration)

    status = raw.get("status", {})
    status_code = status.get("code") if isinstance(status, dict) else raw.get("status_code", "OK")
    status_code = str(status_code or "OK")

    attributes = raw.get("attributes") or {}
    if isinstance(attributes, list):
        attrs = {}
        for item in attributes:
            if isinstance(item, dict) and "key" in item:
                attrs[item["key"]] = item.get("value")
        attributes = attrs

    if isinstance(raw.get("httpStatusCode"), int):
        attributes["http.status_code"] = raw["httpStatusCode"]

    return Span(
        span_id=span_id,
        trace_id=trace_id,
        parent_span_id=parent_span_id,
        name=name,
        service=str(service),
        start_ms=float(start),
        end_ms=float(end),
        status_code=status_code,
        attributes=attributes,
    )


def parse_trace_payload(payload: dict[str, Any]) -> TraceGraph:
    """Parse a JSON payload into an internal TraceGraph.

    Supports:
    - {"traceId": "...", "spans": [...]}
    - OTLP-like shape with resourceSpans/scopeSpans/spans
    - Plain list under payload["spans"] with flexible fields
    """
    spans_raw: list[dict[str, Any]] = []
    trace_id = str(payload.get("traceId") or payload.get("trace_id") or "unknown-trace")

    if isinstance(payload.get("spans"), list):
        spans_raw.extend(x for x in payload["spans"] if isinstance(x, dict))

    resource_spans = payload.get("resourceSpans") or payload.get("resource_spans")
    if isinstance(resource_spans, list):
        for rs in resource_spans:
            resource_attrs = {}
            resource = rs.get("resource") if isinstance(rs, dict) else {}
            attrs = resource.get("attributes", []) if isinstance(resource, dict) else []
            if isinstance(attrs, list):
                for attr in attrs:
                    key = attr.get("key") if isinstance(attr, dict) else None
                    val = attr.get("value") if isinstance(attr, dict) else None
                    if key and isinstance(val, dict):
                        resource_attrs[key] = (
                            val.get("stringValue")
                            or val.get("intValue")
                            or val.get("doubleValue")
                            or val.get("boolValue")
                        )

            scope_spans = rs.get("scopeSpans") or rs.get("instrumentationLibrarySpans") or []
            for ss in scope_spans:
                for sp in ss.get("spans", []):
                    if not isinstance(sp, dict):
                        continue
                    enriched = dict(sp)
                    enriched["resource"] = {"attributes": resource_attrs}
                    spans_raw.append(enriched)

    spans = {}
    children: dict[str, list[str]] = {}
    for raw in spans_raw:
        span = _normalize_span(raw, default_trace_id=trace_id)
        spans[span.span_id] = span

    if spans and trace_id == "unknown-trace":
        trace_id = next(iter(spans.values())).trace_id

    for span in spans.values():
        if span.parent_span_id:
            children.setdefault(span.parent_span_id, []).append(span.span_id)

    return TraceGraph(trace_id=trace_id, spans=spans, children=children)
