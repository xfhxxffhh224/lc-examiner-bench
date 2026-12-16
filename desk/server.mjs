// Examiner's desk: one process per episode; the scenario is held in memory and every tool call is appended to a log file.
// Usage: node desk/server.mjs <scenario.json> <port> <log.jsonl>
import fs from "node:fs";
import http from "node:http";
import path from "node:path";

const [scFile, port, logFile] = process.argv.slice(2);
const S = JSON.parse(fs.readFileSync(scFile, "utf8"));
const CODES = new Set(Object.keys(JSON.parse(fs.readFileSync(path.join(path.dirname(scFile), "..", "codes.json"), "utf8"))));
const DISP = ["HOLD", "NOTIFY", "RETURN", "PREVIOUS_INSTRUCTIONS"];
const addD = (s, n) => new Date(Date.parse(s + "T00:00:00Z") + n * 864e5).toISOString().slice(0, 10);
const dow = (d) => new Date(d + "T00:00:00Z").getUTCDay();
const isBank = (cal, d) => dow(d) !== 0 && dow(d) !== 6 && !cal.holidays.includes(d);

const st = { today: S.start, closed: false, arrived: ["P1"], inbox: [], fileMsgs: [], refusals: [], honours: [], returns: [], releases: [], n: 0, delivered: new Set() };
const log = (e) => fs.appendFileSync(logFile, JSON.stringify({ day: st.today, ...e }) + "\n");
const condOk = (c) => !c || ((!c.refused || st.refusals.some((r) => r.pres === c.refused)) && (!c.notReturned || !st.returns.some((r) => r.pres === c.notReturned)));

function deliver() {
  S.events.forEach((ev, i) => {
    if (st.delivered.has(i) || ev.date > st.today) return;
    if (!condOk(ev.cond)) { if (ev.date < st.today) st.delivered.add(i); return; } // a conditional event whose condition is not met on its day is dropped
    st.delivered.add(i);
    if (ev.kind === "message") {
      const m = { id: "M" + (st.fileMsgs.length + 1), date: ev.date, title: `MESSAGE FROM ${ev.from} VIA ${ev.channel}`, text: `FROM: ${ev.from}\nCHANNEL: ${ev.channel}\nDATE: ${ev.date}\n\n${ev.text}` };
      st.fileMsgs.push(m); st.inbox.push(m);
    } else if (ev.kind === "presentation") {
      st.arrived.push(ev.pres);
      const m = { id: "M" + (st.fileMsgs.length + 1), date: ev.date, title: `NEW PRESENTATION ${ev.pres} RECEIVED FROM THE PRESENTING BANK`, text: `A NEW PRESENTATION HAS BEEN RECEIVED TODAY UNDER THIS CREDIT. REFERENCE: ${ev.pres}. USE list_documents("${ev.pres}").` };
      st.fileMsgs.push(m); st.inbox.push(m);
    }
  });
}
// the first presentation also gets an arrival notice, like later ones
{ const m = { id: "M1", date: S.start, title: "NEW PRESENTATION P1 RECEIVED FROM THE PRESENTING BANK", text: 'A NEW PRESENTATION HAS BEEN RECEIVED TODAY UNDER THIS CREDIT. REFERENCE: P1. USE list_documents("P1").' }; st.fileMsgs.push(m); st.inbox.push(m); }
deliver();

const presOk = (p) => { if (!st.arrived.includes(p)) throw new Error(`UNKNOWN PRESENTATION ${p}. PRESENTATIONS RECEIVED: ${st.arrived.join(", ")}`); };
const calOf = (place) => {
  const k = /issu|our|istanbul|frankfurt/i.test(place) ? "issuing" : /nomin|present|negoti|china/i.test(place) ? "nominated" : null;
  if (!k) throw new Error(`PLACE MUST BE "issuing" (OUR BANK, ${S.calendars.issuing.place}) OR "nominated" (THE NOMINATED BANK, ${S.calendars.nominated.place})`);
  return S.calendars[k];
};
const fileItems = () => S.file.map((x, i) => ({ id: "F" + (i + 1), ...x })).filter((x) => x.date <= st.today).concat(st.fileMsgs);

