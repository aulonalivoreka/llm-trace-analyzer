from __future__ import annotations

from collections import defaultdict
from statistics import median

from .models import Anomaly, Span, TraceGraph


def detect_anomalies(graph: TraceGraph) -> list[Anomaly]:
    anomalies: list[Anomaly] = []
    spans = list(graph.spans.values())
    if not spans:
        return anomalies

    # ── 1. Latency spikes ─────────────────────────────────────────────────────
    latencies = [s.latency_ms for s in spans]
    med = median(latencies)
    latency_threshold = max(med * 3, 500.0)

    for span in spans:
        if span.latency_ms > latency_threshold:
            anomalies.append(
                Anomaly(
                    kind="latency_spike",
                    severity="high" if span.latency_ms > latency_threshold * 2 else "medium",
                    span_id=span.span_id,
                    service=span.service,
                    message=(
                        f"Latency spike on {span.service}/{span.name}: "
                        f"{span.latency_ms:.1f}ms (threshold {latency_threshold:.1f}ms)"
                    ),
                    details={"latency_ms": span.latency_ms, "threshold_ms": latency_threshold},
                )
            )

    # ── 2. Error spans ─────────────────────────────────────────────────────────
    for span in spans:
        if span.is_error:
            anomalies.append(
                Anomaly(
                    kind="error_span",
                    severity="high",
                    span_id=span.span_id,
                    service=span.service,
                    message=f"Error span detected in {span.service}/{span.name}",
                    details={"status_code": span.status_code, "attributes": span.attributes},
                )
            )

    # ── 3. Broken parent chains ────────────────────────────────────────────────
    span_ids = set(graph.spans.keys())
    for span in spans:
        if span.parent_span_id and span.parent_span_id not in span_ids:
            anomalies.append(
                Anomaly(
                    kind="broken_chain",
                    severity="medium",
                    span_id=span.span_id,
                    service=span.service,
                    message=(
                        f"Broken parent chain: parent {span.parent_span_id} "
                        f"missing for span {span.span_id} ({span.service}/{span.name})"
                    ),
                    details={"parent_span_id": span.parent_span_id},
                )
            )

    # ── 4. Error propagation through a single parent ───────────────────────────
    child_errors_by_parent: dict[str, int] = defaultdict(int)
    for parent_id, child_ids in graph.children.items():
        for cid in child_ids:
            child = graph.spans.get(cid)
            if child and child.is_error:
                child_errors_by_parent[parent_id] += 1

    for parent_id, err_count in child_errors_by_parent.items():
        parent = graph.spans.get(parent_id)
        if not parent:
            continue
        if err_count >= 2:
            anomalies.append(
                Anomaly(
                    kind="error_propagation",
                    severity="high",
                    span_id=parent_id,
                    service=parent.service,
                    message=(
                        f"Error propagation from {parent.service}/{parent.name} "
                        f"to {err_count} child span(s)"
                    ),
                    details={"error_children": err_count},
                )
            )

    # ── 5. High error rate per service ─────────────────────────────────────────
    service_totals: dict[str, int] = defaultdict(int)
    service_errors: dict[str, int] = defaultdict(int)
    for span in spans:
        service_totals[span.service] += 1
        if span.is_error:
            service_errors[span.service] += 1

    for svc, total in service_totals.items():
        errors = service_errors.get(svc, 0)
        if total >= 2 and errors / total >= 0.5:
            anomalies.append(
                Anomaly(
                    kind="high_error_rate",
                    severity="high",
                    span_id=None,
                    service=svc,
                    message=(
                        f"High error rate in {svc}: "
                        f"{errors}/{total} spans failed ({100 * errors // total}%)"
                    ),
                    details={"error_spans": errors, "total_spans": total},
                )
            )

    # ── 6. Cascade failure (≥3 services in a call chain all in error) ──────────
    def _ancestors(span_id: str) -> list[Span]:
        chain: list[Span] = []
        visited: set[str] = set()
        cur = graph.spans.get(span_id)
        while cur and cur.span_id not in visited:
            visited.add(cur.span_id)
            chain.append(cur)
            if not cur.parent_span_id:
                break
            cur = graph.spans.get(cur.parent_span_id)
        return chain

    cascade_reported: set[str] = set()
    for span in spans:
        if not span.is_error:
            continue
        chain = _ancestors(span.span_id)
        error_chain = [s for s in chain if s.is_error]
        error_svcs = list(dict.fromkeys(s.service for s in error_chain))  # preserve order, dedupe
        if len(error_svcs) >= 3:
            key = "->".join(error_svcs)
            if key not in cascade_reported:
                cascade_reported.add(key)
                anomalies.append(
                    Anomaly(
                        kind="cascade_failure",
                        severity="critical",
                        span_id=chain[-1].span_id,  # root of the chain
                        service=error_svcs[-1],
                        message=(
                            f"Cascade failure across {len(error_svcs)} services: "
                            f"{' → '.join(error_svcs)}"
                        ),
                        details={"service_chain": error_svcs},
                    )
                )

    # ── 7. Slow root span ──────────────────────────────────────────────────────
    root_spans = [s for s in spans if not s.parent_span_id or s.parent_span_id not in span_ids]
    for root in root_spans:
        if root.latency_ms > 2000:
            anomalies.append(
                Anomaly(
                    kind="slow_root_span",
                    severity="medium",
                    span_id=root.span_id,
                    service=root.service,
                    message=(
                        f"Root span {root.service}/{root.name} took {root.latency_ms:.1f}ms "
                        f"— overall request is slow"
                    ),
                    details={"latency_ms": root.latency_ms},
                )
            )

    return anomalies
