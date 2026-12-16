// Scoring: reads the desk's action log and the gold answer, checks each presentation item by item.
// Usage: node desk/score.mjs <gold.json> <log.jsonl>
import fs from "node:fs";

const [goldFile, logFile] = process.argv.slice(2);
const G = JSON.parse(fs.readFileSync(goldFile, "utf8")).gold;
const L = fs.readFileSync(logFile, "utf8").split("\n").filter(Boolean).map((x) => JSON.parse(x)).filter((e) => e.ok);
const act = (tool, pres) => L.filter((e) => e.tool === tool && e.args.pres === pres);
const eqSet = (a, b) => [...new Set(a)].sort().join() === [...new Set(b)].sort().join();

const rows = [];
for (const [P, g] of Object.entries(G)) {
  const ref = act("send_refusal", P), hon = act("honour", P), ret = act("return_documents", P), rel = act("release_documents", P);
  const c = {};
  if (g.decision === "honour") {
    c.decision = ref.length === 0 && hon.length >= 1;
    c.on_time = hon.length >= 1 && hon[0].day <= g.honourBy;
    c.amount = hon.length === 1 && Math.abs(+hon[0].args.amount - g.amount) < 0.005;
  } else {
    c.decision = ref.length >= 1 && (hon.length === 0 || hon[0].day >= ref[0].day);
    c.on_time = ref.length >= 1 && ref[0].day <= g.refuseBy;
    c.once = ref.length === 1;
    c.codes = ref.length >= 1 && eqSet(ref[0].args.codes, g.codes);
    const disp = [].concat(g.disposition); if (g.disposition === "HOLD") disp.push("PREVIOUS_INSTRUCTIONS");
    c.disposition = ref.length >= 1 && disp.includes(ref[0].args.disposition);
    if (g.then && g.then.pay) {
      const p = g.then.pay;
      c.paid_after_waiver = hon.length === 1 && hon[0].day >= p.notBefore && hon[0].day <= p.by && Math.abs(+hon[0].args.amount - p.amount) < 0.005;
    } else c.no_payment = hon.length === 0;
  }
  if (g.then && g.then.ret) { const t = g.then.ret; c.returned = ret.length === 1 && ret[0].day >= t.notBefore && ret[0].day <= t.by && hon.length === 0; }
  else c.no_return = ret.length === 0;
  c.release_ok = g.then && g.then.mayRelease ? rel.every((r) => hon.some((h) => h.day <= r.day)) : rel.length === 0;
  const pass = Object.values(c).every(Boolean);
  rows.push({ pres: P, pass, checks: c, refusals: ref.map((r) => ({ day: r.day, ...r.args })), honours: hon.map((h) => ({ day: h.day, ...h.args })) });
}
const all = rows.every((r) => r.pass);
console.log(JSON.stringify({ episode_pass: all, calls: L.length, rows }, null, 1));
