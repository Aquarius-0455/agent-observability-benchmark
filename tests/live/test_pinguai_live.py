from __future__ import annotations

import time

import pytest

from adapters.langfuse import LangfuseClient, LangfuseConfig
from adapters.pinguai import PinguAIClient
from adapters.settings import load_env, require
from scorers.trace import validate_observation_trace


@pytest.mark.live
def test_pinguai_chat_trace_reaches_langfuse():
    env = load_env()
    require(
        env,
        "PINGUAI_BASE_URL",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
    )
    pinguai = PinguAIClient(env["PINGUAI_BASE_URL"])
    langfuse = LangfuseClient(LangfuseConfig(
        public_key=env["LANGFUSE_PUBLIC_KEY"],
        secret_key=env["LANGFUSE_SECRET_KEY"],
        base_url=env.get(
            "LANGFUSE_BASE_URL",
            "https://cloud.langfuse.com",
        ),
    ))

    run = pinguai.run_chat(
        "只回复 LIVE_TRACE_OK，不要调用工具。",
        title="Trace live pytest",
    )
    assert run.outcome == "success"

    root = None
    for _ in range(15):
        roots = [
            item
            for item in langfuse.find_roots("PinguAI Chat Turn")
            if item.get("sessionId") == run.thread_id
        ]
        if roots:
            root = roots[0]
            break
        time.sleep(2)
    assert root is not None

    observations = langfuse.observations_for_trace(root["traceId"])
    checks = validate_observation_trace(
        observations,
        expected_root="PinguAI Chat Turn",
        required_types=("AGENT", "SPAN", "GENERATION"),
        expected_level="DEFAULT",
    )
    failures = [
        check for check in checks if not check.passed
    ]
    assert not failures, failures

