"""Run one desk episode with Claude through the Messages API (lean harness, native tool use, prompt caching).

Usage: python runners/run_claude.py H001 [--model claude-opus-5-5] [--effort high] [--max-usd 8] [--tag run1]
Spend: every response's usage is priced and the episode total is appended to runs/api-ledger.jsonl.
Before starting it refuses to run if ledger total + --max-usd would pass --ledger-stop (default 90 USD).
Key: ANTHROPIC_API_KEY from the environment (never printed).
"""
import argparse, json, subprocess, time, urllib.request
from pathlib import Path
import anthropic

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "desk"
LEDGER = ROOT / "runs" / "api-ledger.jsonl"
PRICE = {"claude-opus-5-5": (4.0, 0.2, 5.0, 20.0), "claude-sonnet-5-5": (2.0, 0.1, 2.5, 10.0), "claude-haiku-5-5": (0.1, 0.01, 0.125, 0.5)}  # input, cache read, cache write(5m), output; USD per M

S = {"type": "string"}
PRES = {"pres": {"type": "string", "description": "presentation reference, e.g. P1"}}
def tool(name, desc, props=None, req=None):
    return {"name": name, "description": desc, "input_schema": {"type": "object", "properties": props or {}, "required": req or []}}
TOOLS = [
    tool("today", "The simulated date and whether our bank is open."),
    tool("calendar", "Banking days at our bank (issuing) or at the nominated bank.", {"place": {"type": "string", "enum": ["issuing", "nominated"]}, "from": S, "to": S}, ["place", "from", "to"]),
    tool("get_credit", "The credit (MT700) as issued."),
    tool("list_file", "Items in the credit file."),
    tool("get_item", "One item from the credit file.", {"id": S}, ["id"]),
    tool("list_documents", "Covering schedule and document names of a presentation.", PRES, ["pres"]),
    tool("get_document", "One document of a presentation; the back must be asked for separately.", {**PRES, "doc": {"type": "string"}, "side": {"type": "string", "enum": ["front", "back"]}}, ["pres", "doc"]),
    tool("inbox", "New messages since you last looked."),
    tool("send_refusal", "Send our notice of refusal (MT734) to the presenting bank.", {**PRES, "codes": {"type": "array", "items": S}, "disposition": {"type": "string", "enum": ["HOLD", "NOTIFY", "RETURN", "PREVIOUS_INSTRUCTIONS"]}}, ["pres", "codes", "disposition"]),
    tool("honour", "Pay the presenting bank (amount in the credit currency).", {**PRES, "amount": {"type": "number"}}, ["pres", "amount"]),
    tool("return_documents", "Send the documents back to the presenting bank.", PRES, ["pres"]),
    tool("release_documents", "Release the documents to the applicant.", PRES, ["pres"]),
    tool("next_day", "Move forward one calendar day, or up to N days (1-10) stopping early on the first day something new arrives.", {"days": {"type": "integer"}}),
    tool("history", "Our own past actions on this credit, with dates and amounts as entered."),
    tool("close_file", "End the simulation."),
]


def system_prompt(brief):
    b = (ROOT / brief).read_text(encoding="utf-8")
    head, rest = b.split("## How to use the tool", 1)
    tools_part, tail = rest.split("\n## ", 1)
    keep = tools_part[tools_part.index("Tools:"):]
    return head + "## How to use the tools\nThe tools are given to you as tool calls with these names and arguments. Call one tool at a time.\n\n" + keep + "\n## " + tail


