"""P13 and P14, one request across two services (`demo_store.order_desk`): the order desk's step asks the pricing
service for a quote, each recorded as its own pipeline; the desk's step records the call, naming the pricing run and
the head it returned, and the pricing run's link names the desk's run, its step and the request's origin;
onetrace-verify, given both runs' folders, finds them match from either side."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from onetrace_console.demo_store import order_desk


@pytest.fixture
def request_of(tmp_path):
    def record(variant: str) -> tuple[Path, Path]:
        desk, pricing = tmp_path / f"desk-{variant}", tmp_path / f"pricing-{variant}"
        order_desk.main(desk, pricing, f"desk-{variant}", f"pricing-{variant}", variant)
        return desk, pricing

    return record


def _receipts(folder: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((folder / "receipts").glob("*.json"))]


@pytest.mark.parametrize("variant", order_desk.VARIANTS)
def test_the_desk_s_step_names_the_pricing_run_and_the_pricing_run_names_the_desk(request_of, variant, examined):
    desk, pricing = request_of(variant)
    steps = [r["stage"]["name"] for r in _receipts(desk)]
    assert steps[: len(order_desk.DESK_STAGES)] == order_desk.DESK_STAGES
    (call,) = next(r for r in _receipts(desk) if r["stage"]["name"] == "price_quote")["calls"]
    examined(1, "call")
    assert call["status"] == "head returned" and call["child_run"] == f"pricing-{variant}"
    link = _receipts(pricing)[0]["parent_link"]
    assert (link["run"], link["stage"], link["origin"]) == (f"desk-{variant}", "price_quote", f"desk-{variant}")


def test_the_two_services_are_two_pipelines(request_of):
    desk, pricing = request_of("agree")
    declared = [_receipts(f)[0]["coverage"]["declared_stages"] for f in (desk, pricing)]
    assert declared[0][: len(order_desk.DESK_STAGES)] == order_desk.DESK_STAGES
    assert declared[1][: len(order_desk.PRICING_STAGES)] == order_desk.PRICING_STAGES


def test_onetrace_verify_finds_the_linked_runs_match_from_either_side(request_of, examined):
    from tests.console_scripts import required_script

    desk, pricing = request_of("list-moved")
    verify = str(required_script("onetrace-verify"))
    for one, other in ((desk, pricing), (pricing, desk)):
        got = subprocess.run([verify, str(one), "--linked-run", str(other)], capture_output=True, text=True)
        assert got.returncode == 0, got.stdout[-2000:]
        assert "[PASS   ] linked runs match" in got.stdout
    examined(2, "sides checked")
