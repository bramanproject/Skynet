import unittest
from skynet_runtime.model_turn import Turn,Result
from skynet_runtime import mission


class Switching(unittest.TestCase):
    def test_policy_limits_and_memory_are_provider_independent(self):
        messages=[{"role":"system","content":mission.MISSION+"\n"+mission.WORKSTREAMS},
                  {"role":"user","content":"Сверить два направления"}]
        tools=[{"type":"function","function":{"name":"preview"}}]
        turn=Turn.capture(messages,350,tools)
        first=turn.request("demo-a",profile="private")
        first["messages"].clear()
        first["tools"].clear()
        second=turn.request("demo-b",profile="guarded")
        self.assertEqual(second["messages"],messages)
        self.assertEqual(second["tools"],tools)
        self.assertEqual(first["max_tokens"],second["max_tokens"])
        self.assertNotIn("thinking",second)
        self.assertNotIn("tool_choice",first)
        with self.assertRaises(ValueError):
            turn.request("x",profile="external")
        with self.assertRaises(ValueError):
            Turn.capture(messages,False)

    def test_bad_reply_does_not_invent_usage_or_grant_authority(self):
        row={"message":{"role":"assistant","content":"текст"}}
        for data in (None, {}, {"choices":[row,row]}, {"choices":[{"message":{"role":"system"}}]}):
            with self.assertRaises(ValueError):
                Result.parse(data)
        for value in (True,-1,None,"3"):
            self.assertIsNone(Result.parse(dict(choices=[row],
                usage=dict(prompt_tokens=value,completion_tokens=2))).usage)
        with self.assertRaises(ValueError):
            Result.parse({"choices":[{"message":{"content":"draft"}}]},private=True)
