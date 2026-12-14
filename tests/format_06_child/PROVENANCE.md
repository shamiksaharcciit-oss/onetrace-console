# Child agents started in their parent's process: where these runs come from

**Hand-built fixtures.** No Hermes Agent ran, and every value is invented. They stand in until runs recorded through the
Hermes plugin of onetrace 0.12 replace them: no released plugin writes these links yet.

`child-parent/`, `child-research/` and `child-pricing/` were recorded by `tools/make_child_runs.py` running
`tools/onetrace_runs/child_agent.py`, which calls onetrace's Recorder directly, with the step names and kinds the plugin
uses. `MADE.json` names the versions. onetrace 0.11.0 and onetrace-verify 0.11.0 were installed from their release files by
the sha256s in `requirements.lock`.

The parent's two `hermes.subagent` steps each record the child they started (`calls_in_process`), and each child's first
receipt names the parent's run and step (`parent_link_in_process`). onetrace-verify 0.11.0 passes each run, and finds both
links match where it is given all three.
