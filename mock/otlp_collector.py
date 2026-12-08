from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


def attribute_value(value: dict[str, Any]) -> Any:
    for key in ("stringValue", "boolValue", "intValue", "doubleValue"):
        if key in value:
            return value[key]
    if "arrayValue" in value:
        return [
            attribute_value(item)
            for item in value["arrayValue"].get("values", [])
        ]
    return value


def flatten_otlp_json(payload: dict[str, Any]) -> list[dict[str, Any]]:
    spans = []
    for resource_span in payload.get("resourceSpans", []):
        for scope_span in resource_span.get("scopeSpans", []):
            for span in scope_span.get("spans", []):
                spans.append({
                    "name": span.get("name"),
                    "traceId": span.get("traceId"),
                    "spanId": span.get("spanId"),
                    "parentSpanId": span.get("parentSpanId"),
                    "attributes": {
                        item.get("key"): attribute_value(item.get("value", {}))
                        for item in span.get("attributes", [])
                    },
                })
    return spans


class Handler(BaseHTTPRequestHandler):
    output_path: Path

    def read_body(self) -> bytes:
        if self.headers.get("transfer-encoding", "").lower() == "chunked":
            chunks = []
            while True:
                size_line = self.rfile.readline().strip().split(b";", 1)[0]
                size = int(size_line, 16)
                if size == 0:
                    self.rfile.readline()
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.read(2)
            return b"".join(chunks)
        length = int(self.headers.get("content-length", "0"))
        return self.rfile.read(length)

    def do_POST(self) -> None:
        body = self.read_body()
        decoded = gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
        spans: list[dict[str, Any]] = []
        parse_error = None
        try:
            spans = flatten_otlp_json(json.loads(decoded))
        except (json.JSONDecodeError, AttributeError) as error:
            parse_error = str(error)

        record = {
            "time": time.time(),
            "path": self.path,
            "content_type": self.headers.get("content-type"),
            "content_encoding": self.headers.get("content-encoding"),
            "authorization_present": bool(self.headers.get("authorization")),
            "langfuse_ingestion_version": self.headers.get(
                "x-langfuse-ingestion-version"
            ),
            "body_bytes": len(body),
            "decoded_bytes": len(decoded),
            "body_sha256": hashlib.sha256(body).hexdigest(),
            "span_count": len(spans),
            "span_names": [span["name"] for span in spans],
            "trace_ids": sorted({
                str(span["traceId"]) for span in spans if span["traceId"]
            }),
            "spans_summary": spans,
            "parse_error": parse_error,
        }
        with self.output_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

        response = json.dumps({"partialSuccess": {}}).encode("utf-8")
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, *_args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4318)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    Handler.output_path = Path(args.output)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(json.dumps({
        "status": "ready",
        "host": args.host,
        "port": args.port,
        "output": str(Handler.output_path),
    }), flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