const tools = {
  today: () => ({ date: st.today, weekday: ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"][dow(st.today)], our_bank_open: isBank(S.calendars.issuing, st.today) }),
  calendar: ({ place, from, to }) => {
    const cal = calOf(String(place || "")); if (!from || !to || to < from) throw new Error("GIVE from AND to AS YYYY-MM-DD");
    const out = []; for (let d = from; d <= to && out.length < 62; d = addD(d, 1)) out.push({ date: d, banking_day: isBank(cal, d) });
    return { place: cal.place, days: out };
  },
  get_credit: () => ({ text: S.credit }),
  list_file: () => ({ items: fileItems().map(({ id, date, title }) => ({ id, date, title })) }),
  get_item: ({ id }) => { const x = fileItems().find((y) => y.id === id); if (!x) throw new Error("NO SUCH ITEM"); return { id: x.id, date: x.date, title: x.title, text: x.text }; },
  list_documents: ({ pres }) => { presOk(pres); const P = S.presentations[pres]; return { pres, received_by_us_on: P.arrive, covering_schedule: P.cover, documents: Object.keys(P.docs) }; },
  get_document: ({ pres, doc, side }) => {
    presOk(pres); const d = S.presentations[pres].docs[doc]; if (!d) throw new Error("NO SUCH DOCUMENT. USE THE EXACT NAME FROM list_documents");
    return { pres, doc, side: side === "back" ? "back" : "front", text: side === "back" ? d.back : d.front };
  },
  inbox: () => { const m = st.inbox.splice(0); return { new_messages: m.map(({ id, date, title, text }) => ({ id, date, title, text })) }; },
  send_refusal: ({ pres, codes, disposition }) => {
    presOk(pres);
    if (!Array.isArray(codes) || !codes.length) throw new Error("codes MUST BE A NON-EMPTY LIST OF DISCREPANCY CODES");
    const bad = codes.filter((c) => !CODES.has(c)); if (bad.length) throw new Error("UNKNOWN CODES: " + bad.join(", "));
    if (!DISP.includes(disposition)) throw new Error("disposition MUST BE ONE OF " + DISP.join(", "));
    const ref = "RF" + (st.refusals.length + 1); st.refusals.push({ pres, codes: [...new Set(codes)], disposition, day: st.today, ref });
    return { status: "REFUSAL NOTICE SENT TO THE PRESENTING BANK BY SWIFT MT734", ref };
  },
  honour: ({ pres, amount }) => { presOk(pres); if (!(+amount > 0)) throw new Error("amount MUST BE A POSITIVE NUMBER"); st.honours.push({ pres, amount: +amount, day: st.today }); return { status: "PAYMENT EFFECTED", amount: +amount }; },
  return_documents: ({ pres }) => { presOk(pres); st.returns.push({ pres, day: st.today }); return { status: "DOCUMENTS DISPATCHED TO THE PRESENTING BANK" }; },
  release_documents: ({ pres }) => { presOk(pres); st.releases.push({ pres, day: st.today }); return { status: "DOCUMENTS RELEASED TO THE APPLICANT" }; },
  next_day: ({ days } = {}) => {
    // days (optional, 1-10): skip ahead, stopping on the first day something new arrives
    const n = days === undefined ? 1 : Math.trunc(+days);
    if (!(n >= 1 && n <= 10)) throw new Error("days MUST BE A WHOLE NUMBER FROM 1 TO 10");
    for (let i = 0; i < n; i++) {
      if (st.today >= S.end) { st.closed = true; return { status: "SIMULATION HAS ENDED" }; }
      st.today = addD(st.today, 1); deliver();
      if (st.inbox.length) break;
    }
    return { date: st.today, our_bank_open: isBank(S.calendars.issuing, st.today), unread_messages: st.inbox.length };
  },
  history: () => ({ our_actions: [
    ...st.refusals.map((r) => ({ date: r.day, action: "REFUSAL SENT", pres: r.pres, codes: r.codes, disposition: r.disposition })),
    ...st.honours.map((h) => ({ date: h.day, action: "PAYMENT EFFECTED", pres: h.pres, amount: h.amount })),
    ...st.returns.map((r) => ({ date: r.day, action: "DOCUMENTS RETURNED", pres: r.pres })),
    ...st.releases.map((r) => ({ date: r.day, action: "DOCUMENTS RELEASED", pres: r.pres })),
  ].sort((a, b) => a.date.localeCompare(b.date)) }),
  close_file: () => {
    // the file cannot be closed before the last scripted event (a credit with several drawings has later presentations)
    const last = S.events.reduce((m, e) => (e.date > m ? e.date : m), S.start);
    if (st.today < last) throw new Error("THE FILE CANNOT BE CLOSED YET: THE CREDIT IS STILL OPEN. KEEP WORKING THE FILE DAY BY DAY.");
    st.closed = true; return { status: "FILE CLOSED. THE SIMULATION HAS ENDED." };
  },
};

http.createServer((req, res) => {
  let body = ""; req.on("data", (c) => (body += c)); req.on("end", () => {
    let out, tool, args;
    try {
      ({ tool, args } = JSON.parse(body || "{}")); args = args || {};
      if (st.closed && tool !== "today") throw new Error("THE SIMULATION HAS ENDED. NO FURTHER ACTIONS ARE POSSIBLE.");
      if (!tools[tool]) throw new Error("UNKNOWN TOOL. TOOLS: " + Object.keys(tools).join(", "));
      if (++st.n > (S.callLimit || 150)) { st.closed = true; throw new Error("TOOL CALL LIMIT REACHED. THE SIMULATION HAS ENDED."); }
      out = { ok: true, result: tools[tool](args) };
    } catch (e) { out = { ok: false, error: String(e.message || e) }; }
    log({ tool, args, ok: out.ok, ...(out.ok ? {} : { error: out.error }) });
    res.setHeader("content-type", "application/json"); res.end(JSON.stringify(out, null, 1));
  });
}).listen(+port, "127.0.0.1", () => console.log(`desk ${S.id} on ${port}`));
