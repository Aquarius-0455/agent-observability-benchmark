from mock.otlp_collector import flatten_otlp_json


def test_flatten_otlp_json():
    payload = {
        "resourceSpans": [{
            "scopeSpans": [{
                "spans": [{
                    "name": "PinguAI Chat Turn",
                    "traceId": "trace-1",
                    "spanId": "span-1",
                    "parentSpanId": "",
                    "attributes": [{
                        "key": "langfuse.observation.type",
                        "value": {"stringValue": "agent"},
                    }],
                }],
            }],
        }],
    }
    spans = flatten_otlp_json(payload)
    assert spans == [{
        "name": "PinguAI Chat Turn",
        "traceId": "trace-1",
        "spanId": "span-1",
        "parentSpanId": "",
        "attributes": {
            "langfuse.observation.type": "agent",
        },
    }]

