"""One chat-completion contract. Routing, credentials, billing and tool execution stay outside."""
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class Turn:
    transcript: str
    limit: int
    schema: str

    @classmethod
    def capture(cls, messages, limit, tools=None):
        if type(limit) is not int or limit <= 0 or not messages:
            raise ValueError("Invalid turn")
        return cls(json.dumps(messages, ensure_ascii=False, allow_nan=False), limit,
                   json.dumps(tools or [], ensure_ascii=False, allow_nan=False))

    def request(self, model, *, profile, disable_thinking=False):
        if not isinstance(model,str) or not model.strip() or profile not in ("private","guarded"):
            raise ValueError("Unknown model profile")
        data = {"model":model, "messages":json.loads(self.transcript), "max_tokens":self.limit}
        if profile == "private":
            data.update(thinking={"type":"disabled"}, stream=False)
        else:
            data["temperature"] = 0.2
            if disable_thinking:
                data["thinking"] = {"type":"disabled"}
        tools = json.loads(self.schema)
        if tools:
            data["tools"] = tools
            if profile=="guarded":
                data["tool_choice"] = "auto"
        return data


@dataclass(frozen=True)
class Result:
    choice: dict
    usage: tuple | None

    @classmethod
    def parse(cls, raw, *, private=False):
        choices = raw.get("choices") if isinstance(raw,dict) else None
        if not isinstance(choices,list) or len(choices)!=1 or not isinstance(choices[0],dict):
            raise ValueError("Invalid choices")
        msg = choices[0].get("message")
        if (not isinstance(msg,dict) or msg.get("function_call") or
                msg.get("role", None if private else "assistant")!="assistant"):
            raise ValueError("Invalid reply")
        usage=raw.get("usage")
        pair=tuple(usage.get(k) for k in ("prompt_tokens","completion_tokens")) if isinstance(usage,dict) else ()
        known=len(pair)==2 and all(type(n) is int and n>=0 for n in pair)
        return cls(choices[0],pair if known else None)
