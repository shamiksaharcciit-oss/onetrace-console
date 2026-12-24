# onetrace-console

A local web console for runs recorded with [onetrace](https://oneproof.dev/onetrace/): every run in one place, each one checked by the verifier, and any two compared stage by stage.

The console never computes a verdict of its own. It keeps each run's files exactly as they were written, runs `onetrace-verify` and the SDK's own `diff` over them, and shows what those report. If the console and the run folder ever disagree, the folder is right.

**onedoor's decisions, beside the steps.** Where a run's steps were gated by [onedoor](https://oneproof.dev/onedoor/), the run's Authorization page lists each gated step with the decisions the run recorded for it, in the order they were made, the permit where there is one and the step's outcome, all read from the run's own files, with the verifier's own words where it found a step acting on a decision that did not permit it. It shows what the run recorded, not whether a decision was right.

## Install

```
pip install onetrace-console
```

It needs Python 3.12 or later. It installs from PyPI alone: `onetrace` 0.12.0 and `onetrace-verify` 0.12.0, with the `[crypto]` extra so signatures and anchors are checked; it takes any 0.12 release of each, and its lock holds 0.12.0. Consoles 1.1 and 1.2 pinned `onetrace` 0.11.0 and `onetrace-verify` 0.11.0, consoles 1.0 and 1.0.1 `onetrace` 0.10.0 and `onetrace-verify` 0.10.0, console 1.0's first builds `onetrace` 0.9.1 and `onetrace-verify` 0.9.1, consoles 0.9.0 and 0.9.1 `onetrace` 0.9.0 and `onetrace-verify` 0.9.0, console 0.8.0 `onetrace` 0.8.0 and `onetrace-verify` 0.8.0, console 0.7.0 `onetrace` 0.7.1 and `onetrace-verify` 0.7.1, and console 0.5.1 to 0.6.1 `onetrace` 0.6.1 and `onetrace-verify` 0.6.1. The pages' viewer ships inside the package.

onetrace-explain, with its `keyring` extra, is installed with the console and makes the Explain button on the local console's comparison page work, the extra keeping the key in your keychain: it sends nothing until you choose a model and turn Explain on in Set up Explain, then the console runs that command, which sends a packet of the comparison to the model you name, and its format is set out at [explain-format.md](https://oneproof.dev/onetrace/explain-format.md).

## Upgrading from 0.4

- Comparisons made by an earlier console keep their pages and links. The same pair compared again under 0.5.0 gets a new name, and both are kept. Since 0.5.1 the earlier page says so, and links to the newer one; a page whose pair has no newer name says nothing of it.
- An incident's page has a new address; the old address no longer answers.
- A comparison's name takes in the onetrace build that made it. A plain `pip install` names that build by the files its wheel carries, the same in every venv; an install pinned with `tools/install_pinned.py` names it by the wheel's sha256. So a pinned install and a plain one name the same comparison differently.

Every change is in [CHANGELOG.md](https://github.com/shamiksaharcciit-oss/onetrace-console/blob/v1.4.0/CHANGELOG.md).

## See it with the demo's runs

```
onetrace-console demo
```

This records the demo's runs into `onetrace-console-demo-<version>/` under the folder you start it from (each version builds its own folder; an older one there is named at start-up and never used), starts the console, loads them, stores 19 comparisons, and prints the pages' addresses. The runs come from 16 small example pipelines that ship with the console: a question-and-answer pipeline over an example shop's refund policy, the reference demo's coding agent, a support-ticket triage, a support reply drafted by a stub whose wording varies from run to run, a supplier's invoice matched against its purchase order and goods receipt to paying or holding it, each payment or hold citing the decision that allowed it, an agent whose one step calls a sub-agent's run (the sub-agent's runs are a pipeline of their own), an invoice agent whose model call proposes a payment that a decision allows or denies, keeping a note on the vendor in its memory from one run to the next, an order desk whose step asks a pricing service for a quote (one request across two services, each recorded as its own pipeline and linked), and four over physical readings: a pump's vibration to a maintenance work order, a camera frame of a bottle to a fill-level reject, a temperature logger to releasing or quarantining a shipment, and a tightening tool's wheel-bolt torques to passing a wheel or sending it to rework. The draft names the refund window in words; a later policy stage puts in the number of days. Every reading, ticket, invoice, decision and name in them is invented example data, and the demo records and compares; it controls no equipment and pays nothing. They make no network calls and use no hosted model: the embedder is a hashed bag of words, the answerer quotes the text it retrieved, and the times in the records are the times you ran it. 12 of its runs are broken on purpose when the demo is built; the read-only demo's Overview lists each one, with what was done to it and what its own page reads. The demo keeps its store and its trust file in that folder too. It runs in local mode, so it refuses to start while `ONETRACE_CONSOLE_CONFIG` is set.

![The Overview, with the demo's 66 runs from 16 pipelines](https://raw.githubusercontent.com/shamiksaharcciit-oss/onetrace-console/v1.4.0/docs/screenshots/overview.png)

Every pipeline but the reference demo's keeps the inputs its steps read from outside the run, beside their digests (the support reply keeps its ticket, and its own question by digest), so a step's page shows them and neighbours by input (below) has something to compare. Neighbours look only among runs of one configuration. The refund-policy Q&A shows them best: its 20 runs fall into two configurations of 10. The ticket triage and the invoice match each have 4 runs of one configuration, and the cold-chain release 3; the other pipelines have 2 runs or fewer of any one configuration, and the reference demo's runs keep nothing.

A read-only copy of the demo is hosted at https://demo.oneproof.dev. To try the read-only mode yourself, run `onetrace-console demo --public`.

### Building the read-only demo

`onetrace-console demo --public --build FOLDER` builds the read-only demo into a new folder and exits; the hosted copy is one such build. Three options go with it:

- `--runs-from FOLDER` takes an earlier build's runs and trust file, where that build's record vouches for every byte.
- `--explanations FOLDER` keeps the explanations under `FOLDER/explain/` of comparisons this build holds, read-only.
- `--site-links FILE` names the public site's links into the demo, one per line. A listed comparison page the build names anew (a comparison's name takes in the SDK build that made it) gets a page at its old name, "This comparison has moved", sending a reader to the page between the same two runs. A comparison link whose runs were recorded again names, after its path, the two runs it showed, and the build sends its old name to their comparison now. A listed link the build cannot place stops the build, with the link named.

## Your own runs

```
onetrace-console <runs folder>
onetrace-console <runs folder> --compare <run A> <run B>
onetrace-console <runs folder> --open
onetrace-console <runs folder> --trust <file> --tsa-cert <file> --tsa-root <file>
```

- `onetrace-console <runs folder>` loads every run folder in it: every folder holding a `MANIFEST.json`. It compares nothing unless you ask.
- A run folder is skipped, with the reason, while the others load: a run still being recorded (it holds onetrace's `.lock`), a folder that holds a link, or a folder whose `SHA256SUMS` doesn't match its files.
- Runs recorded by onetrace 0.7, in its format 0.4, open as runs in earlier formats do. Each ends with a close receipt, which is not a step: a run's steps, its counts and what it is missing read as the same run's would in format 0.3, and the check's rows about the close receipt are listed under "The close receipt".
- Runs recorded by onetrace 0.8, in its format 0.5, open as runs in earlier formats do, and the lines its check writes on what a format 0.5 run's records do not show are shown as the verifier writes them.
- Runs recorded without configuration, by onetrace-auto, open: the run page's "Recorded without configuration" shows the libraries the run hooked and their versions, the boundaries of what it saw, and each gap where a call went ahead unrecorded, in the record's own words, with onetrace-verify's own rows about them.
- Whether a run closed, and how it ended, on its head and in a column of its own in the runs list, in the words of onetrace-verify's own row: "closed: by exit", or for a run whose record holds no close receipt, "not closed: the record ends at" its last step "and holds no close". A run written before format 0.4 holds none, and reads "not closed".
- Step expectations: a run's page lists each step's declared expectations, one row each as onetrace-verify reads it (PASS, FAIL naming the value and the rule, or NOT-RUN with its reason), how many held on a line of its own, and beside them: "An expectation that holds shows the declared rule held, not that the output was right."
- Expectations declared after the run: on a local console, a run's page checks the run against an `onetrace-expectations/1` file you name, and shows onetrace-verify's rows apart from the run's own expectations, labelled "declared after the run". What was checked is kept in the console's store, never in the record.
- A tokenizer from this machine: where a model step's token can't be shown as text, a local console's step page offers a picker for `tokenizer.json` or a zip of the tokenizer's files (at most 100 MB, each zip member checked). The console keeps it only where its files hash to the record's `tokenizer.digest`, in a folder named by that digest, and Settings lists each kept tokenizer with Remove. Nothing is fetched.
- Set up Explain here: on a local console, the Set up Explain page has a form for the provider (`anthropic`, or `openai` for any OpenAI-compatible address), the model's name, `base_url` and the key. Save writes the `[model]` table of the file Explain reads, keeping every other line of it as it was, and keeps the key in this user's keychain, never in the file. The next Explain uses it; nothing to restart.
- `--compare A B` compares two of them, named by their folder names; A is the baseline.
- `--open` opens the console in your browser.
- `--port N` listens on port N, here and for `demo`. The default is 8080.

### Watching the folder

While the console runs, it reads the runs folder again every 2 seconds and takes in each new run once it has finished writing: once the run folder holds a `MANIFEST.json`, no `.lock`, and the same files at the same sizes on two reads in a row. A run still being recorded is not shown until then.

- The Overview and the list of every run say which folder is watched and when it was last read. When new runs have been taken in since the page was drawn, the page says so, with a link to show them; it doesn't reload by itself.
- A run is taken in once. If its folder changes afterwards, the stored copy stays as it was recorded and the page says the folder now differs; a run folder deleted afterwards stays in the store, with a note that it is no longer in the folder.
- Started on a folder with no finished run in it, the console waits for one. `--compare A B` naming a run folder that isn't there yet waits too, and the comparison is made when both have arrived.
- The folder is read by polling, the same way on Windows, macOS and Linux.
- `--watch-interval N` reads it every N seconds instead. `--no-watch` reads it once, at start, and not again; a folder with no run folder in it is then refused.

### Signing and anchoring

- `--trust FILE` names the signing keys you trust, in an `onetrace-trust/0.1` file. A run signed with one of them reads "Signed by a known recorder: Yes", with that key's label from the file. Without `--trust`, a signed run reads "Signed, key not trusted".
- `--tsa-cert FILE` and `--tsa-root FILE` name the RFC 3161 time-stamp authority you trust and the root its certificate chains to. They go together; `--tsa-root` may be given more than once. With them, a run's anchor is checked, and "Committed by a known time" reads Yes when the check holds. Without them, an anchored run reads "Couldn't check", and the page names the two options to add.
- Every check runs with these files, and a stored check records which ones it ran with. Started again with the same files, nothing is checked again; with different ones, every run is.
- A file that can't be read is refused at start, with how to fix it.

![One run's page: what was checked, and the verifier's result](https://raw.githubusercontent.com/shamiksaharcciit-oss/onetrace-console/v1.4.0/docs/screenshots/run.png)

![A comparison of two runs, with the first stage that changed](https://raw.githubusercontent.com/shamiksaharcciit-oss/onetrace-console/v1.4.0/docs/screenshots/comparison.png)

## What it shows

- **Each run:** the verifier's result and every row it reported, the run's stages, and its receipt, including whether it is signed and anchored.
- **Gated steps:** where a run declares a gated step or cites a decision, "Action authorized, effect confirmed" gives the combined result of onetrace-verify's `decisions:` rows (any FAIL is No, all PASS is Yes, otherwise couldn't check), their counts, each row that is not PASS by name, and a link to the run's Gated steps section.
- **A run's Authorization page:** where a run declares a gated step or cites a decision, its Authorization page has one row per gated step, from the record as onetrace 0.5 to 0.8 writes it: the step, its decision references, its decisions as recorded in call order (`permit`, `deny`, `propose`), the permit if one was recorded, and the step's outcome as recorded, with onetrace-verify's own words where it read the step as acting on a decision that did not permit it. Below it are the verifier's `decisions:` rows. The page shows what the record holds, not whether a decision was right. A run with no gated step reads "No records".
- **Two runs compared:** the stage-by-stage comparison `onetrace diff` produces, and the text that changed, as the SDK reports them.
- **The kind of difference:** above a comparison's short answer, one line says what kind of thing differs at the first difference, from the records: the step's own inputs; a model call on equal inputs, in the comparator's groups (model identity, engine settings, sampling settings, the output alone), with a batch context that differs said as the comparator's could-not-compare; a decision step, with both verdicts and the policy version where both runs' decisions are in a held decision export; or an output that was not kept. A tool call is not among them: the records name no tool call, so this console names none. The line names what differs, never what produced it.
- **JSON outputs, by member:** where both runs kept a step's output, its text diff shows it on both sides, and both read as JSON, the members that differ are listed under its lines by path (JSON Pointer), added, removed or changed, an object's by name and an array's by position. A number is kept as written. A value longer than 200 characters is shown by its digest, and after 200 members the list says how many more. Where either side is not JSON, the text diff stands alone. It shows members, not what they mean.
- **Noise fields:** a pipeline's page links its noise fields, `/pipelines/<label>/noise`, where an admin marks fields of a step's JSON output as noise (a timestamp, a request id); a comparison's first difference that matters passes over a step that differs only there, its settings, outcome and outputs otherwise the same, and shows both it and the record's own first difference. Marking noise adds the first difference that matters beside the record's; the headline, every step's verdict, the record and every check stay as they are.
- **The first run to leave the reference:** each pipeline's page links to a page that walks its runs in recorded order, by the recorder's clock (each run's earliest recorded step start), each read as onetrace's verdict against the pipeline's current reference. For each step, the first run whose word there is output differs, setting differs or input differs after a run that read as the reference, beside that run: their comparison, with the kind line at that step, where the console holds it, and otherwise the pair to compare. Asked with a time, the first run recorded after it whose verdict is diverged. A run with no verdict, or whose records could not be checked, is a gap, shown as one and never as the reference; with no reference, the page says so and walks nothing. It names the first recorded run that differed: runs not recorded are not seen. On the public demo it reads what the build kept and runs nothing.
- **A run's configuration against the reference run:** on a run's page, beside "What changed?", its configuration step by step against the reference run: the run the pipeline's current sealed reference was made from, named with the reference's seal and linked. Per step, "configuration same", or "configuration differs" naming each item that differs with both values: the configuration fingerprint, the declared settings, the code fingerprint, each model-call record's identity, engine settings and sampling settings, and the policy version behind each decision where both runs' decision rows are held. An item one record lacks reads "not recorded", never "same". Inputs and outputs are not compared. Where the pipeline has no reference yet, the section says so and compares nothing. A configuration difference is a fact about the records, not a reason for any output, and equal configuration does not mean an equal environment.
- **Counts:** the Overview opens with its four count cards; every number says what it counts and links to the exact runs behind it.
- **Span context:** a run's traceparent, trace id and span id are pointers into the app's own tracing tool. Where the console's configuration file names one, as `"tracing": {"link": "https://your-tool.example/trace/{trace_id}?span={span_id}"}`, each trace id links to it there; the console builds the link and never calls it. A public console links to none.
- **A step's spans:** where the app's own OTLP/JSON export is given as `traces/<run folder>.json`, a step's page shows the spans under the span it ran inside, joined by the trace context onetrace recorded, as a timing waterfall: model, tool and HTTP calls, with their models, tokens, retries, status and events. Where the spans and the record name the same thing (the model, the step's times), a line says whether they agree; the rest is the app's own report, not checked by onetrace, and a span difference changes no verdict.
- **Spans at the first difference:** on a comparison's page, both runs' spans at the first-difference step side by side, with their differences ranked as facts from the app's traces (a status error, then retries, a model, a span on one side only, tokens, time). A span difference is not a verdict and changes none.
- **Logits rows at the first difference:** where both runs' model calls at the first differing step kept an L3 capture (onetrace 0.7's model-call record 1.1, self-hosted vLLM), a comparison's page gives the first token whose logits-row digest differs, the first whose chosen token differs, and how many positions before it had a changed row and the same token, with each capture as recorded beside it: its level, digest method, model runner and batch-invariant mode. Only delivered tokens are compared. A pair where one run has L3 and the other doesn't, or whose digest methods differ, is not comparable; records that don't verify show no position. With batch-invariant mode off, a changed digest can come from how requests were batched, not from the model. A digest difference is not a verdict and changes none.
- **Candidates at the first difference:** where both runs' model calls kept an L2 capture, at the first token whose choice differs a comparison's page says whether each run's token is among the other's top-k there and its rank ("the candidate's token was the baseline's 2nd candidate"), or that it is not, with k as recorded. A self-hosted call shows ids; a hosted one, on a local console, the candidates' text, labelled as the provider returned it. A public console shows ranks only. Mixed levels or a differing k are not comparable. Where sampling was not greedy, a token outside the other run's top-k can come from sampling alone. A rank is not a verdict and changes none.
- **Close calls:** on a model step whose capture holds candidates with log-probabilities (onetrace's hosted form), the step's page flags the positions where the chosen token's lead over the runner-up is at most `close_call_margin` (a console setting in nats, default 1.0), with the first such position and a count: "“no” was chosen; “yes” was the 2nd candidate, 0.30 behind; 3 close calls in this output". A self-hosted capture holds ids only, so it reads "no log-probabilities recorded". A public console shows no run's text. A close call is not an error, and a wide margin is not correctness.
- **The hosted form:** the candidates' text at the first difference and close calls read the hosted form format 0.4 specifies, which no onetrace build writes yet, so no run recorded from a hosted provider shows them today.
- **A model step's token as text:** the record and its steps file hold token ids, never text. On a local console whose configuration names a tokenizer (`tokenizers`: a folder and the files in it that make the tokenizer), and only where those files hash, as onetrace 0.6.1 defines `tokenizer.digest`, to the record's `tokenizer.digest` exactly, the token timeline shows each step's token as text, labelled "decoded with tokenizer <digest>, from <folder>: <files>, on this machine". Named files that hash to another digest are refused, with both digests; with no matching tokenizer, the page shows the step and the ids only. A public console decodes nothing and reads no tokenizer, and the console never downloads one: no network calls.
- **Choosing two runs:** on a local console, a pipeline's page has two dropdowns, a baseline and a candidate, and a Compare button that makes their comparison or opens the one held. A pipeline with more runs than a list holds keeps the two-step pages.
- **The Explain panel's flow:** on a local console's comparison page the panel reads as a flow, "Prepare → Check → Send → Read". Explain prepares the packet and, where every kind of item in it has been sent to that address before or the model is on this machine, sends it in the same press, the line naming the address; the first send of a kind of item to an address is asked about in plain words first, with Show the packet and Send, always named with the address; "Always stop before sending", on Set up Explain, stops before every send; Cancel sends nothing. A check the page already ran reads "Run on this page", with its result. A checkbox beside Send, off by default, includes the kept text of outputs that differ.
- **Settings, top right:** a gear at the top right of a local console's pages opens Explain's and neighbours' setup, each with its state, and a dot on it says a setup has stopped working. The Set up Explain page names the configuration file Explain reads, the variable its `key_env` names, and whether it is set, never its value.
- **Start-up progress:** `demo` and a runs folder say each phase on stderr as it happens, with its count and time; `--quiet` keeps them silent.
- **Trace forwarding:** an admin adds OTLP endpoints at `/forwarding/setup`, from the Settings gear, and each new run is sent once, as one trace, to each destination that is on and takes it (unless a replica stops between sending it and marking it sent, or a send outlives its lease because a renewal didn't reach the database; then it is sent again, and the destination sees the same trace id): onetrace's own export of the run, with the console's result for it as one attribute. Where the configuration file names the console's own address, as `"forwarding": {"console_url": "https://onetrace.example.org"}`, the trace also carries `onetrace.console_url`, the run's page there, so a tracing tool links back to the record; it is a pointer, and the record is checked by onetrace-verify, not by the tool that shows the link. JSON needs nothing more; protobuf needs the `[otlp]` extra, `pip install "onetrace-console[otlp]"`. A trace is a view of a record, never evidence.
- **The Runs page:** the sidebar's Runs opens one page of runs across pipelines, newest first, 50 a page, with filters for the pipeline, whether the records agree, the verdict against the reference, the verifier's verdict and the start; each filter is a term of the search, written into the search box.
- **Each run against the first:** with one pipeline chosen, the Runs page has a column "Against the first run": each run against the first run this console received of that pipeline, as `onetrace drift` reports it. A run or step the report does not reach reads "not compared", never as no drift.
- **Investigate:** a comparison's pages are titled `Investigate · <baseline> → <candidate>` and linked by one row of tabs: What changed, Proof, the text diff where the comparison has one, and Authorization, both runs' gated steps side by side.
- **Re-runs and checks' runs:** a run onetrace re-ran is labelled as onetrace-verify says it, `<kind> of <run>`, and a check's own run "a check's run"; neither can be marked a benchmark, and its page says why.
- **A step's effect:** where a step's receipt records its effect label (read, write or unknown) and its basis, the step's page shows both in the record's words; a step with no label gets none.
- **What a stored check came back with:** the head of a run a stored `onetrace check` names says "confirmed by a check", "not supported by its check" or "the check did not run", with its reason, and links the check's own run.

## What 1.3 adds

- **The Deploy to Azure button:** one console in your subscription from the release's own template, its images the
  release's by digest.
- **Screen B:** a person holding a workflow's growth-approver role approves or declines a growth request on a page,
  `/growth/<workflow>/requests/<request id>`.
- **Memory flags as a file:** `onetrace-console memory flags <run> --hops N --json`, and on each pipeline's Memory tab.
- **Agents' runs:** each step whose record carries `agent_run`, on the run's page, under the step that started it.
- **`neighbours.by_default`:** set false, a single-user console on this machine never turns neighbours by input on by
  itself.

## What 1.2 adds

- **Explain installed with the console:** Explain comes with the console; the key form shows only on a console listening on 127.0.0.1 or localhost, and a console others reach takes its key from its operator.
- **Neighbours by input, on by default on this machine:** a console listening on 127.0.0.1 or localhost, started on a store where no one has chosen, fetches the pinned model once from huggingface.co before you can choose, each file checked by its sha256; kept inputs are then embedded on this machine and sent nowhere. With no network the fetch fails, its setup page says what failed, and it is tried again at the next start. A console others reach never fetches or embeds by itself. Turned off at `/neighbours/setup`, it stays off for that store.
- **Check again:** a run can be checked again by the verifier installed now; every earlier check is kept and listed, and the chips follow the newest.
- **The verifier on each check:** each stored check names the verifier that made it, and its version.
- **"Not observed":** a chip of its own, where the record says its recorder could not see a value.
- **What changed?** names one run, one reason and another way to choose, and never suggests a run whose records don't agree.
- **One console per store folder:** a second console started on the same store folder is refused.
- **Growth approvals:** an admin registers a governed workflow with `onetrace-console admin growth add`, and a person approves or declines a growth request; this needs the approvals extra, oneloop-verify, which isn't on PyPI; its wheel ships among the release's assets.
- **"Partly checked":** a record this console's verifier can't check whole reads "Partly checked", naming the parts it doesn't check, never "Records agree".
- **The Azure inputs:** the Terraform template takes the database's size (`postgres_sku`) and its admin group's name (`postgres_entra_admin_name`); the `[azure]` extra is still supported on Linux only.

## What 1.1 adds

- **Decide, the trail's fourth step:** a run's Decide page offers to flag it for follow-up, close it out or mark it as benchmark. Closing out and marking as benchmark each make onetrace's own signed decision record (`onetrace-decision/0.1`), kept in the store's folder beside the run, never in the record it was received with. The key that signs is one you place in the store's folder as `decision-key.pem` (an unencrypted Ed25519 key, PEM), or on the demo's own build the public demo key; with neither, the console makes no decision and says so. With sign-in on, deciding is an admin's, a role that comes only with sign-in through Microsoft Entra ID, so a local account can't decide. A public console takes no press.
- **The Signed panel:** a decided run's unsealed page shows, under the trail, its last decision record: the verdict, who decided, the key, when and the reason, as onetrace-verify's own reader checks it. A decision by a key not trusted here says so, and is not in force.
- **Flag for follow-up:** a run's own page takes a title, the finding and a priority, and keeps them in the store's folder as an entry signed with that same key; with no key, no flag is made. A flag is the console's note, not a decision: it never enters the run's record, and onetrace-verify does not read it. Closing one adds an entry; nothing is edited.
- **Follow-ups:** a page of the open flags, newest first, linked from the sidebar with their count beside it (a sealed page's sidebar has no count).
- **The chip glossary:** a page with what each chip means, from the one table every chip is drawn from.
- **A run's receipt chain:** each receipt in the record's order, with its digest, the receipt it names as the one before it, and the verifier's rows for it as written.
- **Tracing and timing:** a run's steps on one time line, from the times in their receipts, with the app's spans under each where its export is given.
- **A request's call tree:** a request's page draws its first run at the root and, under each step that called another service, the run it called; what the record shows as missing is drawn as a gap.
- **A long comparison's map:** a comparison of more than 20 steps has one mark per step above its step cards, each opening its row.
- **The text diff, side by side:** in two columns where the window is at least 1024 px wide and inline below that, until you pick a view.
- **The baseline chooser:** a run's unsealed page offers runs to compare it with, in a fixed order that is not a ranking, each with the reason it is offered. A run whose records don't agree is never offered.
- **The AI reading on a run's page:** where the comparison the page names has an explanation this console shows, the page shows it too, in a card of its own marked as not part of the record. A static export shows no reading.
- **The device key, written once:** `onetrace-console init-store <store>` writes a store's device key before the console first starts. With sign-in on, the console no longer makes one at start, and refuses a store without one. A store that already holds a key starts as before.

## What 1.0 adds

- **Sealed pages, written once:** a run's What changed, Proof and answer trail are sealed when first drawn and never written again; runs lists are not sealed, and say so.
- **The trail on every page of a run:** steps under the run's head, locate the change, inspect the model, check the record and, since 1.1, decide, the page's own marked current.
- **The finding card:** each comparison page gains a card that restates the page and links to what says each line, tagged "From the record · no AI summary".
- **A withheld comparison's state lines:** where a comparison's verdicts are withheld, its Proof page says so in one sentence and shows the `state:` lines onetrace's diff printed, verbatim.
- **Every field that differs:** a comparison's Fields tab lists, for each step, each place the two runs' JSON outputs differ, with both values.
- **Search a pipeline's runs by a field:** a step, its output, a path and a condition (equals, differs from a run's value, present, absent).
- **Runs with the same value here:** from a path on a comparison or a step page, the runs of the same pipeline by their value there, each counted.
- **Memory across runs:** a run's memory page and each step that reads or writes a store show the earlier runs that wrote what it read and the later runs that read what it wrote, hop by hop; an incident lists the later runs that may be affected; a pipeline's Memory tab lists every read and write of each store and key; Explain's packet carries the runs' memory as `memory.json`.
- **A request drawn across services:** every run from one request is drawn on one page, a lane a service, with each link from a caller's step to the run it called.
- **The service mode:** run as a service, the console keeps its store through one storage interface (`storage`): a folder, an S3 bucket with the `[s3]` extra, or an Azure Blob container with the `[azure]` extra; the `[azure]` extra is supported on Linux only in 1.1.
- **A PostgreSQL index:** with the `[postgres]` extra, `onetrace-console index rebuild` builds an index of the store (`index`), checked by `index check`; a page waits a bounded time to reach it (`index_connect_timeout_seconds`).
- **Several consoles serving one store, as replicas:** `replicas` names a PostgreSQL database where they share sign-in, ingest and forwarding, and keep no evidence.
- **Signing in to PostgreSQL with an Entra ID token:** `index.auth` and `replicas.auth`, `"password"` by default or `"entra"`, a token from the platform's managed identity.
- **Behind a TLS-terminating load balancer:** with sign-in on, a console on plain HTTP serves only requests from the ranges `tls_proxy.trusted` names that say `X-Forwarded-Proto: https` (`tls_proxy`).
- **Every setting from the environment:** each setting can also come from a variable, `ONETRACE_CONSOLE_` then its path in capitals, nested keys joined by `__`.
- **The container's probes:** `/healthz` says the process answers; `/readyz` says whether the store, the index and the replicas' database each answer.
- **Expectations from one folder:** "Check against an expectations file" reads a file only from the folder `expectations_folder` names.
- **Format 0.6:** console 1.0 is the first console to read runs recorded with onetrace 0.10 (format 0.6); console 0.9.x refuses them at delivery, by name.

The operator's side of the service mode, the index and replicas is in [OPERATOR_README.md](https://github.com/shamiksaharcciit-oss/onetrace-console/blob/v1.4.0/OPERATOR_README.md).

## Model-call records

A step's model-call records in `model-call-record/1.0` (`model_call.json`, then `model_call.2.json` and on) are read by the installed onetrace, which holds each one to the format; the console keeps no copy of the format.

- On a run's page, each record under "What came out" links to its section on the step's page.
- Each field is shown as the record states it, in the record's order, under the format's own groups ("The call", "The runtime", "The batch", ...), with the format's description of it one fold away.
- Where a record names its per-step capture, the steps file is read (its bytes must match its receipt and the digest the record names) and drawn as a token timeline: one row per decode step, each chosen token as an id.
- On a comparison page, each step where both runs hold a record of the same name shows onetrace's comparator's report line for line: `same`, `diverged` naming the first field, or `could not compare` naming each condition.
- A record that names its model files (`model.files_digest`) lists the other runs whose records name the same value, each linked to its record.
- A record in the earlier draft format, or an output named like a record that 1.0 does not name, is named with its reason and not shown. A run whose records are in the draft format says so in one line: recorded by an earlier release, and kept as it was recorded.

## Searching the runs

The console keeps an exact index of the runs, `run_index.json`, beside the store. It is rebuilt from the records whenever the console draws its pages, and holds no text: no kept input is read. The search box on the Runs page and on each run's page asks it by recorded field:

`setting:<step>.<name>=<value>` (`*` for any step), `input:<name>=<digest>`, `inputs:same-as:<run>`, `first_diff:<step>`, `first_diff:any:<setting|input|configuration|output>`, `diff:same-as:<run>`, `verdict:`, `row:"<name>"=<FAIL|NOT-RUN>`, `model:<field>=`, `engine:`, `gated:`, `pipeline:`, `since:<run>`, `benchmark:yes|no`.

Every term must match. Each result shows the fields that matched, as recorded, and "Compare with this run". A search runs nothing.

## Benchmarks, references and verdicts

- **Benchmarks.** On a local console, a run's page has "Mark as benchmark", with an optional note, and its undo: a person vouches for the run as the one to compare against. The mark (who, when, the note) is kept in the console's store, never in the run's record. A "benchmark" badge shows wherever the run is listed. The badge never says "correct", and no verdict, answer or count reads differently for a marked run.
- **"What changed?"** takes a benchmark first at each of its rules, and names the rule it used.
- **The reference.** A pipeline's reference is made by `onetrace reference make` from its benchmark (the one marked most recently, where it has more than one) and that benchmark's repeats, and never from a run whose records could not be checked. Marking a run moves its pipeline's reference, and every verdict in the pipeline is then read against the new one; the page says so beside the mark and its undo.
- **Verdicts.** Each run's page shows `onetrace verdict` against the reference line for line, with the reference's seal, what it was made from and how it was chosen. The Runs list shows each run's word beside "against the reference" and the seal. A run whose own records could not be checked gets no word.
- **A benchmark's variation profile.** Where a benchmark was recorded again on the same configuration, its page shows `onetrace profile` over it and its repeats: counts only, in onetrace's order, with its two non-claims.
- **Verdicts as runs arrive.** On a local console, a page over each pipeline with a reference, linked from the Runs page: how many of its runs read each of onetrace's words, then its latest runs, newest first. Counts only, no threshold, no alert.

A public console runs none of these: its benchmarks, references and verdicts are its build's.

## Compare on the public demo

A pipeline's page on a public console has a picker of two of its runs. Compare takes exactly the two run ids and nothing else, and compares the pair with the SDK's verbs on the two runs as recorded, with no model and no explanation. A pair compared before opens at once and runs nothing. The pages are kept in a folder beside the built store (`compare_cache`, by default `<store root>/compared`), which the build record does not cover.

It is bounded: one comparison in flight per client address with two waiting, two running at once, at most 20 started a minute for the whole console (over it the page says "Busy, try again" and nothing is queued), and each verb stopped after 30 seconds, its comparison then not kept. Each bound is a configuration key (`compare_per_minute`, `compare_running`, `compare_queue`, `compare_wait_seconds`, `compare_verb_seconds`) that can lower it, not raise it. `compare_client_header` names the proxy's client-address header, and is refused on any console that is not public. Its log line holds the pair, the outcome and the time taken, and no address.

## What it does not show

Nothing here says which version is correct, who changed the source, or why.

A run's record does not show:

- that the output or the action was correct;
- why the model wrote what it wrote;
- that the signing key wasn't misused (your trust list is what ties a key to a name);
- that the run was correct at the anchored time (the anchor shows only that the record existed by then).

## Neighbours by input: with the `[neighbours]` extra, on by default on this machine

```
pip install "onetrace-console[neighbours]"
```

Installed with the `[neighbours]` extra, which holds its embedder (onnxruntime, tokenizers, numpy), so the console
itself installs on every platform. It
suggests, on a console on this machine, other runs of the same configuration whose kept inputs are near a run's own; on a comparison, beside those, the runs whose kept output at the first difference is nearest to run A's; and, on a comparison of two of them, a nearness ladder beside the exact one. It is on by default on a console listening on 127.0.0.1 or localhost: started on a store where no one has chosen, the console fetches the pinned model once from huggingface.co before you can choose, each file checked by its sha256, and kept inputs are embedded on this machine and sent nowhere. With no network the fetch fails, its setup page says what failed, and it is tried again at the next start. A console others reach never fetches or embeds by itself, and it never runs on a public console, the hosted demo among them. Turned off at `/neighbours/setup`, it stays off for that store.

With one of the two local models, on by default or chosen at `/neighbours/setup`, the console fetches that model's pinned files once from huggingface.co, at the pinned revision, and checks each file against its pinned sha256 before it is kept. Nothing else is fetched, and no text leaves the machine: the kept inputs and outputs are embedded on it. If you name an embedding endpoint of your own instead, the kept inputs and outputs are sent to that endpoint, and nothing is fetched.

In the ladder, "1.00 by the record" means the two runs' digests for that file are equal, so nothing is embedded there. "≥ 0.9995, digests differ" means the digests are not equal and the embedder's number rounds to 1.000. Every other number is the embedder's, to three places. Neither is a judgement that two runs did the same thing: nearness is the embedder's reading of the kept inputs and outputs, and the exact comparison beside it is the record.

## Growth approvals (optional)

The `approvals` extra adds oneloop-verify, the growth record's checker (Apache-2.0); without it, governed workflows stay shrink-only. **oneloop-verify isn't on PyPI**, so `pip install "onetrace-console[approvals]"` alone can't find it. Its wheel ships with each console release, among the release's assets, beside `requirements-approvals.lock`, which pins it by its sha256. Install the console first, then the checker from the folder holding those two files:

```
pip install --require-hashes --no-index --find-links <release assets folder> -r <release assets folder>/requirements-approvals.lock
```

## Reading a store from another program

`onetrace_console.store_read` answers three questions about a console store, for a program outside the console: the runs with a stage's exact configuration, the runs whose model-call records name the same model files, and, where neighbours by input is on, a run's neighbours. It is read-only, and it refuses a store whose run index is a format it does not read, with the reason. See [docs/store_read.md](https://github.com/shamiksaharcciit-oss/onetrace-console/blob/v1.4.0/docs/store_read.md).

## Sending runs to a deployed console

A pipeline sends each finished run to a console it reaches over the network with one request, `POST /v1/runs`: the run folder as one archive, with an ingester's token. [docs/intake.md](https://github.com/shamiksaharcciit-oss/onetrace-console/blob/v1.4.0/docs/intake.md) is the contract: the request, the token, every answer the console gives and what to do with each, and two examples, one with curl and one in Python.

## Where it runs

Started as above, it listens on 127.0.0.1 only; `--open` asks your browser to open the local page. The console makes no network calls but those you choose, with one exception: started on this machine on a store where no one has chosen, it fetches the neighbours model's pinned files once from huggingface.co, as above. The Explain button runs onetrace-explain, which is installed with the console and sends nothing until you choose a model and turn Explain on in Set up Explain; then it sends an evidence packet to the model you configure. The first time it would send a kind of item it has never sent to that endpoint, it lists them and asks first. Choosing a local model at `/neighbours/setup` fetches the same way. Turning it on with an embedding endpoint of your own sends that endpoint the kept inputs and outputs. Trace forwarding runs if you set it up in Settings, and it sends each new run's trace to the endpoints you configure; it is off until then. A folder load keeps what it stores in a `store` folder under the folder you start it from, and `demo` keeps it in `onetrace-console-demo-<version>/`.

To run it for a team, as a container with sign-in, see [OPERATOR_README.md](https://github.com/shamiksaharcciit-oss/onetrace-console/blob/v1.4.0/OPERATOR_README.md).

**Sign-in through Microsoft Entra ID:** run for a team, the console can sign people in with their organisation's Microsoft account, each as a viewer, an investigator or an admin by the app roles Entra assigns; see "Sign-in through Microsoft Entra ID" in [OPERATOR_README.md](https://github.com/shamiksaharcciit-oss/onetrace-console/blob/v1.4.0/OPERATOR_README.md).

**Teams, SCIM, the audit log and the admin pages:** run for a team with sign-in through Entra ID, the console can put every run in exactly one team and draw each team's own pages (`teams`, `folder_team`), take its people and groups from Entra ID by SCIM (`scim`), and keep an append-only audit log of who did what to which run, team or person (`audit`); see "Teams", "SCIM provisioning from Entra ID" and "The audit log" in [OPERATOR_README.md](https://github.com/shamiksaharcciit-oss/onetrace-console/blob/v1.4.0/OPERATOR_README.md). An admin's `/admin/people`, `/admin/teams` and `/admin/audit` show SCIM's people and tokens, each team with how people join it, and the audit log's state; they change nothing.

## For contributors

On Windows, run the test suite from a short path (for example `C:\src\oc`), or turn on long paths: some of the files the suite writes have paths longer than Windows' 260-character limit.

### Running the tests

The suite runs as the public workflow (`.github/workflows/test.yml`) runs it, on Linux and on Windows. From a clone of this repository, with Python 3.12.10 in a fresh virtual environment, in bash (Git Bash on Windows):

```bash
export PYTHONPATH=src PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
export RUNNER_TEMP="$(mktemp -d)"
python -m pip install --require-hashes -r requirements-test.txt
python tools/install_pinned.py
python tools/fetch_sdk_fixtures.py
python tools/fetch_sdk_fixtures.py --check
python tools/fetch_wheel_cache.py
python tools/fetch_wheel_cache.py --check
python -B -m pytest -p no:cacheprovider -p no:randomly -n auto --basetemp="$RUNNER_TEMP/test-bt" tests -rsxX
```

The browser tests, which drive Playwright's Chromium, run alone in the workflow's browser job, on Linux. After the steps above, in the same shell:

```bash
python -m pip install --require-hashes -r requirements-browser.txt
python -m playwright install --with-deps chromium
ONETRACE_BROWSER_PYTHON="$(python -c 'import sys; print(sys.executable)')" python -B -m pytest -p no:cacheprovider -p no:randomly -m browser --basetemp="$RUNNER_TEMP/browser-bt" tests -rsxX --junitxml="$RUNNER_TEMP/browser.xml"
python tools/browser_ran.py "$RUNNER_TEMP/browser.xml"
```

The last step fails if any browser test skipped. Elsewhere, where no browser is named, they skip, saying why.

Everything these steps install or fetch comes from PyPI, each file checked by its hash. `RUNNER_TEMP` is the folder GitHub gives a run; any empty folder will do. `tests/test_readme_tests_section.py` fails if these steps and the workflow's drift apart.

## Licence

Copyright 2026 Shamik Saha. Licensed under Apache-2.0; see LICENSE.

The bundled IBM Plex fonts are under the SIL Open Font License 1.1.
