onedoor's decision vectors with non-ASCII text, copied byte for byte as received (12 December 2026), each pinned by
its sha256 (SHA256SUMS here, and the test that reads them). Not edited, ever: a change is a new file.

- decision_digests_non_ascii.json, onedoor 0.13.1, sha256
  dca60ddd59038793a0e6f803fbaa11d1b9a32885c54f381c58b02f2955219bbd
- decision_digests_non_ascii_0132.json, onedoor 0.13.2, sha256
  c0e6d3a785e20d7a2064da3ad7ff40f2972455d92d664acf61eba61d2e3c357d

Source: onetrace's wip/0.12 at 78afa578411b154046b608a9892898126289bc8c, each file byte-identical to that commit's
copy: tests/onedoor_vectors/decision_digests_non_ascii.json (last changed by
ada69260dfa783bffcd5e5fb22fee4c3d72174cf) and tests/onedoor_vectors/decision_digests_non_ascii_0132.json (added by
c306367aa8a48975966b56b5f3e0ecc66cc1a94d). Five rows each: an ASCII control, the euro sign, an accented letter, an
emoji in the BMP and a character outside it, each with the reference whose decision_digest onedoor's own code
computed. Request ids and the decide key's fingerprint are made up.

Read by the partly-checked tests: onetrace-verify 0.11 can't check a row with non-ASCII text, so the console marks it
"not checked", never verified or tampered.
