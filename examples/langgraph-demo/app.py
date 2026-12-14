"""An expense-claim agent as a LangGraph graph, recorded by onetrace-auto: the demo's P15.

    recall --> decide --> remember

`recall` reads the travel policy from the graph's store, `decide` asks a model through the openai client whether to
approve the claim, and `remember` writes the decision back to the store. Nothing in the graph names onetrace:
`onetrace.auto.instrument()`, called before any client is made, hooks LangGraph's nodes and store, and the openai
client.

The model is a scripted endpoint this app serves itself on 127.0.0.1, at a port the system picks. It answers in the
OpenAI chat-completions form, from a fixed rule: approve a claim within the limit the prompt states, refer one over
it. No model is called, no key is used, and nothing leaves the machine. The claim and the policy are invented example
data.

    python app.py good | memory-changed | setting-changed

- `good`: the policy's limit is 150.00, the claim 120.00 is approved, and `remember` writes the policy back with what
  is left of the allowance, 30.00;
- `memory-changed`: the store holds the policy the good run wrote, a limit of 30.00, so the same claim is referred;
- `setting-changed`: as `good`, from the same starting policy, with the model call's temperature 0.7 in place of 0.

The store's contents go from one run to the next in a file: `python app.py VARIANT [STORE_IN] [STORE_OUT]`. A run
loads STORE_IN before its graph runs, or the starting policy where none is given, and writes its store to STORE_OUT
after. The policy the memory-changed run reads is written inside the good run's `remember` node, so the record of the
good run holds that write, and a comparison of the two can name it as the read's writer.

`tools/record_langgraph_demo.py` runs it once for each, under `ONETRACE_RUNS` and `ONETRACE_RUN_ID`.
"""

from __future__ import annotations

import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TypedDict

import onetrace.auto

#: Before any client is made, so the openai client and the graph are hooked.
onetrace.auto.instrument()

import openai  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.graph import END, START, StateGraph  # noqa: E402
from langgraph.store.memory import InMemoryStore  # noqa: E402

EXAMPLE = "invented example data"
CLAIM = {"employee": "E-1042", "item": "taxi to the airport", "amount": "120.00", "currency": "EUR", "data": EXAMPLE}
#: The policy a run starts from where no earlier run's store is given.
START_POLICY = {"limit": "150.00", "currency": "EUR", "data": EXAMPLE}
#: Each run's model call temperature.
VARIANTS = {
    "good": {"temperature": 0.0},
    "memory-changed": {"temperature": 0.0},
    "setting-changed": {"temperature": 0.7},
    #: A step taken in one run only: the graph is built without its `remember` node.
    "no-memory-write": {"temperature": 0.0, "remember": False},
}
MODEL = "example-scripted-model"
#: The client's key: a placeholder the scripted endpoint never reads.
NO_KEY = "no-key-scripted-endpoint"


def scripted_answer(prompt: str) -> str:
    """The endpoint's fixed rule, standing in for a model: approve within the stated limit, refer over it."""
    amount = re.search(r"amount ([0-9]+\.[0-9]{2})", prompt)
    limit = re.search(r"limit ([0-9]+\.[0-9]{2})", prompt)
    if not amount or not limit:
        return "refer: the claim or the policy could not be read"
    if float(amount.group(1)) <= float(limit.group(1)):
        return f"approve: {amount.group(1)} is within the limit of {limit.group(1)}"
    return f"refer: {amount.group(1)} is over the limit of {limit.group(1)}"


class ScriptedEndpoint(BaseHTTPRequestHandler):
    """POST /v1/chat/completions, answered from `scripted_answer`; every other request is a 404."""

    def do_POST(self) -> None:  # noqa: N802 -- the name http.server calls
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = " ".join(str(m.get("content", "")) for m in body.get("messages", []))
        text = scripted_answer(prompt)
        answer = {
            "id": "chatcmpl-scripted",
            "object": "chat.completion",
            "created": 0,
            "model": body.get("model", MODEL),
            "system_fingerprint": "fp_scripted_endpoint",
            "choices": [
                {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}},
            ],
            "usage": {
                "prompt_tokens": len(prompt.split()),
                "completion_tokens": len(text.split()),
                "total_tokens": len(prompt.split()) + len(text.split()),
            },
        }
        data = json.dumps(answer, sort_keys=True).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 -- the signature http.server gives
        return


