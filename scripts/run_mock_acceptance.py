from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scorers.trace import TraceCheck, validate_observation_trace


def wait_for_port(host: str, port: int, timeout: float = 10) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.1)
    raise TimeoutError(f"OTLP collector did not listen on {host}:{port}")


def normalize_spans(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for record in records:
        for span in record.get("spans_summary", []):
            attributes = span.get("attributes", {})
            normalized.append({
                "id": span.get("spanId"),
                "traceId": span.get("traceId"),
                "parentObservationId": span.get("parentSpanId") or None,
                "name": span.get("name"),
                "type": attributes.get("langfuse.observation.type", "SPAN"),
                "level": attributes.get("langfuse.observation.level", "DEFAULT"),
                "attributes": attributes,
            })
    return normalized


def write_report(
    output_dir: Path,
    records: list[dict[str, Any]],
    checks: list[TraceCheck],
) -> bool:
    output_dir.mkdir(parents=True, exist_ok=True)
    passed = all(check.passed for check in checks)
    payload = {
        "passed": passed,
        "checks": [
            {
                "name": check.name,
                "passed": check.passed,
                "detail": check.detail,
            }
            for check in checks
        ],
        "records": records,
    }
    (output_dir / "latest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    lines = [
        "# Agent Trace Mock Acceptance",
        "",
        f"- Result: {'PASS' if passed else 'FAIL'}",
        f"- OTLP batches: {len(records)}",
        f"- Spans: {sum(record.get('span_count', 0) for record in records)}",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    for check in checks:
        lines.append(
            f"| {check.name} | {'PASS' if check.passed else 'FAIL'} | "
            f"{check.detail.replace('|', '/')} |"
        )
    (output_dir / "latest.md").write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )
    return passed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pinguai-root", required=True)
    parser.add_argument("--output-dir", default="reports/mock")
    parser.add_argument("--port", type=int, default=4318)
    args = parser.parse_args()

    pinguai_root = Path(args.pinguai_root).resolve()
    server_root = pinguai_root / "server"
    if not (server_root / "scripts" / "tracing-smoke.mjs").exists():
        raise SystemExit(
            "PinguAI tracing smoke script not found. Install the PinguAI "
            "instrumentation integration first."
        )

    output_dir = (
        Path(args.output_dir)
        if Path(args.output_dir).is_absolute()
        else ROOT / args.output_dir
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    record_path = output_dir / "otlp-records.jsonl"
    if record_path.exists():
        record_path.unlink()

    collector = subprocess.Popen(
        [
            sys.executable,
            "-u",
            str(ROOT / "mock" / "otlp_collector.py"),
            "--port",
            str(args.port),
            "--output",
            str(record_path),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        wait_for_port("127.0.0.1", args.port)
        env = os.environ.copy()
        env.update({
            "TRACING_ENABLED": "true",
            "TRACING_RECORD_IO": "true",
            "LANGFUSE_PUBLIC_KEY": "pk-lf-trace-test",
            "LANGFUSE_SECRET_KEY": "sk-lf-trace-test",
            "LANGFUSE_BASE_URL": f"http://127.0.0.1:{args.port}",
            "TRACING_ENVIRONMENT": "test",
            "TRACING_RELEASE": "mock-acceptance",
        })
        npm = "npm.cmd" if os.name == "nt" else "npm"
        completed = subprocess.run(
            [npm, "run", "trace:smoke"],
            cwd=server_root,
            env=env,
            text=True,
            capture_output=True,
            timeout=90,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                completed.stderr or completed.stdout
                or f"PinguAI smoke failed: {completed.returncode}"
            )
        time.sleep(1)
    finally:
        collector.terminate()
        try:
            collector.wait(timeout=5)
        except subprocess.TimeoutExpired:
            collector.kill()

    records = [
        json.loads(line)
        for line in record_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    spans = normalize_spans(records)
    checks = validate_observation_trace(
        spans,
        expected_root="PinguAI Tracing Smoke",
        required_types=("AGENT", "GENERATION", "TOOL"),
        expected_level="DEFAULT",
        forbidden_plaintext=("TRACE_MASK_TEST_VALUE",),
    )
    if not records:
        checks.append(TraceCheck("otlp_received", False, "no OTLP batches"))
    protocol_ok = all(
        record.get("path") == "/api/public/otel/v1/traces"
        and record.get("authorization_present") is True
        and record.get("langfuse_ingestion_version") == "4"
        and record.get("content_encoding") == "gzip"
        for record in records
    )
    checks.append(TraceCheck(
        "otlp_protocol",
        protocol_ok and bool(records),
        f"record_count={len(records)}",
    ))

    passed = write_report(output_dir, records, checks)
    print(json.dumps({
        "passed": passed,
        "report": str(output_dir / "latest.md"),
        "checks": len(checks),
    }, ensure_ascii=False, indent=2))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()

