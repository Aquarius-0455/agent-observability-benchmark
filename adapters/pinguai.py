from __future__ import annotations

import http.client
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ChatRun:
    thread_id: str
    run_id: str
    outcome: str | None
    text: str
    events: list[dict[str, Any]]


class PinguAIClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def _json_request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=(
                json.dumps(body, ensure_ascii=False).encode("utf-8")
                if body is not None else None
            ),
            headers={"Content-Type": "application/json"},
            method=method,
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    def create_session(self, title: str = "Observability test") -> str:
        body = self._json_request(
            "POST",
            "/api/sessions/new",
            {"title": title},
        )
        return str(body["data"]["threadId"])

    def stop(self, thread_id: str) -> None:
        self._json_request(
            "POST",
            "/api/chat/stop",
            {"threadId": thread_id},
        )

    def run_chat(
        self,
        text: str,
        *,
        title: str = "Observability test",
        thread_id: str | None = None,
        stop_after_seconds: float | None = None,
        timeout_seconds: float = 120,
    ) -> ChatRun:
        resolved_thread_id = thread_id or self.create_session(title)
        events: list[dict[str, Any]] = []
        active = threading.Event()
        request_started = threading.Event()
        saw_activity = threading.Event()
        finished = threading.Event()
        outcome: list[str | None] = [None]
        final_text: list[str] = []
        stream_error: list[str] = []

        parsed_url = urllib.parse.urlparse(self.base_url)
        connection = http.client.HTTPConnection(
            parsed_url.hostname,
            parsed_url.port or 80,
            timeout=timeout_seconds,
        )
        connection.request(
            "GET",
            f"/api/chat/stream?threadId={urllib.parse.quote(resolved_thread_id)}",
            headers={"Accept": "text/event-stream"},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"SSE connection failed: {response.status}")
        active.set()

        def consume() -> None:
            data_lines: list[str] = []
            try:
                while not finished.is_set():
                    raw = response.readline()
                    if not raw:
                        break
                    line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    if line.startswith("data: "):
                        data_lines.append(line[6:])
                    if line == "" and data_lines:
                        event = json.loads("\n".join(data_lines))
                        data_lines.clear()
                        events.append(event)
                        if event.get("kind") == "status":
                            if event.get("state") == "running":
                                saw_activity.set()
                                active.set()
                            if (
                                event.get("state") == "idle"
                                and (
                                    saw_activity.is_set()
                                    or request_started.is_set()
                                )
                            ):
                                outcome[0] = event.get("outcome")
                                finished.set()
                                break
                        chunk = event.get("chunk", {})
                        if chunk.get("type") == "text-delta":
                            final_text.append(chunk.get("textDelta", ""))
            except Exception as error:  # pragma: no cover - network failure
                stream_error.append(str(error))
                finished.set()

        reader = threading.Thread(target=consume, daemon=True)
        reader.start()
        if not active.wait(timeout=10):
            raise TimeoutError("SSE stream did not become active")

        started = self._json_request(
            "POST",
            "/api/chat/messages",
            {"threadId": resolved_thread_id, "text": text},
        )
        request_started.set()

        if stop_after_seconds is not None:
            def stop_later() -> None:
                time.sleep(stop_after_seconds)
                try:
                    self.stop(resolved_thread_id)
                except (urllib.error.URLError, TimeoutError):
                    pass

            threading.Thread(target=stop_later, daemon=True).start()

        finished.wait(timeout=timeout_seconds)
        reader.join(timeout=2)
        connection.close()
        if stream_error:
            raise RuntimeError(stream_error[0])
        if not finished.is_set():
            raise TimeoutError("Chat run did not finish")
        return ChatRun(
            thread_id=resolved_thread_id,
            run_id=str(started["runId"]),
            outcome=outcome[0],
            text="".join(final_text),
            events=events,
        )

