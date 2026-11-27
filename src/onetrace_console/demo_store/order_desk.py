"""P13 and P14, one request across two services: an order desk that asks a pricing service for a quote, each recorded
as its own pipeline, linked as onetrace 0.8's cross-service link links them (`onetrace.link`).

    P13, the order desk:      take_order --> price_quote --> confirm
                                                 |
                                                 | onetrace-parent, onetrace-child
                                                 v
    P14, the pricing service:            look_up --> quote

`price_quote` sends the pricing service a request with the step's `onetrace-parent` header (`ot.outgoing_headers`);
the pricing service starts its run with that parent (`link.incoming`), so its record names the desk's run, step and
origin, and answers with its own run and head (`onetrace-child`), which the desk's step records as its call
(`ctx.child`). The pricing service runs on a thread of its own, so its run is its own, as another service's would be,
and not nested in the desk's.

The runs: one request whose two records agree; and one where the desk's quote is checked against a price list the
pricing service no longer holds, so the quote differs. Everything here is invented example data: nothing is sold or
priced. The records say so in their own words.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

DESK_STAGES = ["take_order", "price_quote", "confirm"]
PRICING_STAGES = ["look_up", "quote"]
EXAMPLE = "invented example data"
#: The order, a line of text: its number, the item and the quantity. Numbers as decimal strings, the form onetrace
#: keeps them in.
ORDER_LINE = "ORD-1001,example widget,3"
ORDER = {"number": "ORD-1001", "item": "example widget", "quantity": "3"}
#: The pricing service's price lists, in cents a unit, by the list's name.
PRICE_LISTS = {"2026-11": 1250, "2026-12": 1400}
VARIANTS = ("agree", "list-moved")


def order_bytes() -> bytes:
    """The order as a run keeps it: its text as a JSON string, the form onetrace keeps a text input in (as P8's)."""
    return json.dumps(ORDER_LINE + "\n").encode("utf-8")


def kept_inputs(args: dict) -> list[bytes]:
    """The bytes of every input a run keeps: the order, the desk's from its form and the pricing service's as the
    request it was sent."""
    return [order_bytes()]


def _pricing(out_dir: Path, run_id: str, headers: dict, price_list: str, answer: dict) -> None:
    """The pricing service's run, started with the parent its request names: on a thread of its own."""
    from onetrace import link
    from onetrace.emit import Instrument, Recorder

    rec = Recorder(
        out_dir,
        run_id=run_id,
        declared_stages=PRICING_STAGES,
        manifest=Path(__file__),
        policy="fail-closed",
        anchor_reason="a demo record; anchoring is not part of this demo",
        parent=link.incoming(headers),
    )

    def look_up(ctx):
        #: The request the desk sent: from outside this service's run, and kept.
        request = order_bytes()
        ctx.read_memory(request, "application/json", name="request", trust_class="externally-sourced")
        ctx.keep_declared = True
        ctx.keep_input("request", request)
        ctx.constant("data", EXAMPLE)
        ctx.constant("price_list", price_list)
        return ctx.write_json("price.json", {"unit_cents": str(PRICE_LISTS[price_list]), "list": price_list})

    def quote(ctx, price):
        ctx.read_receipt("look_up")
        ctx.constant("data", EXAMPLE)
        unit = int(ctx.read_json(price)["unit_cents"])
        answer["headers"] = link.response_headers()
        total = unit * int(ORDER["quantity"])
        return ctx.write_json("quote.json", {"total_cents": str(total), "data": EXAMPLE})

    price = rec.run_node("look_up", None, Instrument("price-list", "reader", "1.0.0", {"list": price_list}), look_up)
    rec.run_node("quote", None, Instrument("quoter", "rule", "1.0.0", {"rounding": "none"}), quote, price)
    rec.close()


def main(out_dir, pricing_dir, run_id: str, pricing_run_id: str, variant: str) -> None:
    """Record one request: the desk's run into `out_dir` and the pricing service's into `pricing_dir`."""
    import onetrace as ot
    from onetrace.emit import Instrument, Recorder

    if variant not in VARIANTS:
        raise ValueError(f"no variant {variant!r}")
    asked, held = ("2026-11", "2026-11") if variant == "agree" else ("2026-11", "2026-12")
    rec = Recorder(
        out_dir,
        run_id=run_id,
        declared_stages=DESK_STAGES,
        manifest=Path(__file__),
        policy="fail-closed",
        anchor_reason="a demo record; anchoring is not part of this demo",
    )
    data = order_bytes()

    def take_order(ctx):
        ctx.read_memory(data, "application/json", name="order", trust_class="externally-sourced")
        ctx.keep_declared = True
        ctx.keep_input("order", data)
        ctx.constant("data", EXAMPLE)
        from onetrace_console.bounded_json import load_json_bounded

        number, item, quantity = load_json_bounded(data.decode("utf-8"), "the order").strip().split(",")
        return ctx.write_json("order.json", {"number": number, "item": item, "quantity": quantity})

    def price_quote(ctx, order):
        ctx.read_receipt("take_order")
        ctx.constant("data", EXAMPLE)
        ctx.constant("price_list", asked)
        headers = ot.outgoing_headers()
        answer: dict = {}
        #: The other service, on a thread of its own: its run is not nested in this one.
        t = threading.Thread(target=_pricing, args=(Path(pricing_dir), pricing_run_id, headers, held, answer))
        t.start()
        t.join()
        ctx.child(answer.get("headers") or {})
        expected = PRICE_LISTS[asked] * int(ORDER["quantity"])
        return ctx.write_json("quote.json", {"expected_cents": str(expected), "list_asked": asked, "data": EXAMPLE})

    def confirm(ctx, quoted):
        ctx.read_receipt("price_quote")
        ctx.constant("data", EXAMPLE)
        return ctx.write_json("confirmation.json", {"confirmed": True, "data": EXAMPLE})

    order = rec.run_node("take_order", None, Instrument("order-desk", "reader", "1.0.0", {"form": "web"}), take_order)
    quoted = rec.run_node(
        "price_quote",
        None,
        Instrument("pricing-client", "service", "1.0.0", {"service": "pricing"}),
        price_quote,
        order,
    )
    rec.run_node("confirm", None, Instrument("order-desk", "rule", "1.0.0", {}), confirm, quoted)
    rec.close()
