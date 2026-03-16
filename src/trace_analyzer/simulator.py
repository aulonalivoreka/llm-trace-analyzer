from __future__ import annotations


def build_sample_trace() -> dict:
    """Synthetic trace with realistic latency + error propagation."""
    return {
        "traceId": "trace-sim-001",
        "spans": [
            {
                "spanId": "1",
                "name": "POST /checkout",
                "service": "api-gateway",
                "startMs": 0,
                "endMs": 1200,
                "status": {"code": "ERROR"},
                "attributes": {"http.status_code": 500},
            },
            {
                "spanId": "2",
                "parentSpanId": "1",
                "name": "reserve_inventory",
                "service": "inventory-service",
                "startMs": 50,
                "endMs": 230,
                "status": {"code": "ERROR"},
                "attributes": {"db.system": "postgres", "error.type": "timeout"},
            },
            {
                "spanId": "3",
                "parentSpanId": "2",
                "name": "SELECT stock",
                "service": "inventory-db",
                "startMs": 60,
                "endMs": 210,
                "status": {"code": "ERROR"},
                "attributes": {"db.statement": "SELECT ...", "error.type": "lock_wait_timeout"},
            },
            {
                "spanId": "4",
                "parentSpanId": "1",
                "name": "charge_payment",
                "service": "payment-service",
                "startMs": 80,
                "endMs": 300,
                "status": {"code": "OK"},
            },
            {
                "spanId": "5",
                "parentSpanId": "missing-parent",
                "name": "notify_user",
                "service": "notification-service",
                "startMs": 100,
                "endMs": 120,
                "status": {"code": "OK"},
            },
        ],
    }