class Claim(TypedDict, total=False):
    claim: dict
    note: str
    answer: str


def main(variant: str, store_in: str | None = None, store_out: str | None = None) -> dict:
    settings = VARIANTS[variant]
    server = ThreadingHTTPServer(("127.0.0.1", 0), ScriptedEndpoint)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        client = openai.OpenAI(base_url=f"http://127.0.0.1:{server.server_port}/v1", api_key=NO_KEY, max_retries=0)
        store = InMemoryStore()
        #: The policy as an earlier run left it in the agent's memory: written before the graph runs, so no step
        #: records the write; `recall` records the read.
        #: The store as an earlier run left it, or the starting policy: put before the graph runs, so no step records
        #: these puts; the reads in `recall` and the writes in `remember` are recorded.
        held = (
            json.loads(open(store_in, encoding="utf-8").read()) if store_in else [[["policy"], "travel", START_POLICY]]
        )
        for namespace, key, value in held:
            store.put(tuple(namespace), key, value)

        def recall(state: Claim, *, store) -> Claim:
            item = store.get(("policy",), "travel")
            return {"note": f"limit {item.value['limit']} {item.value['currency']}"}

        def decide(state: Claim) -> Claim:
            claim = state["claim"]
            prompt = f"Claim: {claim['item']}, amount {claim['amount']} {claim['currency']}. Policy: {state['note']}."
            reply = client.chat.completions.create(
                model=MODEL,
                temperature=settings["temperature"],
                messages=[
                    {"role": "system", "content": "Approve an expense claim within the policy's limit; else refer it."},
                    {"role": "user", "content": prompt},
                ],
            )
            return {"answer": reply.choices[0].message.content or ""}

        def remember(state: Claim, *, store) -> Claim:
            store.put(("decisions",), state["claim"]["employee"], {"answer": state["answer"], "data": EXAMPLE})
            #: The policy for the next claim: what is left of the allowance after an approval, as it was otherwise.
            policy = store.get(("policy",), "travel").value
            if state["answer"].startswith("approve"):
                left = float(policy["limit"]) - float(state["claim"]["amount"])
                policy = {**policy, "limit": f"{left:.2f}"}
            store.put(("policy",), "travel", policy)
            return {}

        graph = StateGraph(Claim)
        graph.add_node("recall", recall)
        graph.add_node("decide", decide)
        graph.add_edge(START, "recall")
        graph.add_edge("recall", "decide")
        if settings.get("remember", True):
            graph.add_node("remember", remember)
            graph.add_edge("decide", "remember")
            graph.add_edge("remember", END)
        else:
            graph.add_edge("decide", END)
        app = graph.compile(checkpointer=InMemorySaver(), store=store)
        out = app.invoke({"claim": CLAIM}, {"configurable": {"thread_id": f"claim-{CLAIM['employee']}"}})
        if store_out:
            items = [
                [list(i.namespace), i.key, i.value] for ns in (("policy",), ("decisions",)) for i in store.search(ns)
            ]
            with open(store_out, "w", encoding="utf-8") as f:
                json.dump(items, f, sort_keys=True)
        return out
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    if not 2 <= len(sys.argv) <= 4 or sys.argv[1] not in VARIANTS:
        sys.exit(f"usage: python app.py {' | '.join(VARIANTS)} [STORE_IN] [STORE_OUT]")
    given = [a or None for a in sys.argv[2:]] + [None, None]
    print(json.dumps(main(sys.argv[1], given[0], given[1]), sort_keys=True))