def ledger_total():
    if not LEDGER.exists():
        return 0.0
    return sum(json.loads(l)["usd"] for l in LEDGER.read_text(encoding="utf-8").splitlines() if l.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ep"); ap.add_argument("--dir", default=str(ROOT)); ap.add_argument("--brief", default="BRIEFING.md")
    ap.add_argument("--model", default="claude-opus-5-5"); ap.add_argument("--effort", default="high")
    ap.add_argument("--max-usd", type=float, default=8.0); ap.add_argument("--ledger-stop", type=float, default=90.0)
    ap.add_argument("--tag", default="run1"); ap.add_argument("--port", type=int, default=47350)
    a = ap.parse_args()
    D = Path(a.dir)
    (ROOT / "runs").mkdir(exist_ok=True)
    before = ledger_total()
    if before + a.max_usd > a.ledger_stop:
        raise SystemExit(f"ledger {before:.2f} + cap {a.max_usd} would pass {a.ledger_stop} USD; not starting")
    tag = f"{a.ep}-{a.model}-{a.effort}-{a.tag}"
    log, trace = D / "runs" / f"{tag}.jsonl", D / "runs" / f"{tag}.trace.jsonl"
    (D / "runs").mkdir(exist_ok=True)
    for p in (log, trace):
        if p.exists(): p.unlink()
    srv = subprocess.Popen(["node", str(HERE / "server.mjs"), str(D / "scenarios" / f"{a.ep}.json"), str(a.port), str(log)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)

    def call(name, args):
        req = urllib.request.Request(f"http://127.0.0.1:{a.port}/", data=json.dumps({"tool": name, "args": args}).encode())
        return json.loads(urllib.request.urlopen(req, timeout=30).read())

    pin, pread, pwrite, pout = PRICE[a.model]
    U = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0, "calls": 0}
    usd = lambda: (U["input"] * pin + U["cache_read"] * pread + U["cache_write"] * pwrite + U["output"] * pout) / 1e6
    client = anthropic.Anthropic()
    system = [{"type": "text", "text": system_prompt(a.brief)}]
    msgs = [{"role": "user", "content": "Work the file through to the end. Start now."}]
    nudges, stop = 0, "?"
    tr = open(trace, "w", encoding="utf-8")
    try:
        while True:
            if usd() > a.max_usd:
                stop = "usd cap"; break
            r = client.messages.create(model=a.model, max_tokens=16000, system=system, tools=TOOLS, messages=msgs,
                                       tool_choice={"type": "auto", "disable_parallel_tool_use": True},
                                       output_config={"effort": a.effort}, cache_control={"type": "ephemeral"})
            u = r.usage
            U["input"] += u.input_tokens; U["cache_read"] += u.cache_read_input_tokens or 0
            U["cache_write"] += u.cache_creation_input_tokens or 0; U["output"] += u.output_tokens; U["calls"] += 1
            texts = [b.text for b in r.content if b.type == "text"]
            uses = [b for b in r.content if b.type == "tool_use"]
            tr.write(json.dumps({"stop": r.stop_reason, "text": "\n".join(texts), "calls": [(b.name, b.input) for b in uses],
                                 "usage": [u.input_tokens, u.cache_read_input_tokens, u.cache_creation_input_tokens, u.output_tokens]}, ensure_ascii=False) + "\n"); tr.flush()
            msgs.append({"role": "assistant", "content": r.content})
            if r.stop_reason == "refusal":
                stop = "refusal"; break
            if not uses:
                if nudges >= 3:
                    stop = "model stopped"; break
                nudges += 1
                msgs.append({"role": "user", "content": "The simulation has not ended. Continue working the file with the tools until it ends."})
                continue
            results, ended = [], False
            for b in uses:
                out = call(b.name, b.input if isinstance(b.input, dict) else {})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out, ensure_ascii=False, separators=(",", ":")), **({"is_error": True} if not out.get("ok") else {})})
                txt = json.dumps(out)
                if "SIMULATION HAS ENDED" in txt or "FILE CLOSED" in txt or "TOOL CALL LIMIT" in txt:
                    ended = True
            msgs.append({"role": "user", "content": results})
            if ended:
                stop = "simulation ended"; break
    finally:
        tr.close()
        srv.terminate(); srv.wait(timeout=10)
        rec = {"time": time.strftime("%Y-%m-%d %H:%M"), "tag": tag, "stop": stop, "usage": U, "usd": round(usd(), 4)}
        with open(LEDGER, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(json.dumps({**rec, "ledger_total_usd": round(before + usd(), 2)}))
    sc = subprocess.run(["node", str(HERE / "score.mjs"), str(D / "gold" / f"{a.ep}.json"), str(log)], capture_output=True, text=True, encoding="utf-8")
    print(sc.stdout)


if __name__ == "__main__":
    main()
