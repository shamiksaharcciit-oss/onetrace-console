"""A run's receipt chain: `runs/<key>/chain.html`, a page of the run's own, unsealed, linked from its receipt page.

Each receipt in the order the record lists them (MANIFEST.json's `chain`), with its stage, its file and its digest as
the manifest records it; the receipt it names as the one before it (its `prev`), as a link to that receipt where one
here has that digest, and said in words where none does; and onetrace-verify's rows for it, as the verifier wrote them,
whatever their result. The page computes no digest and decides nothing: the verifier checks the chain, and its rows
say what it found.
"""

from __future__ import annotations

from onetrace_console.store import Store, StoredRun
from onetrace_console.words import escape

PAGE = "chain.html"
TITLE = "The receipt chain"
LEAD = (
    "Each receipt in the order the record lists it, with its digest as the record's manifest gives it, the receipt it "
    "names as the one before it, and the verifier's rows for it as onetrace-verify wrote them. The console computes "
    "no digest here: the verifier checks the chain."
)
FIRST = "names none: the first receipt"
NOT_HELD = "names {digest}, a receipt this record does not hold"
NAMES = "names receipt {index} ({stage})"
NO_ROWS = "The verifier wrote no row for this receipt."
#: The fold's one line, before how many rows read each result.
ROWS_SUMMARY = "The verifier's rows for this receipt"
ROWS_UNREAD = "The check report could not be read, so the verifier's rows can't be shown."
NOT_A_RECEIPT = "this record holds no readable receipt at this file"
RECORD = 'Download <a href="{href}" download>this run\'s record</a> to check the chain yourself with onetrace-verify.'
#: The close receipt (format 0.4): not a step, so said apart, after the steps' receipts, as the format's reading rule
#: and the console's other pages set it aside; each of its lines begins with a dash.
CLOSE_HEAD = "The close receipt"

CSS = """
.cp[data-view=chain] ol.chain{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:minmax(0,1fr);
  gap:10px}
.cp[data-view=chain] ol.chain>li{display:block}
.cp[data-view=chain] [data-section=rows],.cp[data-view=chain] [data-section=close-receipt]{min-width:0}
.cp[data-view=chain] .scroll-x{max-width:100%;overflow-x:auto}
.cp[data-view=chain] ol.chain>li,.cp[data-view=chain] [data-section=close-receipt]{background:var(--surface);
  border:1px solid var(--line);border-radius:var(--r-card);padding:12px 16px;min-width:0}
.cp[data-view=chain] [data-section=close-receipt]{margin:10px 0 0}
.cp[data-view=chain] ol.chain>li:target{outline:2px solid var(--accent);outline-offset:2px}
.cp[data-view=chain] ol.chain h2,.cp[data-view=chain] [data-section=close-receipt] h2{font-size:var(--fs-body);
  margin:0 0 6px}
.cp[data-view=chain] p{margin:4px 0;overflow-wrap:anywhere}
"""


def _row_line(row: dict) -> str:
    from onetrace_console.viewer.report import _text_line

    return _text_line(row)


def _rows_block(file: str, rows: list[dict], rows_read: bool, *, close: bool = False) -> str:
    """The verifier's rows for one receipt, as the receipt page quotes the verifier's output: in its own block, each
    row whole up to the viewer's cap."""
    from onetrace_console.viewer.page import _escape_rows
    from onetrace_console.words import scroll_region

    if not rows_read:
        return f"<p>{'— ' if close else ''}{escape(ROWS_UNREAD)}</p>"
    mine = [r for r in rows if str(r.get("name", "")).startswith(f"{file}: ")]
    lines = [_row_line(r) for r in mine]
    if not lines:
        return f"<p>{'— ' if close else ''}{escape(NO_ROWS)}</p>"
    from onetrace_console import page_cards

    return page_cards.fold(
        "— the close receipt's rows" if close else ROWS_SUMMARY,
        scroll_region(
            f'<pre class="term" data-section="verifier-output">{_escape_rows(chr(10).join(lines))}</pre>',
            "— the close receipt's rows, scroll" if close else "The verifier's rows for this receipt, scroll",
            "chain-rows",
        ),
        kind="chain-rows",
    )


