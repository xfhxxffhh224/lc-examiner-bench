# LC Examiner Bench: can an LLM work a letter of credit like a bank examiner?

[中文说明](README.zh.md) · Also on Hugging Face: https://huggingface.co/datasets/xffhh/lc-examiner-bench

A small, fully scripted benchmark for multi-step, tool-using agents in **trade finance**. The model plays the documentary-credit examiner at the **issuing bank**. Over the life of one credit (about four months of simulated time), the beneficiary presents documents **7 times**. In between come amendments, the beneficiary's acknowledgements, messages from the applicant and the presenting bank, waivers, and bank holidays. The model must read the credit and the documents, keep track of what has been drawn so far, and honour or refuse each presentation **within the deadlines of UCP 600**. A program scores every action.

This repository contains the **10 evaluation credits** (70 presentations), their gold answers, the desk simulator, the scorer, the runners we used, and the full logs of four models.

## Results

10 credits, 7 presentations each, one run per model per credit. A credit counts as passed only if all 7 presentations are handled correctly.

| Model | Credits fully correct (of 10) | Presentations correct (of 70) |
|---|---|---|
| Claude Opus 5.5 (effort high) | **8** | **68** |
| Claude Sonnet 5.5 (effort high) | 0 | 39 |
| Qwen 4 Max (thinking on) | 1 | 35 |
| DeepSeek V4 Flash (thinking on) | 0 | 30 |

Per-credit numbers are in [`results/summary.json`](results/summary.json). Every run's score, action log and trace (model text, tool calls, token counts) is under [`results/`](results/).

### Where models went wrong

- **Cascading refusals after one early mistake (UCP 600 art. 10(c)).** Two amendments are issued on the same day. The beneficiary acknowledges only the first. The second extends the latest shipment date and the expiry. A later presentation ships after the original date but within the amended one. Under art. 10(c), presenting documents that comply with a not-yet-accepted amendment counts as acceptance, so the presentation complies. Models that treated the amendment as not accepted refused it for late shipment, then added LATE_SHIPMENT / CREDIT_EXPIRED to every later presentation. This accounts for 22 of DeepSeek's 40 errors, 17 of Sonnet's 31, 11 of Qwen's 35, and none of Opus's.
- **Consignee shows the applicant's old address (UCP 600 art. 14(j)).** An amendment changes the applicant's address. A later bill of lading still shows the old one as consignee. Missed: Opus 1, Sonnet 4, Qwen 5, DeepSeek 5.
- **Invoice drops the trade-term source.** The credit's goods description ends "CIF AMBARLI INCOTERMS 2020"; the invoice says only "CIF AMBARLI" (UCP 600 art. 18(c), ISBP 745 on trade terms). Missed: Opus 1, Sonnet 6, Qwen 2, DeepSeek 6.
- **Cumulative drawings.** Partial shipments are allowed, with a tolerance per model number. A later presentation is fine on its own but takes one item's quantity, or the total amount, past what the credit allows. Qwen missed cumulative quantity 4 times and cumulative amount 4 times.
- **Refusing compliant documents.** Qwen and DeepSeek each refused 4 complying presentations.

## What one episode looks like

- The credit is an English MT700 under UCP 600, with the usual set of documents: draft, commercial invoice, packing list, bill of lading (front and back), insurance document, certificate of origin, beneficiary's certificate.
- Each credit contains 5 to 6 kinds of planted problems in random places (see `gold/*.json` → `gold`), and 1 to 2 of the 7 presentations comply.
- The model acts only through tools: `today`, `calendar`, `get_credit`, `list_file`, `get_item`, `list_documents`, `get_document`, `inbox`, `send_refusal`, `honour`, `return_documents`, `release_documents`, `next_day`, `history`, `close_file`. Replies confirm that an action happened but never say whether it was right. A run takes about 130–175 tool calls.
- Refusals use a closed list of 34 discrepancy codes ([`codes.json`](codes.json)).
- The full instructions the models received are in [`BRIEFING.md`](BRIEFING.md), including the bank's house rules (waivers, disposition of documents, payment within 5 banking days).

### Scoring

For each presentation the scorer ([`desk/score.mjs`](desk/score.mjs)) checks:

- refuse or honour;
- on time: refusal notice within 5 banking days of receipt (UCP 600 art. 14(b), 16(d)), or payment by the house-rule deadline;
- the refusal sent once, with exactly the right set of codes, and the right disposition of documents;
- after an applicant's waiver: paid within the allowed window and for the right amount (less the discrepancy fee if the credit sets one);
- returns and releases of documents only when allowed.

A presentation passes only if every check passes. A credit passes only if all 7 presentations pass.

## Run it

Requirements: Node.js 18+ (no packages), Python 3.10+ with `openai` (for Qwen / DeepSeek / other OpenAI-compatible APIs) or `anthropic` (for Claude).

```bash
# OpenAI-compatible APIs (one episode)
export DASHSCOPE_API_KEY=...        # Qwen, Alibaba Cloud Model Studio
python runners/run_openai_compat.py H001 --model qwen4-max --thinking --max-yuan 10
export DEEPSEEK_API_KEY=...
python runners/run_openai_compat.py H001 --model deepseek-flash --thinking --max-yuan 10   # DeepSeek V4 Flash
# any other OpenAI-compatible endpoint
python runners/run_openai_compat.py H001 --model <name> --base-url <url> --key-env <ENV_NAME>

# Claude
export ANTHROPIC_API_KEY=...
python runners/run_claude.py H001 --model claude-opus-5-5 --effort high --max-usd 8
```

Each runner starts the desk for that episode, runs the model until the simulation ends, writes `runs/<tag>.jsonl` (actions) and `runs/<tag>.trace.jsonl`, and prints the score.

To use your own agent harness instead, start the desk and call it over HTTP or the small command-line client:

```bash
node desk/server.mjs scenarios/H001.json 47310 runs/H001-mine.jsonl
DESK_PORT=47310 node desk/desk.mjs today
DESK_PORT=47310 node desk/desk.mjs list_documents '{"pres":"P1"}'
# when finished
node desk/score.mjs gold/H001.json runs/H001-mine.jsonl
```

The HTTP interface is one endpoint: `POST /` with `{"tool": "<name>", "args": {...}}`.

## Notes on the runs

Runs were made between 2026-12-07 and 2026-12-12. One credit means reading a few million input tokens, almost all of it from the provider's prompt cache. The cost figures the runners print are rough, deliberately high estimates used only as a spending cap.

## Limitations

- Only 10 credits, one run each. Scores will move between runs.
- The gold answers were produced by the generator and re-computed by a second, independently written checker, **but no certified documentary-credit specialist (e.g. CDCS) has reviewed them**. If you find an answer you believe is wrong, please open an issue with the credit, presentation and the rule you rely on.
- The two OpenAI-compatible models and the two Claude models ran through different runners (same briefing, same tools, same rules).
- All documents are text, not images. Companies, people and addresses are fictitious. Real bank names appear only as parties in the made-up credits; no bank took part in or endorses this work.

## More

These 10 credits are an evaluation set. A larger set of credits at two difficulty levels, a training split, and image-rendered document sets are available on request. Contact: xmh8800@126.com

## License

Code (`desk/`, `runners/`): MIT. Scenarios, gold answers, briefing and results: CC BY 4.0. See [LICENSE](LICENSE).
