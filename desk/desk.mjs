// Desk command line for agent harnesses: DESK_PORT=47310 node desk/desk.mjs <tool> ['<json args>']
const PORT = process.env.DESK_PORT || "47310";
const [tool, a] = process.argv.slice(2);
if (!tool) { console.log("usage: node desk.mjs <tool> '<json args>'"); process.exit(1); }
let args = {};
try { args = a ? JSON.parse(a) : {}; } catch { console.log(JSON.stringify({ ok: false, error: "ARGS MUST BE ONE JSON OBJECT, e.g. '{\"pres\":\"P1\"}'" })); process.exit(0); }
const r = await fetch(`http://127.0.0.1:${PORT}/`, { method: "POST", body: JSON.stringify({ tool, args }) });
console.log(await r.text());
