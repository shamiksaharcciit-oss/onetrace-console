"""A scripted OpenAI-compatible endpoint for the demo's Hermes Agent run, on 127.0.0.1 at a port the system picks.

It stands in for a model: every chat completion is answered with the same fixed text, streamed when the request asks
for a stream, and the model list names the one example model. No model is called and nothing leaves the machine. It
prints its port on its first line, then serves until it is stopped.

    python endpoint.py
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "example-scripted-model"
ANSWER = "The claim of 120.00 EUR is within the travel limit of 150.00 EUR: approve it."
USAGE = {"prompt_tokens": 40, "completion_tokens": 16, "total_tokens": 56}


class ScriptedEndpoint(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _json(self, obj: dict) -> None:
        data = json.dumps(obj, sort_keys=True).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802 -- the name http.server calls
        self._json({"object": "list", "data": [{"id": MODEL, "object": "model"}]})

    def do_POST(self) -> None:  # noqa: N802 -- the name http.server calls
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        if not self.path.endswith("/chat/completions"):
            self.send_error(404)
            return
        head = {"id": "chatcmpl-scripted", "created": 0, "model": MODEL, "system_fingerprint": "fp_scripted_endpoint"}
        if not body.get("stream"):
            message = {"role": "assistant", "content": ANSWER}
            choice = {"index": 0, "finish_reason": "stop", "message": message}
            self._json({**head, "object": "chat.completion", "choices": [choice], "usage": USAGE})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        chunk = {**head, "object": "chat.completion.chunk"}
        events = [
            {**chunk, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]}
        ]
        events += [
            {**chunk, "choices": [{"index": 0, "delta": {"content": word + " "}, "finish_reason": None}]}
            for word in ANSWER.split(" ")
        ]
        events.append({**chunk, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": USAGE})
        for event in [json.dumps(e, sort_keys=True) for e in events] + ["[DONE]"]:
            line = f"data: {event}\n\n".encode()
            self.wfile.write(b"%x\r\n%s\r\n" % (len(line), line))
            self.wfile.flush()
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 -- the signature http.server gives
        return


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 0), ScriptedEndpoint)
    print(server.server_port, flush=True)
    server.serve_forever()
