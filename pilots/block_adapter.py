"""Offline adapter for a second, text-only message format (audit 16).

The system message is separate, and each utterance is a list of text
blocks. The output is data for a local fixture, never a transport or a
routing decision. No provider, credentials or tools are configured here.
"""
from skynet_runtime.model_turn import Result, Turn


def encode(turn: Turn, model: str) -> dict:
    """Preserve text exactly. Refuse contexts this subset cannot represent."""
    if type(turn) is not Turn or type(turn.limit) is not int or turn.limit <= 0:
        raise ValueError("Invalid turn")
    request = turn.request(model, profile="private")
    messages = request["messages"]
    if "tools" in request or type(messages) is not list:
        raise ValueError("Expected text-only dialogue")
    blocks = []
    output = {"model": model, "max_tokens": turn.limit, "messages": blocks}
    for index, row in enumerate(messages):
        if type(row) is not dict or set(row) != {"role", "content"}:
            raise ValueError("Unsupported message fields")
        role, text = row["role"], row["content"]
        if type(text) is not str or not text.strip():
            raise ValueError("Expected message text")
        if index == 0 and role == "system":
            output["system"] = text
            continue
        if role != ("assistant" if len(blocks) % 2 else "user"):
            raise ValueError("Unexpected speaker")
        blocks.append({"role": role, "content": [{"type": "text", "text": text}]})
    if len(blocks) % 2 != 1:
        raise ValueError("Expected a final user question")
    return output


def decode(raw: dict) -> Result:
    """Join fragments verbatim and preserve truncation and unknown usage."""
    if (type(raw) is not dict or not set(raw) <= {"role", "content", "stop_reason", "usage"}
            or raw.get("role") != "assistant"):
        raise ValueError("Unexpected response envelope")
    reason = raw.get("stop_reason")
    blocks = raw.get("content")
    if reason not in ("end_turn", "max_tokens") or type(blocks) is not list:
        raise ValueError("Unsupported response")
    parts = []
    for block in blocks:
        if (type(block) is not dict or set(block) != {"type", "text"}
                or block["type"] != "text" or type(block["text"]) is not str):
            raise ValueError("Expected only text blocks")
        parts.append(block["text"])
    text = "".join(parts)
    if not text.strip():
        raise ValueError("Empty response")
    choice = {"message": {"role": "assistant", "content": text},
              "finish_reason": "length" if reason == "max_tokens" else "stop"}
    usage = raw.get("usage")
    counts = {}
    if type(usage) is dict:
        counts = {"prompt_tokens": usage.get("input_tokens"),
                  "completion_tokens": usage.get("output_tokens")}
    return Result.parse({"choices": [choice], "usage": counts}, private=True)
