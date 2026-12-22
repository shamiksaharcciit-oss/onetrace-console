# tests/fixtures/agent_run_08: one Agent Framework run in format 0.8, with `agent_run`, and its 0.12 rows

- `run/`: the demo's good run (`afwf-good`), recorded on 16 Dec 2026 by `tools/record_agent_framework_demo.py` from
  examples/agent-framework-demo/app.py, with agent-framework-core 1.27.0 and onetrace's 0.12 release candidate,
  installed by hash from the build lane's wheels (fe815314):
  onetrace 0.12.0 `b634bcd73746c5bbb59a85f963b4dca15b479a709d505d642c53e59b1349ca27`,
  onetrace-auto 0.12.0 `f8a3bf815696d99f609c7da603830c6b4cfcf7842cdb8c58049b9be650720157`,
  onetrace-verify 0.12.0 `7eebb36a9238ebc82dd6f795d700f37d8c81ca850dc3696dcf5d33df40ed6546`.
  Its receipts 05 and 08 carry `agent_run` (the agents quoter and checker, each under its executor).
- `rows-0.12.json`: `python -m onetrace_verify.cli --json MANIFEST.json` in `run/`, by that onetrace-verify 0.12.0:
  `step ids are unique` and each `receipts/<file>: agent_run` row PASS.

Recorded again with 0.12's final wheels when they come (its release commit follows section F's Windows fixes).
