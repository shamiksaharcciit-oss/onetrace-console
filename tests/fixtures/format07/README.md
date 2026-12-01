# Runs in a later 0.x format minor

The runs `tests/test_format_07_later_minor.py` reads. Each is the public tiny demo
(`examples/tiny/pipeline_decorated.py` as released in onetrace 0.10.0), recorded by onetrace 0.10.0 from PyPI; nothing
in it comes from unreleased code. Their bytes are kept as delivered: every digest covers them.

- `runs/demo-0.6/`: the run as recorded, format 0.6 (`stage-receipt/0.6`, `stage-receipt-chain/0.6`).
- `runs/demo-0.7/`: the same run with its format strings set to 0.7, every digest, link and chain head recomputed;
  nothing else changed.
- `runs/demo-0.7-approval/`: `demo-0.7` with one decision entry added to its first stage's receipt
  (`receipts/01-document-in.json`): a decision reference with synthetic values, and a member this console doesn't
  know, `approval_presented`, with a made-up digest in that member's form. It carries no constant of any real packet
  format.
