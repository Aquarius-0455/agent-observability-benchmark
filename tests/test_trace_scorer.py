from scorers.trace import validate_observation_trace


def sample_trace():
    return [
        {
            "id": "root",
            "traceId": "trace-1",
            "parentObservationId": None,
            "name": "PinguAI Chat Turn",
            "type": "AGENT",
            "level": "DEFAULT",
        },
        {
            "id": "stream",
            "traceId": "trace-1",
            "parentObservationId": "root",
            "name": "ai.streamText",
            "type": "SPAN",
            "level": "DEFAULT",
        },
        {
            "id": "generation",
            "traceId": "trace-1",
            "parentObservationId": "stream",
            "name": "ai.streamText.doStream",
            "type": "GENERATION",
            "level": "DEFAULT",
        },
        {
            "id": "tool",
            "traceId": "trace-1",
            "parentObservationId": "stream",
            "name": "workspace_files",
            "type": "TOOL",
            "level": "DEFAULT",
        },
    ]


def test_complete_trace_passes():
    checks = validate_observation_trace(
        sample_trace(),
        expected_root="PinguAI Chat Turn",
        required_types=("AGENT", "SPAN", "GENERATION", "TOOL"),
        required_name="workspace_files",
        expected_level="DEFAULT",
        forbidden_plaintext=("TRACE_MASK_TEST_VALUE",),
    )
    assert all(check.passed for check in checks)


def test_missing_parent_fails():
    observations = sample_trace()
    observations[2]["parentObservationId"] = "missing"
    checks = validate_observation_trace(
        observations,
        expected_root="PinguAI Chat Turn",
        required_types=("TOOL",),
    )
    failures = {
        check.name for check in checks if not check.passed
    }
    assert "parent_links" in failures


def test_wrong_level_fails():
    observations = sample_trace()
    observations[0]["level"] = "ERROR"
    checks = validate_observation_trace(
        observations,
        expected_root="PinguAI Chat Turn",
        expected_level="DEFAULT",
    )
    failures = {
        check.name for check in checks if not check.passed
    }
    assert "root_level" in failures


def test_forbidden_plaintext_fails():
    observations = sample_trace()
    observations[0]["input"] = "api_key=TRACE_MASK_TEST_VALUE"
    checks = validate_observation_trace(
        observations,
        expected_root="PinguAI Chat Turn",
        forbidden_plaintext=("TRACE_MASK_TEST_VALUE",),
    )
    failures = {
        check.name for check in checks if not check.passed
    }
    assert "privacy" in failures

