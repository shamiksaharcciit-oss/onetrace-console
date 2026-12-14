"""A parcel-shipping quote made by a Microsoft Agent Framework workflow of two agents, recorded by onetrace-auto: the
runs the console's tests read (tests/fixtures/agent_framework), not a demo pipeline. onetrace-verify 0.11.0
documents no effect labels for the framework, so the console reads each of these runs as "Couldn't check", and
says why on its Proof page.

    workflow: quoter (tools: rate_for, surcharge_for) --> checker

The workflow is the framework's own (`WorkflowBuilder`, `Workflow.run`). `quoter` asks its two tools for the zone's rate
per kilogram and its fuel surcharge and writes the quote; `checker` reads the quote and approves or refers it by the
ceiling its instructions state. Both agents use the framework's own OpenAI-compatible chat client
(`OpenAIChatCompletionClient`), pointed at a stub model this app serves itself on 127.0.0.1 at a port the system picks.
The stub answers in the chat-completions form from a fixed rule: ask for both tools, then write the quote from their
results; approve a quote within the stated ceiling, refer one over it. No model is called, no key is used, and nothing
leaves the machine. The parcel, the rates and the ceiling are invented example data.

Nothing here names onetrace but the one call: `onetrace.auto.instrument()`, before any agent or client is made.

    python app.py good | rate-changed | ceiling-changed | no-surcharge

`tools/record_agent_framework_demo.py` runs it once for each, under `ONETRACE_RUNS` and `ONETRACE_RUN_ID`, in the
environment `requirements-demo-agent-framework.lock` pins.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import onetrace.auto

onetrace.auto.instrument()

from agent_framework import Agent, WorkflowBuilder, tool  # noqa: E402
from agent_framework.openai import OpenAIChatCompletionClient  # noqa: E402

EXAMPLE = "invented example data"
PARCEL = {"zone": "B", "kg": 3}
RATES = {"good": "4.20", "rate-changed": "6.90", "ceiling-changed": "4.20", "no-surcharge": "4.20"}
SURCHARGE = "0.60"
CEILING = {"good": "20.00", "rate-changed": "20.00", "ceiling-changed": "12.00", "no-surcharge": "20.00"}
MODEL = "example-scripted-model"
NO_KEY = "no-key-stub-on-loopback"
VARIANT = sys.argv[1] if len(sys.argv) > 1 else "good"


@tool(name="rate_for", description="The rate per kilogram for a delivery zone, from the rate table.")
def rate_for(zone: str) -> str:
    return json.dumps({"zone": zone, "per_kg": RATES[VARIANT], "data": EXAMPLE})


@tool(name="surcharge_for", description="The fuel surcharge for a delivery zone.")
def surcharge_for(zone: str) -> str:
    return json.dumps({"zone": zone, "surcharge": SURCHARGE, "data": EXAMPLE})


def _answer(request: dict) -> dict:
    """The stub's one rule, from the request's messages: the chat-completions message it answers with."""
    messages = request.get("messages", [])
    said = "\n".join(str(m.get("content") or "") for m in messages)
    results = {m.get("tool_call_id"): json.loads(m["content"]) for m in messages if m.get("role") == "tool"}
    system = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") in ("system", "developer"))
    if "ceiling of" in system:
        #: The checker: the workflow hands it the conversation so far, the quote its last word.
        quote = float(re.findall(r"Quote: (\d+\.\d\d)", said)[-1])
        ceiling = float(re.search(r"ceiling of (\d+\.\d\d)", system).group(1))
        return {"role": "assistant", "content": "approved" if quote <= ceiling else "referred"}, "stop"
    if "Quote the parcel" in said and not results:
        calls = [
            {"id": "call-rate", "type": "function",
             "function": {"name": "rate_for", "arguments": json.dumps({"zone": PARCEL["zone"]})}},
            {"id": "call-surcharge", "type": "function",
             "function": {"name": "surcharge_for", "arguments": json.dumps({"zone": PARCEL["zone"]})}},
        ]  # fmt: skip
        if VARIANT == "no-surcharge":
            #: A step taken in one run only: this variant's quote asks for the rate alone.
            calls = calls[:1]
        return {"role": "assistant", "content": None, "tool_calls": calls}, "tool_calls"
    if "Quote the parcel" in said:
        surcharge = float(results["call-surcharge"]["surcharge"]) if "call-surcharge" in results else 0.0
        quote = float(results["call-rate"]["per_kg"]) * PARCEL["kg"] + surcharge
        return {"role": "assistant", "content": f"Quote: {quote:.2f} EUR"}, "stop"
    quote = float(re.search(r"Quote: (\d+\.\d\d)", said).group(1))
    ceiling = float(re.search(r"ceiling of (\d+\.\d\d)", said).group(1))
    return {"role": "assistant", "content": "approved" if quote <= ceiling else "referred"}, "stop"


class Stub(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        request = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        message, finish = _answer(request)
        body = json.dumps({
            "id": "chatcmpl-stub", "object": "chat.completion", "created": 0, "model": request.get("model", MODEL),
            "choices": [{"index": 0, "message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }).encode("utf-8")  # fmt: skip
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


async def main() -> int:
    stub = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    client = OpenAIChatCompletionClient(MODEL, api_key=NO_KEY, base_url=f"http://127.0.0.1:{stub.server_address[1]}/v1")
    quoter = Agent(client, "You quote parcels. Use the tools.", name="quoter", tools=[rate_for, surcharge_for])
    checker = Agent(client, f"Approve a quote at or under a ceiling of {CEILING[VARIANT]} EUR, else refer it.",
                    name="checker")  # fmt: skip
    workflow = WorkflowBuilder(name="parcel-quote", start_executor=quoter).add_edge(quoter, checker).build()
    result = await workflow.run(f"Quote the parcel: zone {PARCEL['zone']}, {PARCEL['kg']} kg.")
    outputs = [getattr(o, "text", str(o)) for o in result.get_outputs()]
    print(json.dumps({"variant": VARIANT, "outputs": outputs}))
    stub.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
