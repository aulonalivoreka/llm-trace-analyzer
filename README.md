# Distributed Trace Analyzer with LLM-Powered RCA

This project ingests distributed traces, detects anomalies across spans, and generates a plain-English Root Cause Analysis (RCA) report.

## Current MVP scope

- Accept OpenTelemetry-like trace data via:
  - JSON file upload
  - Simulated trace endpoint
- Parse span graph, latency, status, and service dependencies
- Detect anomalies:
  - Latency spikes
  - Error propagation paths
  - Broken parent/child chains
- Build structured incident context and generate RCA text
  - Uses an LLM endpoint if configured
  - Falls back to deterministic local RCA when not configured

## Project structure

- `src/trace_analyzer/models.py`: core data models
- `src/trace_analyzer/parser.py`: trace parsing + normalization
- `src/trace_analyzer/anomaly.py`: anomaly detection logic
- `src/trace_analyzer/rca.py`: LLM prompt build + RCA generation
- `src/trace_analyzer/service.py`: orchestration layer
- `src/trace_analyzer/api.py`: FastAPI endpoints
- `src/trace_analyzer/simulator.py`: synthetic trace generator
- `src/trace_analyzer/cli.py`: local CLI execution

## Quick start

### 1) Create environment and install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 2) Run API

```bash
uvicorn trace_analyzer.api:app --reload
```

### 3) Try endpoints

- Health check: `GET /health`
- Simulated RCA: `GET /analyze/simulated`
- Upload JSON trace: `POST /analyze/upload` with `multipart/form-data` file field `trace_file`

### 4) Run CLI on example trace

```bash
trace-analyzer examples/sample_trace.json
```

## LLM configuration (optional)

Set environment variables:

- `LLM_API_BASE` (e.g. `https://api.openai.com/v1`)
- `LLM_API_KEY`
- `LLM_MODEL` (default: `gpt-4.1-mini`)

If unset, the service returns a deterministic RCA summary.

## Notes

- This MVP focuses on JSON traces and OpenTelemetry-like payloads.
- OTLP/protobuf ingestion can be added next (grpc/http exporters).
