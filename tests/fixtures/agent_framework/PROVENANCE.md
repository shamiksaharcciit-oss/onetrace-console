# The Agent Framework runs: where they come from

Three runs recorded on 9 December 2026 by `examples/agent-framework-demo/app.py`, a Microsoft Agent Framework
workflow of two agents (quoter, then checker) with two tools, run through the framework's own `Workflow.run` and its
OpenAI-compatible chat client against a stub model the app served on 127.0.0.1. No model was called and nothing left
the machine. Recorded by onetrace-auto 0.11.0 with Microsoft Agent Framework 1.27.0, agent-framework-openai 1.18.2 and
openai 3.66.0, the versions requirements-demo-agent-framework.lock pins; each found intact by onetrace-verify 0.11.0
(8 stages: model call 3, tool call 2, the agents' 2). The values are invented example data.

| Run | Variant | Quote | Checker |
|---|---|---|---|
| afwf-good | good | 13.20 EUR | approved |
| afwf-rate-changed | rate-changed | 21.30 EUR | referred |
| afwf-ceiling-changed | ceiling-changed | 13.20 EUR | referred |

To record them again: install the lock into an environment of its own, then
`python tools/record_agent_framework_demo.py <that environment's python> <a new folder>`.
