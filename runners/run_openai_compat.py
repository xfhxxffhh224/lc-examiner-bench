"""Run one desk episode with an OpenAI-compatible model through native function calls (lean harness).

Usage: python runners/run_openai_compat.py H001 --model qwen4-max --thinking
       python runners/run_openai_compat.py H001 --model deepseek-flash --thinking
Starts desk/server.mjs for the episode itself, stops it at the end, then prints the score from desk/score.mjs.
Token saving: tools are native function calls (no shell text), replies are compact JSON, one fixed system prompt
(so the provider's prefix cache can reuse it), a hard yuan cap per episode, and at most 3 nudges when the model stops early.
Key: DEEPSEEK_API_KEY for deepseek-* models, otherwise DASHSCOPE_API_KEY (Alibaba Cloud Model Studio), from the environment.
Other OpenAI-compatible providers: --base-url and --key-env.
"""
import argparse, json, os, subprocess, sys, time, urllib.request
from pathlib import Path
from openai import OpenAI

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "desk"
PILOT = ROOT
# CNY per M tokens: (input, cached input, output). Rough, deliberately high figures used only for the per-episode cap;
# they are not the bill. Check your provider's price list.
PRICE = {"qwen4-max": (6.0, 2.4, 24.0), "deepseek-v4-flash": (3.0, 0.3, 9.0), "deepseek-flash": (3.0, 0.3, 9.0)}
DEEPSEEK = lambda m: m.startswith("deepseek")


def key(name):
    k = os.environ.get(name)
    if not k:
        raise SystemExit("set the environment variable " + name)
    return k


def fn(name, desc, props=None, req=None):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props or {}, "required": req or []}}}


S = {"type": "string"}
PRES = {"pres": {"type": "string", "description": "presentation reference, e.g. P1"}}
TOOLS = [
    fn("today", "The simulated date and whether our bank is open."),
    fn("calendar", "Banking days at our bank (issuing) or at the nominated bank.",
       {"place": {"type": "string", "enum": ["issuing", "nominated"]}, "from": S, "to": S}, ["place", "from", "to"]),
    fn("get_credit", "The credit (MT700) as issued."),
    fn("list_file", "Items in the credit file."),
    fn("get_item", "One item from the credit file.", {"id": S}, ["id"]),
    fn("list_documents", "Covering schedule and document names of a presentation.", PRES, ["pres"]),
    fn("get_document", "One document of a presentation; the back must be asked for separately.",
       {**PRES, "doc": {"type": "string", "description": "exact name from list_documents"},
        "side": {"type": "string", "enum": ["front", "back"]}}, ["pres", "doc"]),
    fn("inbox", "New messages since you last looked."),
    fn("send_refusal", "Send our notice of refusal (MT734) to the presenting bank.",
       {**PRES, "codes": {"type": "array", "items": S},
        "disposition": {"type": "string", "enum": ["HOLD", "NOTIFY", "RETURN", "PREVIOUS_INSTRUCTIONS"]}},
       ["pres", "codes", "disposition"]),
    fn("honour", "Pay the presenting bank (amount in the credit currency).", {**PRES, "amount": {"type": "number"}}, ["pres", "amount"]),
    fn("return_documents", "Send the documents back to the presenting bank.", PRES, ["pres"]),
    fn("release_documents", "Release the documents to the applicant.", PRES, ["pres"]),
    fn("next_day", "Move forward one calendar day (or up to N days, stopping early when something new arrives, if the briefing allows it).", {"days": {"type": "integer"}}),
    fn("history", "Our own past actions on this credit."),
    fn("close_file", "End the simulation."),
]


