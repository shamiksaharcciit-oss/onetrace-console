# Runs whose step lists differ: where they come from

Recorded on 10 December 2026 for the comparison's step lists. Each pairs with a run that takes one more step.

The Agent Framework and LangGraph runs that take one step fewer are not kept here: tests/test_step_lists_first.py
records them when it runs, through each example's variant (`no-surcharge`, `no-memory-write`), in the environment
named for that example (`ONETRACE_DEMO_AGENT_FRAMEWORK_PYTHON`, `ONETRACE_DEMO_LANGGRAPH_PYTHON`), and skips where none
is named; the whole suite names both. Each pairs with a kept run: tests/fixtures/agent_framework/afwf-good, and the
demo's pzz-73-langgraph-claim-good.

| Run | Recorded by | Pairs with | The step in one run only |
|---|---|---|---|
| hermes-pair-1, hermes-pair-2 | onetrace 0.11.0's Hermes plugin, through tools/record_hermes_fixtures.py (r12/hermes-h0h1, cb809d18) | each other | none: the same steps, each one onetrace 0.11 could not check (a declared boundary) |
| hermes-children-1, hermes-children-2 | onetrace 0.11.0's Hermes plugin, through tools/record_hermes_fixtures.py (r12/hermes-h0h1, cb809d18) | each other | the second child agent, in hermes-children-2 only |

The Hermes runs are copies of tests/fixtures/hermes/children-1, children-2, pair-1 and pair-2 on r12/hermes-h0h1, which this branch
does not hold; once both branches are in one tree, one copy can go. Each run is intact by onetrace-verify 0.11.0. The
data is invented example data; no model was called and nothing left the machine.
