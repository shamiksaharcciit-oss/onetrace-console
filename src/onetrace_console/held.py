"""Features built for 1.2 and held in this build: switched off, and unreachable. Each is a constant, read once when the
console starts; no setting, page, route or request turns one on. Their code stays, so a later build can take them.

- `RULE_BROKEN`, "Rule broken": a fourth verdict, where every failed row of a check is about what the run did. Off:
  no check reads so, and no state, chip, count, list, attention reason or incident rule of it is drawn. A run reads as
  it did in 1.1.
- `CHILD_LINKS`, a child agent's run linked to the run and step that started it, in one process. Off: the in-process
  link is not read, so no page says "Started by", lists the runs a step started, or draws their tree.
"""

from __future__ import annotations

RULE_BROKEN = False
CHILD_LINKS = False