def chain_body(chain: list[dict], receipts: dict[str, dict], *, rows: list[dict], rows_read: bool) -> str:
    """The list: `chain`, the manifest's entries ({index, stage, file, digest}); `receipts`, each held receipt by its
    file; `rows`, the verifier's rows, `rows_read` False where its report could not be read."""
    from onetrace_console.viewer.page import FINGERPRINT_SHOWN, fingerprint_html
    from onetrace_console.viewer.record import is_close

    by_digest: dict[str, dict] = {}
    items, closing = [], ""
    for entry in chain:
        if not isinstance(entry, dict):
            continue
        index, stage = str(entry.get("index", "")), str(entry.get("stage", ""))
        file, digest = str(entry.get("file", "")), str(entry.get("digest", ""))
        receipt = receipts.get(file)
        named = receipt.get("prev") if isinstance(receipt, dict) else None
        earlier = by_digest.get(named) if isinstance(named, str) else None
        #: A digest shown short has its whole value beside it, in the line's title.
        whole = ""
        if not isinstance(receipt, dict):
            words, href = NOT_A_RECEIPT, ""
        elif not named:
            words, href = FIRST, ""
        elif earlier is not None:
            words, href = NAMES.format(index=earlier["index"], stage=earlier["stage"]), f"#receipt-{earlier['index']}"
        else:
            words, href = NOT_HELD.format(digest=str(named)[: len("sha256:") + FINGERPRINT_SHOWN] + "…"), ""
            whole = str(named)
        if is_close(receipt):
            #: Each line says what it is of, or begins with a dash: the close receipt's lines, read apart.
            short = digest[: len("sha256:") + FINGERPRINT_SHOWN] + "…" if digest.startswith("sha256:") else digest
            before = f"— before it: {words}"
            closing = (
                f'<section data-section="close-receipt" id="receipt-{escape(index, quote=True)}">'
                f"<h2>{escape(CLOSE_HEAD)}</h2>"
                f"<p>— its file, {escape(file)}</p>"
                f'<p title="{escape(digest, quote=True)}">— its digest, {escape(short)}</p>'
                + (
                    f'<p><a href="{escape(href, quote=True)}">{escape(before)}</a></p>'
                    if href
                    else f'<p title="{escape(whole, quote=True)}">{escape(before)}</p>'
                )
                + _rows_block(file, rows, rows_read, close=True)
                + "</section>"
            )
        else:
            prev = (
                f'<a href="{escape(href, quote=True)}">{escape(words)}</a>'
                if href
                else f'<span title="{escape(whole, quote=True)}">{escape(words)}</span>'
                if whole
                else escape(words)
            )
            items.append(
                f'<li id="receipt-{escape(index, quote=True)}" data-receipt>'
                f"<h2>Receipt {escape(index)} · <code>{escape(stage)}</code></h2>"
                f'<p>File <code data-words="record">{escape(file)}</code></p>'
                #: A fold is a box of its own: never inside a paragraph.
                f"<div data-digest>Digest {fingerprint_html(digest, words='record')}</div>"
                f"<p data-prev>Before it: {prev}</p>"
                f'<div data-section="rows">{_rows_block(file, rows, rows_read)}</div>'
                "</li>"
            )
        if digest:
            by_digest.setdefault(digest, {"index": index, "stage": stage})
    return f'<ol class="chain">{"".join(items)}</ol>{closing}'


def render_chain(run: StoredRun, store: Store, *, generated_at: str) -> str:
    """The whole page, its frame empty for the server to fill as it does every unsealed page's."""
    from onetrace_console.bounded_json import load_json_bounded
    from onetrace_console.home import _envelope
    from onetrace_console.info_mark import rows_of
    from onetrace_console.receipt_page import _crumbs
    from onetrace_console.render import _document
    from onetrace_console.stage_pages import _files, _read, _receipts

    try:
        manifest = load_json_bounded(
            (_read(_files(run, store), store, "MANIFEST.json") or b"{}").decode("utf-8"), "MANIFEST.json", "show"
        )
    except (ValueError, UnicodeDecodeError, RecursionError):
        manifest = {}
    chain = manifest.get("chain") if isinstance(manifest, dict) else None
    receipts = {r["file"]: r["receipt"] for r in _receipts(run, store)}
    envelope = _envelope(run, store)
    rows_read = isinstance(envelope, dict) and isinstance(envelope.get("rows_json"), dict)
    body = chain_body(chain if isinstance(chain, list) else [], receipts, rows=rows_of(envelope), rows_read=rows_read)
    from onetrace_console.words import generated_footer, record_href

    crumbs = _crumbs(run, store).replace("/ Receipt</p>", "/ Receipt chain</p>")
    record = RECORD.replace("{href}", escape(record_href(run), quote=True))
    return _document(
        TITLE,
        f'<div class="cp" data-view="chain">{crumbs}<h1>{escape(TITLE)}</h1><p>{escape(LEAD)}</p>'
        f'<p data-section="record">{record}</p>{body}{generated_footer(generated_at)}</div>',
    )