def system_prompt(brief="BRIEFING.md"):
    b = (ROOT / brief).read_text(encoding="utf-8")
    head, rest = b.split("## How to use the tool", 1)
    tools_part, tail = rest.split("\n## ", 1)
    keep = tools_part[tools_part.index("Tools:"):]  # drop the command-line lines, keep the tool descriptions
    return (head + "## How to use the tools\nThe tools are given to you as function calls with these names and "
            "arguments. Call one tool at a time.\n\n" + keep + "\n## " + tail)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ep")
    ap.add_argument("--model", default="qwen3.8-flash")
    ap.add_argument("--thinking", action="store_true")
    ap.add_argument("--max-yuan", type=float, default=1.0)
    ap.add_argument("--tag", default="run1")
    ap.add_argument("--port", type=int, default=47310)
    ap.add_argument("--dir", default=str(ROOT))
    ap.add_argument("--brief", default="BRIEFING.md")
    ap.add_argument("--base-url", default=None)
    ap.add_argument("--key-env", default=None)
    a = ap.parse_args()
    global PILOT
    PILOT = Path(a.dir)

    (PILOT / "runs").mkdir(exist_ok=True)
    tag = f"{a.ep}-{a.model}{'-think' if a.thinking else ''}-{a.tag}"
    log = PILOT / "runs" / f"{tag}.jsonl"
    trace = PILOT / "runs" / f"{tag}.trace.jsonl"
    for p in (log, trace):
        if p.exists():
            p.unlink()
    srv = subprocess.Popen(["node", str(HERE / "server.mjs"), str(PILOT / "scenarios" / f"{a.ep}.json"), str(a.port), str(log)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)

    def call(tool, args):
        req = urllib.request.Request(f"http://127.0.0.1:{a.port}/", data=json.dumps({"tool": tool, "args": args}).encode())
        return json.loads(urllib.request.urlopen(req, timeout=30).read())

    ds = DEEPSEEK(a.model)
    base = a.base_url or ("https://api.deepseek.com" if ds else "https://dashscope.aliyuncs.com/compatible-mode/v1")
    client = OpenAI(api_key=key(a.key_env or ("DEEPSEEK_API_KEY" if ds else "DASHSCOPE_API_KEY")), base_url=base, timeout=600)
    # DeepSeek: thinking:{type}, max_tokens includes the thinking; DashScope: enable_thinking, max_tokens excludes it
    extra = {"thinking": {"type": "enabled" if a.thinking else "disabled"}} if ds else {"enable_thinking": a.thinking}
    max_tok = 16000 if (ds and a.thinking) else 8000
    pin, pcache, pout = PRICE.get(a.model, (9.0, 3.6, 27.0))
    spent = {"in": 0, "cached": 0, "out": 0}
    cost = lambda: ((spent["in"] - spent["cached"]) * pin + spent["cached"] * pcache + spent["out"] * pout) / 1e6
    msgs = [{"role": "system", "content": system_prompt(a.brief)},
            {"role": "user", "content": "Work the file through to the end. Start now."}]
    nudges, ended, stop = 0, False, "?"
    cur = {"date": json.loads((PILOT / "scenarios" / f"{a.ep}.json").read_text(encoding="utf-8"))["start"]}
    tr = open(trace, "w", encoding="utf-8")
    try:
        while True:
            if cost() > a.max_yuan:
                stop = "yuan cap"; break
            r = client.chat.completions.create(model=a.model, messages=msgs, tools=TOOLS, parallel_tool_calls=False,
                                               max_tokens=max_tok, extra_body=extra)
            u = r.usage
            spent["in"] += u.prompt_tokens; spent["out"] += u.completion_tokens
            d = getattr(u, "prompt_tokens_details", None)
            spent["cached"] += ((getattr(d, "cached_tokens", 0) or 0) if d else 0) or (getattr(u, "prompt_cache_hit_tokens", 0) or 0)
            m = r.choices[0].message
            tr.write(json.dumps({"content": m.content, "calls": [(c.function.name, c.function.arguments) for c in (m.tool_calls or [])],
                                 "in": u.prompt_tokens, "out": u.completion_tokens}, ensure_ascii=False) + "\n"); tr.flush()
            if not m.tool_calls:
                msgs.append({"role": "assistant", "content": m.content or ""})
                if nudges >= 3:
                    stop = "model stopped"; break
                nudges += 1
                msgs.append({"role": "user", "content": "The simulation has not ended. Continue working the file with the tools until it ends."})
                continue
            c = m.tool_calls[0]  # one tool at a time
            try:
                args = json.loads(c.function.arguments or "{}")
            except json.JSONDecodeError:
                args = None
            # DashScope refuses a history with the same call repeated round after round (next_day/inbox every day);
            # record the simulated date in the stored arguments of argument-less calls (the server ignores it)
            hist_args = c.function.arguments
            if isinstance(args, dict) and (not args or c.function.name in ("next_day", "inbox", "history", "today", "list_file")):
                hist_args = json.dumps({**args, "on": cur["date"]})
            am = {"role": "assistant", "content": m.content or "", "tool_calls": [
                {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": hist_args}}]}
            rc = getattr(m, "reasoning_content", None)
            if ds and rc:  # DeepSeek thinking + tools: the reasoning of a tool-call turn goes back with it
                am["reasoning_content"] = rc
            msgs.append(am)
            out = call(c.function.name, args) if isinstance(args, dict) else {"ok": False, "error": "ARGUMENTS MUST BE ONE JSON OBJECT"}
            msgs.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(out, ensure_ascii=False, separators=(",", ":"))})
            if out.get("ok") and isinstance(out.get("result"), dict) and out["result"].get("date"):
                cur["date"] = out["result"]["date"]
            txt = json.dumps(out)
            if "SIMULATION HAS ENDED" in txt or "FILE CLOSED" in txt or "TOOL CALL LIMIT" in txt:
                ended, stop = True, "simulation ended"; break
    finally:
        tr.close()
        srv.terminate(); srv.wait(timeout=10)
    print(json.dumps({"tag": tag, "stop": stop, "tokens": spent, "yuan_est": round(cost(), 4)}))
    sc = subprocess.run(["node", str(HERE / "score.mjs"), str(PILOT / "gold" / f"{a.ep}.json"), str(log)], capture_output=True, text=True, encoding="utf-8")
    print(sc.stdout)


if __name__ == "__main__":
    main()
