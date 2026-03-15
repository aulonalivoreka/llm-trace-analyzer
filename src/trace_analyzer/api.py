from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .service import analyze_trace_payload
from .simulator import build_sample_trace

_STATIC_DIR = Path(__file__).parent.parent.parent / "static"

app = FastAPI(title="LLM Trace Analyzer", version="0.1.0")

if _STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def ui_root() -> FileResponse:
    index = _STATIC_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return HTMLResponse("<h2>LLM Trace Analyzer API</h2><p>See <a href='/docs'>/docs</a>.</p>")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/analyze/simulated", summary="Run RCA on a built-in synthetic trace")
async def analyze_simulated() -> dict:
    result = await analyze_trace_payload(build_sample_trace())
    return _result_to_dict(result)


@app.post("/analyze/upload", summary="Upload a JSON trace file and run RCA")
async def analyze_upload(trace_file: UploadFile = File(...)) -> dict:
    fname = trace_file.filename or ""
    if not fname.lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="Only JSON trace files are currently supported")

    try:
        raw = await trace_file.read()
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc

    result = await analyze_trace_payload(payload)
    return _result_to_dict(result)


@app.post(
    "/ingest/otlp/json",
    summary="Accept an OTLP JSON trace payload (resourceSpans format) and run RCA",
)
async def ingest_otlp_json(request: Request) -> dict:
    """Accepts an OTLP-compatible JSON body with `resourceSpans` or plain `spans`."""
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Payload must be a JSON object")

    if "resourceSpans" not in payload and "spans" not in payload and "resource_spans" not in payload:
        raise HTTPException(
            status_code=422,
            detail="Payload must contain 'resourceSpans' (OTLP) or 'spans' key",
        )

    result = await analyze_trace_payload(payload)
    return _result_to_dict(result)


def _result_to_dict(result) -> dict:
    return {
        "trace_id": result.trace_id,
        "total_spans": result.total_spans,
        "services": result.services,
        "anomalies": [a.__dict__ for a in result.anomalies],
        "rca_report": result.rca_report,
    }
