from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Span:
    span_id: str
    trace_id: str
    parent_span_id: str | None
    name: str
    service: str
    start_ms: float
    end_ms: float
    status_code: str
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def latency_ms(self) -> float:
        return max(0.0, self.end_ms - self.start_ms)

    @property
    def is_error(self) -> bool:
        code = (self.status_code or "").upper()
        http_code = self.attributes.get("http.status_code")
        if code in {"ERROR", "STATUS_CODE_ERROR"}:
            return True
        if isinstance(http_code, int) and http_code >= 500:
            return True
        return False


@dataclass
class TraceGraph:
    trace_id: str
    spans: dict[str, Span]
    children: dict[str, list[str]]


@dataclass
class Anomaly:
    kind: str
    severity: str
    span_id: str | None
    service: str | None
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class AnalysisResult:
    trace_id: str
    total_spans: int
    services: list[str]
    anomalies: list[Anomaly]
    rca_report: str
