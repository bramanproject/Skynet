"""Opt-in synthetic trial. No runtime imports, customer input or tool execution."""
import json
import os
from pathlib import Path
from .haiku_check import score


def run(env, client_factory=None):
    # Explicit attestations, not an automatic eligibility or billing check.
    key = env.get("SKYNET_GEMINI_TEST_KEY", "")
    if not key.strip() or any(env.get(flag) != "1" for flag in
        ("SKYNET_GEMINI_REGION_VERIFIED", "SKYNET_GEMINI_UNBILLED_VERIFIED", "SKYNET_GEMINI_TRIAL")):
        return {"status":"disabled"}
    try:
        if client_factory is None:
            from google import genai
            client_factory = genai.Client
        prompt = Path(__file__).with_name("HAIKU_PROMPT.txt").read_text(encoding="utf8")
        with client_factory(api_key=key, vertexai=False) as client:
            answer = client.interactions.create(model="gemini-3.8-flash",input=prompt,store=False)
            if answer.status != "completed":
                return {"status":"incomplete"}
            return {"status":"scored", **score(answer.output_text)}
    except Exception:
        return {"status":"unverified"}


if __name__ == "__main__":
    print(json.dumps(run(os.environ)))
