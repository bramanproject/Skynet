"""Audit 16. Synthetic text-only exchange, no provider connection."""
import unittest

from skynet_runtime.model_turn import Turn, Result
from pilots.block_adapter import encode, decode


MESSAGES = [
    {"role": "system", "content": "Сопоставляй позиции по номеру."},
    {"role": "user", "content": "Номер 007, две позиции."},
    {"role": "assistant", "content": "Нужны номера строк."},
    {"role": "user", "content": "Строки 2 и 4."},
]
REPLY = {
    "role": "assistant", "stop_reason": "end_turn",
    "content": [{"type": "text", "text": "007"}, {"type": "text", "text": " — 2, 4"}],
    "usage": {"input_tokens": 40, "output_tokens": 6},
}


class BlockAdapter(unittest.TestCase):
    def test_existing_parser_needs_an_adapter(self):
        with self.assertRaises(ValueError):
            Result.parse(REPLY)
        result = decode(REPLY)
        self.assertEqual(result, Result.parse({
            "choices": [{"message": {"role": "assistant", "content": "007 — 2, 4"},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 40, "completion_tokens": 6},
        }, private=True))

    def test_switch_preserves_order_limit_and_isolation(self):
        turn = Turn.capture(MESSAGES, 350)
        other = encode(turn, "demo-b")
        self.assertEqual(other["system"], MESSAGES[0]["content"])
        self.assertEqual(other["max_tokens"], 350)
        self.assertEqual(other["model"], "demo-b")
        self.assertEqual(other["messages"], [
            dict(role=row["role"], content=[dict(type="text", text=row["content"])])
            for row in MESSAGES[1:]])
        other["messages"][0]["content"][0]["text"] = "modified"
        self.assertEqual(turn.request("demo-a", profile="private")["messages"], MESSAGES)
        self.assertNotIn("system", encode(Turn.capture(MESSAGES[1:], 350), "demo-b"))

    def test_never_silently_drop_tools_or_promote_an_instruction(self):
        for messages in (MESSAGES[:1], MESSAGES[:-1], MESSAGES[2:],
                         MESSAGES[1:] + MESSAGES, [MESSAGES[1]] * 2,
                         [dict(MESSAGES[1], tool_calls=[])],
                         [dict(role="tool", content="test")],
                         [dict(role="user", content=["test"])]):
            with self.assertRaises(ValueError):
                encode(Turn.capture(messages, 100), "demo")
        with self.assertRaises(ValueError):
            encode(Turn.capture(MESSAGES, 10, [{"name": "preview"}]), "demo")

    def test_partial_text_stays_partial_and_usage_can_be_unknown(self):
        for usage in (None, {}, {"input_tokens": True, "output_tokens": 1},
                      {"input_tokens": 3, "output_tokens": -1}):
            result = decode(dict(REPLY, stop_reason="max_tokens", usage=usage))
            self.assertEqual(result.choice["finish_reason"], "length")
            self.assertIsNone(result.usage)

    def test_refuse_mixed_replies_and_unexpected_actions(self):
        for raw in (None, {}, dict(REPLY, role="system"), dict(REPLY, stop_reason="tool_use"),
                    dict(REPLY, tool_calls=[{}]), dict(REPLY, content=[]),
                    dict(REPLY, content=[dict(type="text", text=" ")]),
                    dict(REPLY, content=[*REPLY["content"], dict(type="tool_use")]),
                    dict(REPLY, content=[dict(type="text", text="ok", action="run")])):
            with self.assertRaises(ValueError):
                decode(raw)
