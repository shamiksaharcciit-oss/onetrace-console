"""An agent's identity on the run page, beside the agent tree (the `agent_identity` member's `entra-agent-id` profile).

A receipt's `agent_identity` member is what the agent's recorder stated: its tenant, its own object id, its app id and
the blueprint it was made from (for audit only). The agent never reads its own token, so a receipt's identity is always
**stated**. **Verified** comes only from a cross-check against onedoor's decision export, which no released verifier
makes yet: until one does, the page shows "Identity stated" and nothing else.

1. An agent's step whose receipt carries the member shows "Identity stated", with the tenant, the agent, its app id
   and its blueprint (for audit only) beside it, each as the record states it.
2. Nothing a receipt says makes it "verified": a member that claims so still reads "Identity stated".
3. A person the agent acted for is never named on the page: "acting for a user" stands in for them.
4. A profile this console doesn't read is said so, and none of its fields is drawn.
5. A step with no member shows no identity.
6. For when a cross-check arrives (`identity_chip.state` and `identity_chip.drawn`, given its result; never by the
   page in 1.4): agrees reads "Identity verified"; contradicts reads FAIL, naming both identities; could not check,
   or no result, reads "Identity stated".

Values are documentation-style GUIDs: no real tenant, identity or token.
"""

from __future__ import annotations

import importlib.util
import re
from html import unescape

import pytest

TENANT = "aaaabbbb-0000-cccc-1111-dddd2222eeee"
AGENT = "00001111-aaaa-2222-bbbb-3333cccc4444"
APP = "11112222-bbbb-3333-cccc-4444dddd5555"
BLUEPRINT = "22223333-cccc-4444-dddd-5555eeee6666"
USER = "33334444-dddd-5555-eeee-6666ffff7777"
OTHER = "44445555-eeee-6666-ffff-7777aaaa8888"
MEMBER = {
    "profile": "entra-agent-id",
    "issuer": f"https://login.microsoftonline.com/{TENANT}/v2.0",
    "tenant": TENANT,
    "subject": AGENT,
    "more": {"azp": APP, "xms_par_app_azp": BLUEPRINT},
    "source": "configuration",
}


def _steps(member: dict | None) -> list[dict]:
    """One agent's run under its executor, its receipt carrying `member` (where given)."""
    receipt = {"agent_run": {"step": "agent#quoter.1", "agent": "quoter", "parent": {"executor": "executor#quoter.1"}}}
    if member is not None:
        receipt["agent_identity"] = member
    return [{"file": "receipts/05-agent.json", "receipt": receipt}]


def _identity(member: dict | None) -> list[str]:
    """The agent's identity as the run page's agent tree draws it: the text of each identity element, in order."""
    from onetrace_console import agent_runs

    section = agent_runs.run_section(_steps(member), [])
    return [
        " ".join(unescape(re.sub(r"<[^>]+>", " ", m)).split())
        for m in re.findall(r'<span data-identity="[a-z]+">(.*?)</span><!-- identity -->', section, re.S)
    ]


def test_an_agent_s_step_shows_identity_stated_with_what_its_record_states(examined):
    got = _identity(MEMBER)
    examined(1, "an agent's identity")
    assert got == [
        f"Identity stated tenant {TENANT} · agent {AGENT} · app {APP} · blueprint {BLUEPRINT} (for audit only)"
    ]


def test_nothing_a_receipt_says_makes_it_verified(examined):
    claims = {**MEMBER, "verified": True, "state": "verified", "source": "the grant"}
    got = _identity(claims)
    examined(1, "a member that claims to be verified")
    assert [g.split(" tenant ")[0] for g in got] == ["Identity stated"]


def test_a_person_the_agent_acted_for_is_never_named(examined):
    got = _identity({**MEMBER, "on_behalf_of": {"oid": USER, "tid": TENANT}})
    examined(1, "an agent acting for a user")
    assert got == [
        f"Identity stated tenant {TENANT} · agent {AGENT} · app {APP} · blueprint {BLUEPRINT} (for audit only)"
        " · acting for a user"
    ]
    assert USER not in " ".join(got)


def test_a_profile_this_console_doesn_t_read_is_said_so_and_none_of_its_fields_drawn(examined):
    got = _identity({**MEMBER, "profile": "another-profile/2"})
    examined(1, "an unknown profile")
    assert got == ["Identity stated in a profile this console doesn't read: another-profile/2"]


def test_a_step_with_no_member_shows_no_identity(examined):
    got = _identity(None)
    examined(1, "a step with no identity")
    assert got == []


@pytest.mark.parametrize(
    ("result", "state"),
    [(None, "stated"), ("could not check", "stated"), ("agrees", "verified"), ("contradicts", "fail")],
)
def test_a_cross_check_s_result_sets_the_state_when_one_exists(result, state, examined):
    assert importlib.util.find_spec("onetrace_console.identity_chip") is not None
    from onetrace_console import identity_chip

    cross = None if result is None else {"result": result, "subject": OTHER}
    examined(1, "a cross-check result")
    assert identity_chip.state(MEMBER, cross) == state


def test_a_contradicting_cross_check_reads_fail_naming_both_identities(examined):
    assert importlib.util.find_spec("onetrace_console.identity_chip") is not None
    from onetrace_console import identity_chip

    drawn = identity_chip.drawn(MEMBER, {"result": "contradicts", "subject": OTHER})
    text = " ".join(unescape(re.sub(r"<[^>]+>", " ", drawn)).split())
    examined(1, "a contradicting cross-check")
    assert 'data-identity="fail"' in drawn and 'data-chip="fail"' in drawn
    assert text.endswith(f"identity stated {AGENT}, onedoor's {OTHER}")


def test_an_agreeing_cross_check_reads_identity_verified(examined):
    assert importlib.util.find_spec("onetrace_console.identity_chip") is not None
    from onetrace_console import identity_chip

    drawn = identity_chip.drawn(MEMBER, {"result": "agrees", "subject": AGENT})
    examined(1, "an agreeing cross-check")
    assert " ".join(unescape(re.sub(r"<[^>]+>", " ", drawn)).split()).startswith("Identity verified tenant")
