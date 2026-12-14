Fixtures for the console's replay-inputs test (contract 0.1.2). Data only; nothing here is code.
claims-record-events.json         the events of a real growth record (the claims workload, scripted drafts)
inputs-tools-are-privileges.json  that record's replay inputs, derived as govern() derives them for the Agent Framework adapter
inputs-tools-not-privileges.json  the same policy derived the other way (a wider ceiling for the grown type)
Expected, with the pinned checker (oneloop_verify.replay_fixture):
  record + tools-are-privileges  -> ok
  record + tools-not-privileges  -> refused, post_digest_mismatch, at the first grown component's spawn
