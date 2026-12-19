"""Streamed model calls: accumulation, provider fields, cut streams, non-streamed fallback."""
import unittest

from fakes import ScriptedModel, step
from horus_llm import Reply, StreamCut, complete, visible


async def run(script, stream=True):
    model = ScriptedModel(script)
    reply = Reply()
    await complete(model, reply, stream=stream, model="m", messages=[{"role": "user", "content": "x"}])
    return model, reply


class TestStreaming(unittest.IsolatedAsyncioTestCase):
    async def test_text_and_fragmented_tool_call(self):
        _, reply = await run([step("Working on it.", calls=[("bash", {"command": "ls -la /app"})])])
        msg = reply.message()
        self.assertEqual(msg["content"], "Working on it.")
        self.assertEqual(msg["tool_calls"][0]["function"]["arguments"], '{"command": "ls -la /app"}')
        self.assertEqual(reply.finish, "tool_calls")
        self.assertEqual(reply.usage.prompt_tokens, 100)

    async def test_provider_signature_is_kept(self):
        sig = {"google": {"thought_signature": "c2lnbmF0dXJl"}}
        _, reply = await run([step(calls=[("bash", {"command": "pwd"})], extra_content=sig)])
        self.assertEqual(reply.message()["tool_calls"][0]["extra_content"], sig)

    async def test_two_parallel_calls(self):
        _, reply = await run([step(calls=[("bash", {"command": "a"}), ("read_file", {"path": "/b"})])])
        names = [c["function"]["name"] for c in reply.message()["tool_calls"]]
        self.assertEqual(names, ["bash", "read_file"])

    async def test_stream_without_finish_is_cut(self):
        with self.assertRaises(StreamCut):
            await run([step("half an ans", cut_stream=True)])

    async def test_non_streamed_fallback(self):
        model, reply = await run([step("done", calls=[("bash", {"command": "x"})])], stream=False)
        self.assertNotIn("stream", model.requests[0])
        self.assertEqual(reply.message()["tool_calls"][0]["function"]["name"], "bash")

    async def test_stream_requests_usage(self):
        model, _ = await run([step("ok")])
        self.assertEqual(model.requests[0]["stream_options"], {"include_usage": True})

    def test_gateway_only_fields_are_not_sent_back(self):
        """LiteLLM adds `channel` to gpt-oss replies; Groq answers 400 if it comes back (found by kit check MCP)."""
        reply = Reply()
        reply.text = "ok"
        reply.extra = {"channel": "final", "provider_specific_fields": {"x": 1},
                       "thinking_blocks": [{"type": "thinking", "thinking": "t", "signature": "s"}]}
        msg = reply.message()
        self.assertNotIn("channel", msg)
        self.assertNotIn("provider_specific_fields", msg)
        self.assertEqual(msg["thinking_blocks"][0]["signature"], "s")  # Claude needs its signed blocks back
        whole = Reply()
        whole.whole = {"role": "assistant", "content": "x", "channel": "final", "reasoning_content": "r"}
        self.assertEqual(whole.message(), {"role": "assistant", "content": "x", "reasoning_content": "r"})

    def test_visible(self):
        self.assertEqual(visible("<think>hidden</think>Answer"), "Answer")
        self.assertEqual(visible("<think>never closed"), "")


if __name__ == "__main__":
    unittest.main()
