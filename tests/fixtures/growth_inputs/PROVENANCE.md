# Growth record and replay inputs, as received

Received 11 December 2026 as inputs-fixtures.zip, sha256
068618ca838fb22964c84307f927981323d9552bcc264d44f1e0543f2abb5410; data only, copied here unchanged, each file checked
against SHA256SUMS.txt, received with them.

- claims-record-events.json: the 17 events of a real growth record (the claims workload, scripted drafts).
- inputs-tools-are-privileges.json: its replay inputs as govern() derives them for the Agent Framework adapter.
- inputs-tools-not-privileges.json: the same policy derived the other way, a wider ceiling for the grown type.

With the pinned checker (oneloop-verify 0.2.0, and 0.2.2, the same code and fixtures with public text and a licence): the record replays ok under the first inputs, and is refused,
post_digest_mismatch, at growth-0010 under the second (tests/test_growth_copy.py).
