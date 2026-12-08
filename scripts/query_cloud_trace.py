from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.langfuse import LangfuseClient, LangfuseConfig
from adapters.settings import load_env, require


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace-id", required=True)
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--minutes", type=int, default=60)
    args = parser.parse_args()

    env = load_env(args.env_file)
    require(env, "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")
    client = LangfuseClient(LangfuseConfig(
        public_key=env["LANGFUSE_PUBLIC_KEY"],
        secret_key=env["LANGFUSE_SECRET_KEY"],
        base_url=env.get(
            "LANGFUSE_BASE_URL",
            "https://cloud.langfuse.com",
        ),
    ))
    observations = client.observations_for_trace(
        args.trace_id,
        minutes=args.minutes,
    )
    print(json.dumps(observations, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

