# The Hermes runs: where they come from

Seven runs recorded on 10 December 2026 by tools/record_hermes_fixtures.py, with onetrace 0.11.0's own Hermes Agent
plugin (`onetrace.hermes._plugin.HermesRecorder`) and no Hermes installed: the plugin was given the hook calls Hermes
makes, with the payload keys it reads, under telemetry schema `hermes.observer.v1`. Values are kept by digest, as the
plugin keeps them by default. The data is invented example data; no model was called and nothing left the machine.
Each run is found intact by onetrace-verify 0.11.0.

| Run | Recorded by | What it holds |
|---|---|---|
| turn-five-kinds | onetrace 0.11.0's Hermes plugin | one turn: a model call, an approval (allowed once), the tool call it gated, a child agent, a wait for a person (answered), a second model call |
| turn-child | onetrace 0.11.0's Hermes plugin | the child agent's own turn: one model call |
| turn-refused | onetrace 0.11.0's Hermes plugin | one turn: a model call, an approval refused, the tool call it gated, blocked |
| pair-1, pair-2 | onetrace 0.11.0's Hermes plugin | two equal turns, the same in every way but Hermes' ids: a model call, then the tool call it asked for |
| children-1, children-2 | onetrace 0.11.0's Hermes plugin | two turns, the same but for their child agents: one, then two (each child's own turn is not kept) |

To record them again: `python tools/record_hermes_fixtures.py <a new folder>`, in an environment with onetrace 0.11.0.

Each is to be recorded again with onetrace 0.12's Hermes plugin, alongside the demo's new recording.
