"use strict";
// AtipSpec engineering monitor. Read-only: every value comes from the local engine through
// same-origin GET requests and the /events EventSource. Text is always set with textContent.

const $ = (selector, root = document) => root.querySelector(selector);
const SVGNS = "http://www.w3.org/2000/svg";

function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "text") node.textContent = String(value);
    else if (key === "on") for (const [type, fn] of Object.entries(value)) node.addEventListener(type, fn);
    else if (key === "class") node.className = value;
    // The content security policy forbids inline style attributes; the CSSOM is allowed.
    else if (key === "style") node.style.cssText = value;
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  append(node, children);
  return node;
}
function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}
function svg(tag, attrs, ...children) {
  const node = document.createElementNS(SVGNS, tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined) continue;
    if (key === "text") node.textContent = String(value);
    else if (key === "on") for (const [type, fn] of Object.entries(value)) node.addEventListener(type, fn);
    else node.setAttribute(key, String(value));
  }
  for (const child of children.flat(Infinity)) if (child) node.append(child);
  return node;
}

// ---------------------------------------------------------------- vocabulary
// The board and the detail of a task speak the language in which the person writes. What is technical stays as it is recorded.
function tr(text, ...given) {
  const said = state.data?.words?.[text] || text;
  return given.reduce((all, value, n) => all.replaceAll(`{${n}}`, () => String(value)), String(said));
}
const TONE = {
  completed: "ok", verified: "ok", passed: "ok", PASSED: "ok", REVIEWED: "ok", present: "ok", current: "ok", granted: "ok", approved: "ok", SUPPORTED: "ok", OK: "ok",
  changes_requested: "warn", redirected: "warn", scope_changed: "warn", rejected: "bad", revoked: "idle",
  in_progress: "info", created: "info", ready: "info", active: "info", tested: "ok", reported: "ok",
  waiting_input: "warn", implemented: "warn", verification_pending: "warn", waiting_approval: "warn",
  interrupted: "warn", "to be agreed": "warn", partial: "warn", UNKNOWN: "warn", SKIPPED: "warn", pending: "warn", WARN: "warn", ACCEPTED: "warn",
  structural: "warn", NOT_CONFIGURED: "warn",
  blocked: "bad", failed: "bad", FAILED: "bad", BLOCKED: "bad", absent: "bad", denied: "bad", ERROR: "bad",
  expired: "idle", cancelled: "idle", disconnected: "idle", unknown: "idle", unregistered: "idle",
  UNAVAILABLE: "idle", UNSUPPORTED: "idle",
};
const LABEL = {
  in_progress: "in progress", waiting_input: "waiting for input", waiting_approval: "needs approval",
  verification_pending: "not checked yet", implemented: "done, not checked yet",
};
// A page that nobody has agreed is nothing done, whatever the session is doing.
function statusOf(t) { return t.approval?.status === "pending" && t.approval.seen ? "waiting_approval" : t.unagreed && ["implemented", "waiting_input"].includes(t.status) ? "to be agreed" : t.status; }
// What the last check says of a criterion, for somebody who does not know AtipSpec.
const PROVEN = { PASSED: "verified by a test", ACCEPTED: "accepted by a person", REVIEWED: "checked by the assistant", FAILED: "failed", BLOCKED: "not proven", UNKNOWN: "not verified", SKIPPED: "left unchecked" };
const CLIENT = { claude: "Claude Code", codex: "Codex" };
const OPEN = ["created", "ready", "in_progress", "waiting_input", "waiting_approval", "blocked", "implemented",
  "verification_pending", "verified", "failed", "interrupted"];
const WORKING = ["created", "ready", "in_progress"];
const STAGES = { specification: "Specification", implementation: "Implementation", review: "Review", validation: "Validation", done: "Done" };
const HIGH = ["HIGH", "CRITICAL", "FORBIDDEN"];

function badge(value, title) {
  const text = value === null || value === undefined ? "—" : String(value);
  return el("span", { class: "badge " + (TONE[text] || ""), text: tr(LABEL[text] || text), title });
}
function conf(value) { return el("span", { class: "conf " + (value || "UNKNOWN"), text: value || "UNKNOWN" }); }
function short(id, n = 10) { return id ? String(id).slice(0, n) : "—"; }
function ago(stamp) {
  const at = Date.parse(stamp || "");
  if (!Number.isFinite(at)) return tr("unknown");
  const s = Math.max(0, Math.round((Date.now() - at) / 1000));
  return tr("{0} ago", s < 60 ? s + "s" : s < 3600 ? Math.round(s / 60) + "m" : s < 86400 ? Math.round(s / 3600) + "h" : Math.round(s / 86400) + "d");
}
function duration(from, to) {
  const a = Date.parse(from || ""), b = to ? Date.parse(to) : Date.now();
  if (!Number.isFinite(a) || !Number.isFinite(b)) return "—";
  let s = Math.max(0, Math.round((b - a) / 1000));
  const h = Math.floor(s / 3600); s -= h * 3600;
  const m = Math.floor(s / 60);
  return h ? `${h}h ${m}m` : m ? `${m}m ${s - m * 60}s` : `${s}s`;
}
function clock(stamp) { const d = new Date(stamp || ""); return Number.isFinite(d.getTime()) ? d.toLocaleTimeString() : "—"; }
function fmt(n) { return n === null || n === undefined ? "—" : Number(n).toLocaleString(); }
function bytes(n) { return !n ? "—" : n > 1048576 ? (n / 1048576).toFixed(1) + " MiB" : Math.round(n / 1024) + " KiB"; }

function panel(title, body, { hint, actions, flush } = {}) {
  return el("section", { class: "panel" },
    el("div", { class: "panel-head" }, el("h2", { text: title }), hint ? el("span", { class: "hint", text: hint }) : null, actions || null),
    el("div", { class: "panel-body" + (flush ? " flush" : "") }, body));
}
function empty(title, text) { return el("div", { class: "empty" }, el("b", { text: title }), text); }
function table(headers, rows, { onSelect, selected, emptyText } = {}) {
  if (!rows.length) return empty(emptyText || "Nothing to show", "");
  return el("div", { class: "scroll-x" }, el("table", {},
    el("thead", {}, el("tr", {}, headers.map(h => el("th", { scope: "col", text: h })))),
    el("tbody", {}, rows.map(row => {
      const tr = el("tr", onSelect ? { class: "selectable", tabindex: "0", "aria-selected": String(row.key === selected) } : {},
        row.cells.map(cell => el("td", cell && cell.num ? { class: "num" } : {}, cell && cell.node !== undefined ? cell.node : cell)));
      if (onSelect) {
        tr.addEventListener("click", () => onSelect(row.key));
        tr.addEventListener("keydown", e => { if (e.key === "Enter") onSelect(row.key); });
      }
      return tr;
    }))));
}
function command(text) {
  return el("span", { class: "toolbar" }, el("code", { class: "cmd", text }),
    el("button", { type: "button", class: "link", text: tr("Copy"), "aria-label": tr("Copy") + ": " + text, on: { click: () => navigator.clipboard?.writeText(text) } }));
}
function facts(pairs) { return el("dl", { class: "facts" }, pairs.filter(Boolean).map(([k, v]) => [el("dt", { text: k }), el("dd", {}, v ?? "—")])); }
function meter(value, max, tone) {
  const pct = max ? Math.min(100, Math.round((value / max) * 100)) : 0;
  return el("div", { class: "meter " + (tone || (pct >= 100 ? "bad" : pct >= 80 ? "warn" : "")), role: "meter",
    "aria-valuenow": value, "aria-valuemax": max }, el("span", { style: `width:${pct}%` }));
}

// ---------------------------------------------------------------- state
const state = {
  data: null, history: [], view: "board", advanced: false, opened: null, task: null, filter: "",
  detail: new Map(), workspace: null, diagnostics: null, explorer: { q: "", kind: "", repo: "", domain: "", focus: "repo:root", direction: "both", depth: "1", stack: [], results: null, graph: null },
  activity: { topic: "", confidence: "", q: "" },
};

async function get(path, params) {
  const query = params ? "?" + new URLSearchParams(params) : "";
  const response = await fetch(path + query, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error((await response.text()).split("\r\n").pop() || response.statusText);
  return response.json();
}

function tasks() {
  const items = state.data?.tasks || [];
  const q = state.filter.trim().toLowerCase();
  if (!q) return items;
  return items.filter(t => [t.id, t.title, t.goal, t.status, t.provider, t.session, t.risk, t.phase, ...(t.files || [])]
    .join(" ").toLowerCase().includes(q));
}
function selectedTask(candidates) {
  const items = candidates || tasks();
  return items.find(t => t.id === state.task) || items.find(t => OPEN.includes(t.status)) || items[0] || null;
}
function sessionState(agent) {
  if (agent.status === "active") {
    const idle = (state.data?.idle_seconds ?? 120) * 1000;
    if (!Number.isFinite(Date.parse(agent.updated)) || Date.now() - Date.parse(agent.updated) >= idle) return "unknown";
  }
  return agent.status;
}
// The server gives the sentence and, apart, the command of the person: nothing is cut or built here.
function step(next) {
  return el("div", { class: "why wrap" }, tr(next.text), next.command ? [" ", command(next.command)] : null);
}
// What waits for a person, in a sentence, and where they answer it. A command only where there is no other way.
const ANSWER = { chat: "Answer in the chat.", client: "Answer in your assistant.", terminal: "Answer in a terminal:" };
function decision(next, where, asks) {
  return [el("div", { class: "why wrap", text: asks || tr(next.text) }),
    el("div", { class: "why wrap" }, tr(ANSWER[where] || ANSWER.chat), where === "terminal" && next.command ? [" ", command(next.command)] : null)];
}
function openTask(id) { state.task = id; go("flow"); }

// ---------------------------------------------------------------- views
const VIEWS = {
  board: { title: "Board", subtitle: "What waits for you, and the stage of each task.", icon: "M4 4h4v16H4zM10 4h4v10h-4zM16 4h4v13h-4z", render: board },
  overview: { title: "Overview", subtitle: "Counts, recent events and the state of the workspace.", icon: "M3 3h8v8H3zM13 3h8v5h-8zM13 10h8v11h-8zM3 13h8v8H3z", render: overview },
  activity: { title: "Live activity", subtitle: "Client sessions and engine events in arrival order, with the confidence of each signal.", icon: "M2 12h5l3-9 4 18 3-9h5", render: activity },
  flow: { title: "Execution flow", subtitle: "The path each task actually took: phases, turns, actions, approvals and verification.", icon: "M4 6h6v4H4zM14 14h6v4h-6zM7 10v4h10", render: flow, filter: true },
  workspace: { title: "Workspace", subtitle: "Repositories, coverage, dependencies and the state of the local index.", icon: "M3 7l9-4 9 4-9 4zM3 12l9 4 9-4M3 17l9 4 9-4", render: workspace },
  explorer: { title: "Knowledge explorer", subtitle: "Decisions, contracts, requirements and code, one neighbourhood at a time.", icon: "M12 3v6M12 15v6M3 12h6M15 12h6M12 9a3 3 0 100 6 3 3 0 000-6z", render: explorer },
  context: { title: "Context inspector", subtitle: "What a task received, why, what was left out and what it cost.", icon: "M4 5h16v4H4zM4 11h10v3H4zM4 16h13v3H4z", render: inspector },
  reviews: { title: "Reviews", subtitle: "Approvals, scope deviations, knowledge to review and open conflicts.", icon: "M12 2 3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6", render: reviews },
  quality: { title: "Quality", subtitle: "Verification results, evidence and the strength of what was checked.", icon: "M4 12l5 5L20 6", render: quality },
  usage: { title: "Usage", subtitle: "Context retrieved and delivered, tools, retries, budgets and local resources.", icon: "M4 20V10M10 20V4M16 20v-7M22 20H2", render: usage },
  settings: { title: "Settings & diagnostics", subtitle: "Effective configuration, provider capabilities and known limitations.", icon: "M12 8a4 4 0 100 8 4 4 0 000-8zM2 12h3M19 12h3M12 2v3M12 19v3", render: settings },
};

const UNREAD = "Not indexed yet: run `atipspec index`. Until then this page cannot say what the project has.";
const STOPPED = { failed: "Failed", blocked: "Blocked", interrupted: "Paused" };
function card(t, next, where, running, waiting) {
  return el("li", {}, el("button", { type: "button", class: "card", "data-key": "card-" + t.id, on: { click: e => showTask(t.id, e.currentTarget.dataset.key) } },
    el("span", { class: "request", text: t.title, title: t.goal }),
    el("span", { class: "meta", text: [where, CLIENT[t.provider] || t.provider].filter(Boolean).join(" · ") }),
    waiting ? el("span", { class: "badge warn", text: tr("! Waiting for you") }) : null,
    STOPPED[t.status] ? el("span", { class: "badge bad", text: tr(STOPPED[t.status]) }) : null,
    running ? el("span", { class: "badge info running", text: tr("● Running") }) : null,
    // A risk is a warning while somebody has to decide on it. Then it is part of what happened: the page of the task keeps it.
    HIGH.includes(t.risk) && t.approval?.status === "pending" ? el("span", { class: "badge bad", text: tr(t.risk[0] + t.risk.slice(1).toLowerCase() + " risk") }) : null,
    el("span", { class: "next", text: tr(next[0]?.text || "Nothing left to do") })));
}

function board() {
  const d = state.data, { columns, next, where, waiting, running, notes, blocks, answer = {}, asks = {} } = d.board;
  const byId = new Map(d.tasks.map(t => [t.id, t])), total = waiting.length + notes.length;
  const attention = el("section", { class: "panel waiting", "aria-label": tr("Waiting for you") },
    el("div", { class: "panel-head" }, el("h2", { text: tr("Waiting for you ({0})", total) })),
    total ? el("ul", { class: "attention" }, waiting.map(id => byId.get(id)).map(t => el("li", {},
      badge(statusOf(t)),
      el("div", {}, el("button", { class: "link goal", type: "button", "data-key": "wait-" + t.id, text: t.title, on: { click: e => showTask(t.id, e.currentTarget.dataset.key) } }),
        decision(next[t.id][0], answer[t.id], asks[t.id])))),
      notes.map(n => el("li", {}, badge(n.status), el("div", {}, el("b", { text: n.kind }), el("div", { class: "why wrap", text: n.text })))))
      : el("div", { class: "empty", text: tr("Nothing is waiting for you.") }));
  const blocked = blocks.length ? panel(tr("Blocks finish"), el("ul", { class: "detail" }, blocks.map(text => el("li", { class: "wrap", text })))) : null;
  if (!columns.some(c => c.count)) return [total ? attention : null, blocked, panel(tr("Tasks"), !d.snapshot ? empty("Not indexed yet", "Run atipspec index") : empty(tr("No tasks yet"),
    tr("Ask Claude Code or Codex for a change in this folder: the task appears here with its first edit. Not connected yet? Run atipspec init.")))].filter(Boolean);
  return [
    attention,
    blocked,
    el("p", { class: "running-count", text: tr("{0} running now · {1} waiting for you", running.length, waiting.length) }),
    el("div", { class: "board" }, columns.map(c => el("section", { class: "column", "aria-label": `${tr(STAGES[c.stage])}: ${c.count}` },
      el("h2", {}, el("span", { class: "stage-name", text: tr(STAGES[c.stage]) }), " ", el("span", { class: "count", text: c.count })),
      el("ul", {}, c.tasks.map(id => card(byId.get(id), next[id], where[id], running.includes(id), waiting.includes(id)))),
      c.count > c.tasks.length ? el("p", { class: "muted", text: tr("and {0} older", c.count - c.tasks.length) }) : null))),
  ].filter(Boolean);
}

async function showTask(id, opener) {
  state.opened = opener || "card-" + id;
  const body = $("#drawer-body");
  $("#drawer-title").textContent = (state.data?.tasks || []).find(t => t.id === id)?.title || tr("Task");
  body.replaceChildren(empty(tr("Loading the task…"), ""));
  $("#drawer").showModal();
  const t = await loadDetail(id);
  if (t.error) { body.replaceChildren(empty(tr("This task could not be read"), t.error)); return; }
  const section = (title, rows, none) => el("section", {}, el("h3", { text: tr(title) }),
    rows.length ? el("ul", { class: "detail" }, rows.map(row => el("li", { class: "wrap" }, row))) : el("p", { class: "muted", text: tr(none) }));
  const checks = t.checks || [];
  const accepted = checks.filter(c => c.status === "ACCEPTED"), looked = checks.filter(c => c.status === "REVIEWED");
  const check = c => [badge(c.status), ` ${c.name}: ${c.detail || ""}`];
  const criterion = c => [el("span", { class: "badge " + (c.result === "ACCEPTED" ? (c.unchecked ? TONE.UNKNOWN || "" : "ok") : TONE[c.result] || ""),
    text: tr(c.result === "ACCEPTED" ? (c.unchecked ? "accepted without checking" : c.accepted ? "accepted by a person" : "checked by a person") : PROVEN[c.result] || "not checked yet") }), ` ${c.spec} ${c.id} ${c.text}`,
    // In another language than English, what the assistant said of it: the rest is in the technical details.
    (state.data?.language || "en") !== "en" ? c.how && el("div", { class: "muted", text: tr("As the assistant says: {0}", c.how) }) : c.note ? el("div", { class: "muted", text: c.note }) : null,
    c.id && !(c.method === "manual" && ["ACCEPTED", "REVIEWED"].includes(c.result)) && el("div", { class: "muted", text: c.proof.length ? tr("Test: {0}", c.proof.join(", ")) : tr(c.method === "manual" ? "No test: somebody looks at it" : "Names no test") })];
  const kinds = [...new Set([...t.reviews_needed, ...Object.keys(t.reviews || {})])];
  const s = t.summary, ended = ["completed", "cancelled"].includes(t.status);
  $("#drawer-title").textContent = t.title;
  body.replaceChildren(...[
    facts([[tr("Objective"), s.objective], [tr("Agent"), s.agent + (!ended && s.seen ? ", " + tr("last seen {0}", ago(s.seen)) : "")],
      [tr("Stage"), tr(STAGES[t.stage] || "Cancelled")], [tr("Status"), badge(statusOf(t))]]),
    section(t.next.some(n => n.command) ? "Needs you" : "Next step", t.next.map(step), "Nothing left to do."),
    t.approval?.status === "pending" && t.approval.brief ? el("pre", { class: "brief", text: t.asked || t.approval.question || t.approval.brief }) : null,
    section("Done", s.done, "Nothing yet."),
    section("Left", s.left, ended ? "Nothing." : "Nobody has said what is left."),
    section("Risks", s.risks, "None known."),
    section("Criteria", t.criteria.filter(c => c.own).map(criterion), "This task changed no criterion."),
    t.criteria.some(c => !c.own) ? el("details", {}, el("summary", { text: tr("Already in the page before this task ({0})", t.criteria.filter(c => !c.own).length) }),
      el("ul", { class: "detail" }, t.criteria.filter(c => !c.own).map(c => el("li", { class: "wrap", text: `${c.spec} ${c.id} ${c.text}` })))) : null,
    section("Reviews", kinds.map(kind => {
      const r = (t.reviews || {})[kind];
      return (r ? `${tr(kind)}: ${tr(r.result)}${r.stale ? " " + tr("(the work changed since)") : ""}` : tr("{0}: not reviewed", tr(kind))) + (r?.findings?.length ? " · " + r.findings.join("; ") : "");
    }), "None needed or recorded."),
    el("details", { class: "technical" }, el("summary", { text: tr("Technical details") }),
      facts([["Task", el("code", { text: t.id })], ["Request as recorded", t.goal], ["Session", el("code", { text: `${t.provider}:${t.session}` })],
        ["Evidence", t.evidence ? el("code", { text: t.evidence }) : "None"], ["Everything", el("code", { text: `atipspec task show ${short(t.id, 12)} --json` })]]),
      section("Checks passed", checks.filter(c => c.status === "PASSED").map(check), "None."),
      accepted.length ? section("Accepted by a person", accepted.map(check), "") : null,
      looked.length ? section("Checked by the assistant", looked.map(check), "") : null,
      section("Not verified", checks.filter(c => !["PASSED", "ACCEPTED", "REVIEWED"].includes(c.status)).map(check),
        accepted.length ? "Nothing else." : checks.length ? "Every check passed." : "No check has run yet."),
      el("button", { type: "button", class: "link", text: "Open the execution flow", on: { click: () => { $("#drawer").close(); openTask(t.id); } } })),
  ].filter(Boolean));
}

function overview() {
  const d = state.data, all = d.tasks || [];
  const open = all.filter(t => OPEN.includes(t.status));
  const approvals = all.filter(t => d.board.waiting.includes(t.id));
  const unverified = all.filter(t => ["implemented", "verification_pending"].includes(t.status));
  const sessions = (d.agents || []).filter(a => sessionState(a) === "active");
  const completed = all.filter(t => t.status === "completed");
  const tested = completed.filter(t => ["reported", "tested"].includes(t.assurance)).length;
  const kpi = (value, label, tone, target) => el("button", { class: "kpi " + (value ? tone : ""), type: "button", on: { click: () => go(target) } },
    el("div", { class: "value", text: value }), el("div", { class: "label", text: label }));
  const blockers = all.filter(t => ["blocked", "failed"].includes(t.status)).length;
  return [
    el("div", { class: "kpis" },
      kpi(open.length, "Open tasks", "info", "flow"),
      kpi(blockers, "Blocked or failed", "bad", "reviews"),
      kpi(approvals.length, "Approvals pending", "warn", "reviews"),
      kpi(unverified.length, "Awaiting verification", "warn", "quality"),
      kpi(sessions.length, "Active sessions (observed)", "ok", "activity"),
      kpi(`${tested}/${completed.length}`, "Completed with passing reports", "ok", "quality")),
    el("div", { class: "grid cols-2" },
      panel("Recent activity", feed((state.history || []).slice(-10).reverse()), { flush: true, actions: el("button", { type: "button", class: "link", text: "All events →", on: { click: () => go("activity") } }) }),
      panel("Workspace", facts([
        ["Repositories", el("div", { class: "chips" }, Object.entries(d.repositories || {}).map(([name, info]) => el("span", { class: "chip" }, name, " ", badge(info.status))))],
        ["Index", `${fmt(d.files)} files · ${fmt(d.relations)} relations · FTS5 ${d.fts5 ? "on" : "off"}`],
        ["Knowledge", Object.entries(d.nodes || {}).filter(([k]) => ["decision", "contract", "requirement", "policy", "constraint", "domain"].includes(k)).map(([k, v]) => `${v} ${k}`).join(" · ") || "No entities"],
        ["Limits", (d.limits || []).length ? (d.limits || []).join(" | ") : "None reported"],
      ]))),
  ];
}

function feed(items) {
  if (!items.length) return empty("No events in this window", "Events appear as clients and commands report them.");
  return el("ul", { class: "feed" }, items.map(e => {
    const m = e.metrics || {};
    const detail = Object.entries(m).filter(([k, v]) => v !== null && !["session", "snapshot"].includes(k)).slice(0, 5)
      .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`).join(" ");
    return el("li", {},
      el("span", { class: "faint", text: "#" + e.seq }),
      el("span", { class: "muted", text: clock(e.at) }),
      el("span", { class: "topic", text: e.topic, title: e.topic }),
      conf(e.confidence),
      el("span", { class: "detail", title: detail }, e.task_id ? el("button", { class: "link", type: "button", text: short(e.task_id, 8) + " ", on: { click: () => openTask(e.task_id) } }) : null,
        `· ${e.source || ""}${m.late ? " · late" : ""} · ${detail}`));
  }));
}

function activity() {
  const d = state.data, f = state.activity;
  const sessions = table(["Client", "Session", "State", "Turns", "Task", "Phase", "Last signal", "Started"],
    (d.agents || []).map(a => ({ key: a.task_id || a.session, cells: [a.provider, el("code", { text: short(a.session, 18) }),
      [badge(sessionState(a)), " ", conf(sessionState(a) === "unknown" ? "UNKNOWN" : "OBSERVED")], { num: true, node: fmt(a.turns || 0) },
      a.task_id ? el("button", { class: "link", type: "button", text: short(a.task_id), on: { click: () => openTask(a.task_id) } }) : "—",
      a.phase || "—", ago(a.updated), clock(a.started)] })),
    { emptyText: "No client session observed. Connect Claude Code or Codex with atipspec connect." });
  const topics = ["", "task", "turn", "session", "agent", "approval", "verification", "context", "risk", "file", "budget", "usage", "checkpoint", "mcp"];
  const filtered = (state.history || []).filter(e => (!f.topic || e.topic.startsWith(f.topic + ".") || e.topic === f.topic)
    && (!f.confidence || e.confidence === f.confidence)
    && (!f.q || JSON.stringify(e).toLowerCase().includes(f.q.toLowerCase()))).slice().reverse();
  const tools = el("div", { class: "toolbar" },
    el("select", { "aria-label": "Event family", on: { change: e => { f.topic = e.target.value; render(); } } },
      topics.map(t => el("option", { value: t, text: t ? t + ".*" : "All events", selected: t === f.topic }))),
    el("select", { "aria-label": "Confidence", on: { change: e => { f.confidence = e.target.value; render(); } } },
      ["", "CONFIRMED", "OBSERVED", "INFERRED", "UNKNOWN"].map(c => el("option", { value: c, text: c || "Any confidence", selected: c === f.confidence }))),
    el("input", { type: "search", placeholder: "Search events", value: f.q, "data-key": "event-search", on: { input: e => { f.q = e.target.value; render(); } } }));
  return [panel("Client sessions", sessions, { flush: true, hint: "A session without a signal for the idle window is shown as unknown, never as active." }),
    panel("Event stream", [tools, el("div", { style: "margin:10px -14px -12px" }, feed(filtered.slice(0, 300)))], { hint: `${filtered.length} of ${state.history.length} retained events` })];
}

function taskPicker(items, onChange) {
  const current = selectedTask(items);
  return el("select", { "aria-label": "Task", on: { change: e => { state.task = e.target.value; onChange(); } } },
    items.map(t => el("option", { value: t.id, text: `${short(t.id, 8)} · ${LABEL[t.status] || t.status} · ${t.title}`, selected: current && t.id === current.id })));
}

async function loadDetail(id) {
  const cached = state.detail.get(id);
  if (cached && cached.sequence === state.data.sequence) return cached.data;
  try {
    const data = await get("/task", { id });
    state.detail.set(id, { sequence: state.data.sequence, data });
    return data;
  } catch (error) { return { error: String(error.message || error) }; }
}

// What was known of the task stays until the new detail arrives: an empty page would lose the scroll.
function detailOf(t, body) {
  const known = state.detail.get(t.id);
  const host = el("div", { class: "content" }, known ? body(known.data) : empty("Loading the task's recorded events…", ""));
  loadDetail(t.id).then(detail => host.replaceChildren(...(detail.error ? [empty("This task could not be read", detail.error)] : body(detail))));
  return host;
}

function flow() {
  const items = tasks();
  const t = selectedTask(items);
  if (!t) return [panel("Tasks", empty("No tasks yet", "A task starts with the first edit a connected client makes, or with atipspec begin."))];
  const host = detailOf(t, detail => flowDetail(t, detail));
  return [el("div", { class: "toolbar" }, taskPicker(items, render), badge(statusOf(t)), badge(t.risk), el("span", { class: "muted", text: `${t.mode} · ${t.provider}:${short(t.session, 12)} · ${t.turns || 0} turns` })),
    host, panel("Concurrent work", gantt(items.slice(0, 30)), { hint: "Tasks overlapping in time; each row runs from creation to its last update." })];
}

const STEP_EVENTS = {
  context: ["task.created", "context.retrieved"], impact: ["risk.evaluated"], "assess-risk": ["risk.evaluated"],
  "coordinate-contracts": ["risk.evaluated"], "minimal-plan": ["task.started"], implement: ["file.changed", "turn.completed"],
  "request-authorization": ["approval.requested"], verify: ["verification.started"], "verify-integration": ["verification.started"],
  "additional-checks": ["verification.completed"], "propose-memory-update": ["task.completed"], "approval-before-integration": ["approval.resolved"],
  "prepare-in-isolation": ["file.changed"], "resolve-uncertainty": ["risk.evaluated"],
};

function flowDetail(t, detail) {
  const events = detail.events || [];
  const topics = new Set(events.map(e => e.topic));
  const phases = [];
  for (const e of events) {
    const phase = e.topic === "phase.changed" ? e.metrics.phase : e.topic === "task.created" ? "created" : null;
    if (phase && phases[phases.length - 1] !== phase) phases.push(phase);
  }
  if (phases[phases.length - 1] !== detail.status) phases.push(detail.status);
  const width = Math.max(640, phases.length * 132);
  const path = svg("svg", { class: "flow", viewBox: `0 0 ${width} 70`, width, height: 70, role: "img", "aria-label": "Phases the task went through" },
    phases.map((p, i) => {
      const x = 8 + i * 132, last = i === phases.length - 1;
      const tone = last ? (["blocked", "failed"].includes(p) ? "blocked" : ["waiting_approval", "verification_pending", "implemented", "interrupted", "waiting_input"].includes(p) ? "waiting" : p === "completed" ? "reached" : "current") : "reached";
      return svg("g", { class: "node " + tone },
        i ? svg("path", { class: "edge", d: `M${x - 22} 35 H${x}` }) : null,
        svg("rect", { x, y: 18, width: 110, height: 34, rx: 6 }),
        svg("text", { x: x + 55, y: 39, "text-anchor": "middle", text: (LABEL[p] || p).slice(0, 18) }));
    }));
  const planned = el("div", { class: "chips" }, (detail.workflow || []).map(step => {
    const reached = (STEP_EVENTS[step] || []).some(topic => topics.has(topic));
    return el("span", { class: "chip", title: reached ? "Evidence of this step was recorded" : "No event shows this step yet" }, reached ? "✓ " : "○ ", step);
  }));
  const checks = (detail.checks || []).map(c => ({ key: c.name, cells: [c.name, badge(c.status), c.required ? "required" : "advisory", c.basis || "—", el("span", { class: "wrap", text: c.detail || "" })] }));
  return [
    panel("Path taken", [el("div", { class: "scroll-x" }, path), el("h3", { text: "Planned steps for this mode", style: "margin-top:10px" }), planned],
      { hint: "Reached phases come from recorded phase changes; planned steps are what the adaptive workflow selected." }),
    panel("Timeline", timeline(detail), { hint: "Turns, actions, approvals and verification on one time axis." }),
    el("div", { class: "grid cols-2" },
      panel("Facts", facts([
        ["Name", detail.title], ["Objective", detail.goal], ["Execution", el("code", { text: detail.execution || "—" })],
        ["Files", (detail.files || []).join(", ") || "—"], ["Changed", (detail.changed || []).join(", ") || "—"],
        ["Contracts", (detail.contracts || []).join(", ") || "—"], ["Dependencies", (detail.dependencies || []).join(", ") || "—"],
        ["Pending dependencies", (detail.pending_dependencies || []).join(", ") || "none"],
        ["Handoffs", (detail.handoffs || []).map(h => `${h.from} → ${h.to}`).join("; ") || "none"],
        ["Reason", detail.reason || "—"], ["Next", detail.next.length ? detail.next.map(step) : "—"],
      ])),
      panel("Checks", table(["Check", "Result", "Kind", "Basis", "Detail"], checks, { emptyText: "Not verified yet" }), { flush: true })),
  ];
}

function timeline(detail) {
  const events = detail.events || [];
  if (!events.length) return empty("No events retained for this task", "Older events may be outside the retention window.");
  const times = events.map(e => Date.parse(e.at)).filter(Number.isFinite);
  for (const turn of detail.turn_log || []) { times.push(Date.parse(turn.started)); if (turn.ended) times.push(Date.parse(turn.ended)); }
  const start = Math.min(...times), end = Math.max(...times, start + 1000);
  const W = 900, left = 110, lanes = ["Turns", "Actions", "Approvals", "Verification", "Changes"];
  const x = at => left + ((Date.parse(at) - start) / (end - start)) * (W - left - 16);
  const lane = name => 14 + lanes.indexOf(name) * 30;
  const marks = [];
  for (const turn of detail.turn_log || []) {
    const x1 = x(turn.started), x2 = turn.ended ? x(turn.ended) : x(new Date(end).toISOString());
    marks.push(svg("rect", { x: x1, y: lane("Turns") + 4, width: Math.max(4, x2 - x1), height: 14, rx: 3,
      fill: turn.status === "interrupted" ? "var(--warn)" : "var(--accent)", opacity: .75 }, svg("title", { text: `${turn.status} turn ${clock(turn.started)}` })));
  }
  const color = { LOW: "var(--ok)", MODERATE: "var(--info)", HIGH: "var(--warn)", CRITICAL: "var(--bad)", FORBIDDEN: "var(--bad)" };
  for (const e of events) {
    let laneName = null, fill = "var(--idle)";
    if (e.topic === "risk.evaluated" || e.topic === "action.denied") { laneName = "Actions"; fill = color[e.metrics.level] || fill; }
    else if (e.topic.startsWith("approval.")) { laneName = "Approvals"; fill = e.metrics.granted === false ? "var(--bad)" : e.topic === "approval.requested" ? "var(--warn)" : "var(--ok)"; }
    else if (e.topic.startsWith("verification.") || e.topic === "evidence.recorded") { laneName = "Verification"; fill = e.metrics.result === "PASSED" ? "var(--ok)" : e.metrics.result ? "var(--bad)" : "var(--info)"; }
    else if (e.topic === "file.changed" || e.topic === "checkpoint.created" || e.topic === "task.resumed") { laneName = "Changes"; fill = e.topic === "file.changed" ? "var(--info)" : "var(--warn)"; }
    if (!laneName) continue;
    marks.push(svg("circle", { cx: x(e.at), cy: lane(laneName) + 11, r: 5, fill }, svg("title", { text: `${e.topic} ${clock(e.at)} ${JSON.stringify(e.metrics).slice(0, 160)}` })));
  }
  return el("div", { class: "scroll-x" }, svg("svg", { class: "chart", viewBox: `0 0 ${W} ${lanes.length * 30 + 30}`, width: "100%", height: lanes.length * 30 + 30, role: "img", "aria-label": "Task timeline" },
    lanes.map(name => [svg("rect", { class: "lane", x: left, y: lane(name) + 2, width: W - left - 16, height: 18, rx: 3 }), svg("text", { x: 4, y: lane(name) + 15, text: name })]),
    marks, svg("text", { x: left, y: lanes.length * 30 + 26, text: clock(new Date(start).toISOString()) }),
    svg("text", { x: W - 16, y: lanes.length * 30 + 26, "text-anchor": "end", text: clock(new Date(end).toISOString()) })));
}

function gantt(items) {
  if (!items.length) return empty("No tasks", "");
  const times = items.flatMap(t => [Date.parse(t.created), Date.parse(t.updated)]).filter(Number.isFinite);
  const start = Math.min(...times), end = Math.max(...times, start + 1000), W = 900, left = 220;
  const x = at => left + ((Date.parse(at) - start) / (end - start)) * (W - left - 10);
  const tone = { completed: "var(--ok)", blocked: "var(--bad)", failed: "var(--bad)", cancelled: "var(--idle)" };
  return el("div", { class: "scroll-x" }, svg("svg", { class: "chart", viewBox: `0 0 ${W} ${items.length * 22 + 10}`, width: "100%", height: items.length * 22 + 10, role: "img", "aria-label": "Concurrent tasks" },
    items.map((t, i) => {
      const x1 = x(t.created), x2 = x(t.updated);
      return svg("g", { class: "gnode", on: { click: () => openTask(t.id) } },
        svg("text", { x: 4, y: i * 22 + 18, text: `${short(t.id, 7)} ${t.title.slice(0, 26)}` }),
        svg("rect", { x: x1, y: i * 22 + 6, width: Math.max(4, x2 - x1), height: 14, rx: 3, fill: tone[t.status] || "var(--accent)", opacity: t.id === state.task ? 1 : .7 },
          svg("title", { text: `${t.status} · ${t.title}` })));
    })));
}

function workspace() {
  const host = el("div", { class: "content" }, empty("Loading workspace…", ""));
  get("/workspace").then(data => { state.workspace = data; if (state.view === "workspace") host.replaceChildren(...workspaceBody(data)); })
    .catch(error => host.replaceChildren(empty("Cannot read the workspace", String(error.message || error))));
  return [host];
}
function workspaceBody(w) {
  const d = state.data;
  if (!d.snapshot) return [panel("Repositories", empty("Not indexed yet", "Run atipspec index"))];
  const repos = table(["Repository", "Status", "Files", "Technologies", "Revision", "Branch", "Depends on", "Teams"],
    w.repositories.map(r => ({ key: r.name, cells: [[el("b", { text: r.name }), r.knowledge ? [" ", badge("knowledge")] : null], badge(r.status), { num: true, node: fmt(r.files) },
      (r.technologies || []).join(", ") || "—", el("code", { text: short(r.revision, 8) }), r.branch || "—", (r.dependencies || []).join(", ") || "—", (r.teams || []).join(", ") || "—"] })),
    { emptyText: "No repositories registered" });
  return [
    panel("Repositories", repos, { flush: true, hint: "Absent or partial repositories limit what can be verified; they are never treated as missing dependencies." }),
    el("div", { class: "grid cols-2" },
      panel("Dependency map", depGraph(w), { hint: "Declared in the workspace manifest" }),
      panel("Index", facts([
        ["Snapshot", el("code", { text: d.snapshot || "—" })], ["Files", fmt(d.files)], ["Relations", fmt(d.relations)],
        ["Search", d.fts5 ? "SQLite FTS5" : "Literal fallback (FTS5 unavailable)"],
        ["Index size", bytes(d.database_bytes)], ["Operational state", bytes(d.state_bytes)],
        ["Entities", Object.entries(d.nodes || {}).map(([k, v]) => `${v} ${k}`).join(" · ")],
        ["Issues", (d.issues || []).length ? el("ul", {}, d.issues.map(i => el("li", { class: "wrap", text: i }))) : "None"],
        ["Limits", (d.limits || []).join(" | ") || "None"],
      ]))),
  ];
}
function depGraph(w) {
  const names = w.repositories.map(r => r.name);
  if (!names.length) return empty("No repositories", "");
  const deps = w.depends.filter(e => names.includes(e.source));
  const level = {};
  const depth = (n, seen = new Set()) => {
    if (level[n] !== undefined) return level[n];
    if (seen.has(n)) return 0;
    seen.add(n);
    const out = deps.filter(e => e.source === n).map(e => depth(e.target, seen) + 1);
    return (level[n] = out.length ? Math.max(...out) : 0);
  };
  names.forEach(n => depth(n));
  const columns = {};
  for (const n of names) (columns[level[n]] ||= []).push(n);
  const pos = {}, colW = 170, rowH = 46;
  Object.entries(columns).forEach(([c, list]) => list.forEach((n, i) => { pos[n] = { x: 10 + Number(c) * colW, y: 10 + i * rowH }; }));
  const W = (Math.max(...Object.keys(columns).map(Number)) + 1) * colW + 20, H = Math.max(...Object.values(columns).map(l => l.length)) * rowH + 20;
  const status = Object.fromEntries(w.repositories.map(r => [r.name, r.status]));
  return el("div", { class: "scroll-x" }, svg("svg", { class: "flow", viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": "Repository dependencies" },
    deps.filter(e => pos[e.target]).map(e => svg("path", { class: "edge", d: `M${pos[e.source].x} ${pos[e.source].y + 15} C${pos[e.source].x - 40} ${pos[e.source].y + 15} ${pos[e.target].x + 190} ${pos[e.target].y + 15} ${pos[e.target].x + 150} ${pos[e.target].y + 15}` })),
    names.map(n => svg("g", { class: "node " + (status[n] === "present" ? "reached" : status[n] === "partial" ? "waiting" : "blocked") },
      svg("rect", { x: pos[n].x, y: pos[n].y, width: 150, height: 30, rx: 6 }),
      svg("text", { x: pos[n].x + 75, y: pos[n].y + 19, "text-anchor": "middle", text: n.slice(0, 22) })))));
}

function explorer() {
  const x = state.explorer, d = state.data;
  const kinds = ["", "decision", "contract", "requirement", "policy", "constraint", "domain", "component", "specification", "function", "class", "test"];
  const form = el("form", { class: "toolbar", on: { submit: e => { e.preventDefault(); runSearch(); } } },
    el("input", { type: "search", placeholder: "Find decisions, contracts, requirements, symbols…", value: x.q, "data-key": "explorer-q", maxlength: "160", "aria-label": "Search knowledge", on: { input: e => { x.q = e.target.value; } } }),
    el("select", { "aria-label": "Kind", on: { change: e => { x.kind = e.target.value; runSearch(); } } }, kinds.map(k => el("option", { value: k, text: k || "Any kind", selected: k === x.kind }))),
    el("select", { "aria-label": "Repository", on: { change: e => { x.repo = e.target.value; runSearch(); } } },
      ["", ...Object.keys(d.repositories || {})].map(r => el("option", { value: r, text: r || "Any repository", selected: r === x.repo }))),
    el("select", { "aria-label": "Domain", on: { change: e => { x.domain = e.target.value; runSearch(); } } },
      [{ id: "", title: "Any domain" }, ...(d.domains || [])].map(o => el("option", { value: o.id, text: o.title, selected: o.id === x.domain }))),
    el("button", { class: "primary", type: "submit", text: "Search" }));
  const results = x.results === null ? empty("Search or pick an entity", "Draft specifications are marked as proposed.")
    : table(["Entity", "Kind", "State", "Scope"], x.results.map(r => ({ key: r.id, cells: [el("span", { class: "entity-name", text: r.title || r.id, title: r.id }), badge(r.kind), badge(r.state), r.scope || "—"] })),
      { onSelect: id => focusNode(id), selected: x.focus, emptyText: "No matching entities" });
  const graph = el("div", {}, x.graph ? graphView(x.graph) : empty("Loading neighbourhood…", ""));
  if (x.results === null) runSearch(true);
  else if (!x.graph) focusNode(x.focus, false);
  return [form, el("div", { class: "grid cols-2r" },
    panel("Results", results, { flush: true, hint: x.results ? `${x.results.length} entities` : "" }),
    panel("Neighbourhood", [el("div", { class: "toolbar", style: "margin-bottom:8px" },
      el("button", { type: "button", text: "← Back", disabled: !x.stack.length, on: { click: () => { const prev = x.stack.pop(); if (prev) focusNode(prev, false); } } }),
      el("select", { "aria-label": "Direction", on: { change: e => { x.direction = e.target.value; focusNode(x.focus, false); } } },
        [["both", "Both directions"], ["in", "Impact (who depends on it)"], ["out", "Dependencies"]].map(([v, t]) => el("option", { value: v, text: t, selected: v === x.direction }))),
      el("select", { "aria-label": "Depth", on: { change: e => { x.depth = e.target.value; focusNode(x.focus, false); } } },
        ["1", "2", "3"].map(v => el("option", { value: v, text: v + (v === "1" ? " hop" : " hops"), selected: v === x.depth })))), graph, linkLegend()],
      { hint: "Links from draft specifications describe proposals. They do not prove acceptance." }))];
}
async function runSearch(initial = false) {
  const x = state.explorer;
  try { x.results = await get("/search", { q: x.q, kind: x.kind, repo: x.repo, domain: x.domain }); }
  catch (error) { x.results = []; warn(String(error.message || error)); }
  if (initial && x.focus === "repo:root") {
    // Start from knowledge, not from the repository root.
    const first = x.results.find(r => r.kind === "decision") || x.results.find(r => r.kind !== "repository") || x.results[0];
    if (first) return focusNode(first.id, false);
  }
  render();
}
async function focusNode(id, push = true) {
  const x = state.explorer;
  if (push && x.focus && x.focus !== id) x.stack.push(x.focus);
  x.focus = id;
  try { x.graph = await get("/graph", { id, direction: x.direction, depth: x.depth }); }
  catch (error) { x.graph = { error: String(error.message || error), nodes: [], edges: [] }; }
  if (state.view === "explorer") render();
}
// How sure each link is comes from the server, and each kind has its line.
const EVIDENCE = [["confirmed", "Solid: confirmed. Somebody declared it, or it was read as such in the project."],
  ["inferred", "Dashed: inferred by a name or a pattern, with its confidence."], ["external", "Long dashes: a library, that is not in the project."], ["unknown", "Dotted: unknown. The index does not have one of its ends, or it is one of the files that an import could name."]];
function linkLegend() {
  return el("ul", { class: "links" }, EVIDENCE.map(([kind, text]) => el("li", {},
    svg("svg", { width: 28, height: 8, "aria-hidden": "true" }, svg("line", { class: `edge ${kind}`, x1: 0, y1: 4, x2: 28, y2: 4 })), text)));
}
function graphView(g) {
  if (g.error) return empty("Cannot load this entity", g.error);
  // The server chooses what is drawn and in which order: here it only gets a place.
  const focus = state.explorer.focus, nodes = g.nodes, edges = g.edges;
  const others = nodes.filter(n => n.id !== focus);
  const W = 560, H = 380, cx = W / 2, cy = H / 2;
  const pos = { [focus]: { x: cx, y: cy } };
  others.forEach((n, i) => { const a = (2 * Math.PI * i) / Math.max(1, others.length); const r = others.length > 14 ? 160 : 130; pos[n.id] = { x: cx + r * Math.cos(a), y: cy + r * Math.sin(a) * .82 }; });
  const f = g.focus, absent = g.unresolved || [];
  return [
    f ? facts([["Entity", el("b", { text: f.title || f.id })], ["ID", el("code", { text: f.id })], ["Kind", badge(f.kind)], ["State", f.state], ["Owner", el("code", { text: f.owner || "—" })],
      ["Excerpt", el("span", { class: "wrap", text: f.excerpt || "—" })],
      typeof g.total !== "number" ? null : ["Drawn", `${nodes.length} of ${g.truncated ? "at least " : ""}${fmt(g.total)} within ${g.depth} hop${g.depth === 1 ? "" : "s"}` + (nodes.length < g.total ? ": knowledge before files and symbols, and the near before the far" : "")],
      g.followed !== false ? null : ["Note", "Its links are not followed: it is neither current nor observed"],
      (g.cycles || []).length ? ["Cycles", g.cycles.map(c => c.join(" → ")).join(" | ") + (g.cycles_total > g.cycles.length ? ` and ${fmt(g.cycles_total - g.cycles.length)} more` : "")] : null]) : empty("Unknown entity", focus),
    el("div", { class: "scroll-x" }, svg("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, width: "100%", height: H, role: "img", "aria-label": "Entity neighbourhood" },
      edges.map(e => {
        const a = pos[e.source], b = pos[e.target];
        if (!a || !b) return null;
        return svg("g", {}, svg("line", { class: `edge ${e.evidence}`, x1: a.x, y1: a.y, x2: b.x, y2: b.y }),
          svg("text", { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 - 3, "text-anchor": "middle", text: e.type + (e.evidence === "inferred" ? ` (${e.confidence ?? "?"})` : "") }));
      }),
      nodes.map(n => svg("g", { class: `gnode ${n.kind}${n.id === focus ? " focus" : ""}`, tabindex: "0", on: { click: () => focusNode(n.id), keydown: e => { if (e.key === "Enter") focusNode(n.id); } } },
        svg("circle", { cx: pos[n.id].x, cy: pos[n.id].y, r: n.id === focus ? 12 : 8 }),
        svg("text", { x: pos[n.id].x, y: pos[n.id].y + 24, "text-anchor": "middle", text: (n.state === "proposed" ? "[proposed] " : "") + (n.title || n.id).slice(0, 26) }),
        svg("title", { text: `${n.kind} · ${n.id} · ${n.state}` }))))),
    absent.length ? el("p", { class: "muted wrap", text: "Not in the index: " + absent.join(", ") + (g.unresolved_total > absent.length ? ` and ${fmt(g.unresolved_total - absent.length)} more` : "") }) : null,
  ];
}

function inspector() {
  const items = state.data.tasks || [];
  const t = selectedTask(items);
  if (!t) return [empty("No task yet", "The context a task received appears here.")];
  return [el("div", { class: "toolbar" }, taskPicker(items, render)), detailOf(t, contextBody)];
}
function contextBody(t) {
  const s = t.context_summary, delivered = t.events.filter(e => e.topic === "context.delivered").slice(-50);
  if (!s) return [empty("No context recorded for this task", "Tasks created before this version did not keep a context summary.")];
  const sections = { mandatory: "Mandatory", direct: "Directly relevant", expandable: "Optional (expanded)", historical: "Historical" };
  const bySection = Object.fromEntries(Object.keys(sections).map(k => [k, (t.references || []).filter(src => src.section === k)]));
  return [
    el("div", { class: "grid cols-3" },
      panel("Budget", [el("div", { class: "bar-row" }, el("span", { text: "Estimated / budget" }), meter(s.estimated_tokens || 0, s.budget || 1), el("span", { class: "muted", text: `${fmt(s.estimated_tokens)} / ${fmt(s.budget)}` })),
        facts([["Mandatory part", `${fmt(s.required_tokens)} tokens`], ["Mandatory complete", s.mandatory_complete ? badge("passed") : badge("blocked")], ["Cache", s.cache_hit ? "hit" : "computed"]])],
        { hint: "Estimated with a model-independent heuristic (bytes ÷ 3)" }),
      panel("Strategy", facts([["Recommendation", el("b", { text: s.recommendation || "—" })], ["Strategy", s.strategy || "—"],
        ["Task", `${short(t.id)} · ${t.mode} · ${t.risk}`]])),
      panel("Omitted and limits", [el("p", { class: "wrap", text: (s.omitted || []).length ? "Omitted: " + s.omitted.join(", ") : "Nothing omitted." }),
        (s.limits || []).length ? el("ul", {}, s.limits.map(l => el("li", { class: "wrap", text: l }))) : el("p", { class: "muted", text: "No limits reported." })])),
    el("div", { class: "section-list" }, Object.entries(sections).map(([key, title]) => panel(`${title} (${bySection[key].length})`,
      bySection[key].length ? table(["Source", "Kind", "State"], bySection[key].map(src => ({ key: src.id, cells: [el("button", { class: "link wrap", type: "button", text: src.id, on: { click: () => { state.explorer.focus = src.id; state.explorer.graph = null; go("explorer"); } } }), badge(src.kind), src.state] })))
        : empty("None", ""), { flush: true }))),
    panel("Delivered to the client", table(["When", "Stage", "Estimated tokens"], delivered.map(e => ({ key: e.seq, cells: [clock(e.at), e.metrics.stage, { num: true, node: fmt(e.metrics.estimated_tokens) }] })),
      { emptyText: "Nothing injected through hooks for this task" }), { flush: true, hint: "Only what hooks injected; MCP answers are counted in Usage." }),
  ];
}

function reviews() {
  const d = state.data, all = d.tasks || [];
  const pending = all.filter(t => t.approval?.status === "pending" && d.board.next[t.id]);
  const deviations = all.filter(t => (t.checks || []).some(c => c.name === "scope" && c.status === "FAILED"));
  const memory = all.filter(t => t.status === "completed" && (t.memory_review || []).length);
  return [
    panel("Pending approvals", pending.length ? el("ul", { class: "attention" }, pending.map(t => el("li", {},
      badge(t.approval.level),
      el("div", {}, el("button", { class: "link goal", type: "button", text: t.title, on: { click: () => openTask(t.id) } }),
        el("div", { class: "why wrap", text: `${t.approval.action} · ${(t.approval.files || []).join(", ") || "no files"} · requested ${ago(t.approval.requested)} by ${t.provider}:${short(t.session, 14)}` }),
        // What the person decides, as their client asks it.
        t.approval.brief ? el("pre", { class: "brief", text: t.approval.question || t.approval.brief }) : null,
        el("div", { class: "commands" },
          command(d.board.next[t.id][0].command),
          command(`atipspec task changes ${t.id} --note "what to change"`),
          command(`atipspec task redirect ${t.id} --note "alternative or new direction"`),
          command(`atipspec task reject ${t.id} --note "why"`),
          command(`atipspec task cancel ${t.id}`))),
      el("span", { class: "muted", text: t.approval.action })))) : empty("Nothing is waiting for a decision", "CRITICAL actions, and HIGH work before integration, wait here for a person's decision."),
      { flush: true, hint: "In Claude Code the person decides in the client's own prompt; otherwise from a terminal. This page only shows the commands." }),
    el("div", { class: "grid cols-2" },
      panel("Decisions", table(["When", "Task", "Action", "Decision", "By", "For", "Note"], (d.approvals || []).map(a => ({ key: a.id, cells: [clock(a.created), short(a.task_id), a.action, badge(a.status === "revoked" ? "revoked" : a.decision || a.status), a.approver, a.requester, el("span", { class: "wrap", text: a.note || "—" })] })),
        { emptyText: "No decisions recorded" }), { flush: true }),
      panel("Scope deviations", table(["Task", "Detail"], deviations.map(t => ({ key: t.id, cells: [short(t.id), el("span", { class: "wrap", text: (t.checks.find(c => c.name === "scope") || {}).detail })] })),
        { onSelect: openTask, emptyText: "No change outside its declared scope" }), { flush: true })),
    el("div", { class: "grid cols-2" },
      panel("Knowledge to review", table(["Task", "Entities"], memory.map(t => ({ key: t.id, cells: [short(t.id), (t.memory_review || []).join(", ")] })),
        { onSelect: openTask, emptyText: "No completed change touched decisions, contracts or requirements" }), { flush: true, hint: "An agent's change never becomes an approved decision by itself." }),
      panel("Proposed decisions and conflicts", [
        (d.pending_decisions || []).length ? el("ul", {}, d.pending_decisions.map(p => el("li", { text: `${p.id} — ${p.title}` }))) : el("p", { class: "muted", text: "No proposed decisions." }),
        (d.issues || []).length ? el("ul", {}, d.issues.map(i => el("li", { class: "wrap", text: i }))) : el("p", { class: "muted", text: "No conflicts in current knowledge." })])),
  ];
}

function quality() {
  const d = state.data, all = d.tasks || [];
  const verified = all.filter(t => (t.checks || []).length);
  const names = [...new Set(verified.flatMap(t => t.checks.map(c => c.name)))];
  const counts = {};
  for (const t of verified) for (const c of t.checks) counts[c.status] = (counts[c.status] || 0) + 1;
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  const completed = all.filter(t => t.status === "completed");
  const distribution = el("div", { class: "bars" }, ["PASSED", "ACCEPTED", "REVIEWED", "FAILED", "BLOCKED", "SKIPPED", "UNKNOWN"].map(s => el("div", { class: "bar-row" },
    badge(s), meter(counts[s] || 0, total || 1, TONE[s] === "ok" ? "ok" : TONE[s] === "bad" ? "bad" : "warn"), el("span", { class: "muted", text: `${counts[s] || 0} checks` }))));
  const matrix = table(["Task", "Status", ...names], verified.slice(0, 40).map(t => ({ key: t.id, cells: [short(t.id), badge(statusOf(t)),
    ...names.map(n => { const c = t.checks.find(x => x.name === n); return c ? el("span", { title: c.detail }, badge(c.status)) : el("span", { class: "faint", text: "·" }); })] })),
    { onSelect: openTask, emptyText: "No verification has run yet. Use atipspec finish with real test reports." });
  return [
    el("div", { class: "grid cols-3" },
      panel("Check results", total ? distribution : empty("No checks yet", ""), { hint: "ACCEPTED (by a person), SKIPPED and UNKNOWN never count as passed" }),
      panel("Assurance of completed work", facts([["Completed", fmt(completed.length)], ["With passing test reports", fmt(completed.filter(t => ["reported", "tested"].includes(t.assurance)).length)],
        ["Structural checks only", fmt(completed.filter(t => !["reported", "tested"].includes(t.assurance)).length)]]),
        { hint: "Reports are supplied to finish; AtipSpec does not observe the test run" }),
      panel("Evidence records", table(["When", "Result", "Record"], (d.records || []).map(r => ({ key: r.id, cells: [clock(r.at), badge(r.result), el("button", { class: "link", type: "button", text: short(r.id, 12), on: { click: () => showEvidence(r.id) } })] })),
        { emptyText: "No evidence recorded" }), { flush: true })),
    panel("Checks by task", matrix, { flush: true, hint: "Select a task to see its path; hover a result for its detail." }),
  ];
}
async function showEvidence(id) {
  const body = $("#drawer-body");
  $("#drawer-title").textContent = "Evidence " + short(id, 16);
  body.replaceChildren(empty("Loading the record…", ""));
  $("#drawer").showModal();
  try {
    const r = await get("/evidence", { id });
    append(body, [body.replaceChildren(),
      r.current ? null : el("p", { class: "warning", text: "The workspace changed after this record: it says what was checked then, not what there is now." }),
      facts([["Result", badge(r.result)], ["Recorded", r.at], ["Assurance", r.assurance], ["Task", short(r.execution?.task_id)], ["Risk", r.execution?.risk || "—"],
        ["Changed", (r.execution?.changed || []).join(", ") || "—"], ["Outside scope", (r.execution?.scope_violations || []).join(", ") || "none"]]),
      table(["Check", "Result", "Basis", "Detail"], (r.quality || []).map(c => ({ key: c.name, cells: [c.name, badge(c.status), c.basis || "—", el("span", { class: "wrap", text: c.detail })] }))),
      (r.failures || []).length ? panel("Failures", el("ul", {}, r.failures.map(f => el("li", { class: "wrap", text: f })))) : null,
      (r.imported_junit || []).map(j => panel(`JUnit ${j.path}`, table(["Case", "Status"], j.cases.map(c => ({ key: c.id, cells: [c.id, badge(c.status)] }))), { flush: true, hint: `${j.count} cases` }))]);
  } catch (error) { body.replaceChildren(empty("This record is missing or damaged", String(error.message || error))); }
}

function usage() {
  const d = state.data, u = d.usage || {}, c = u.context || {}, limits = u.limits || {};
  const max = Math.max(1, c.retrieved?.estimated_tokens || 0, c.delivered?.estimated_tokens || 0, c.mcp?.estimated_tokens || 0, c.permanent?.total_tokens || 0);
  const row = (label, value, note) => el("div", { class: "bar-row" }, el("span", { text: label }), meter(value || 0, max, "ok"), el("span", { class: "muted", text: note || `~${fmt(value)} tokens` }));
  const budgets = Object.entries(limits);
  return [
    el("div", { class: "grid cols-2" },
      panel("Context", el("div", { class: "bars" },
        row("Retrieved by the engine", c.retrieved?.estimated_tokens), row("Delivered through hooks", c.delivered?.estimated_tokens),
        row("Returned by MCP tools", c.mcp?.estimated_tokens), row("Permanent instructions + tools", c.permanent?.total_tokens, `~${fmt(c.permanent?.total_tokens)} per session`),
        facts([["Retrievals", `${fmt(c.retrieved?.count)} (${fmt(c.retrieved?.cache_hits)} from cache)`], ["MCP calls", fmt(c.mcp?.calls)],
          ["Delivery ratio", c.delivery_ratio === null || c.delivery_ratio === undefined ? "—" : `${Math.round(c.delivery_ratio * 100)}% of retrieved reached the client`],
          ["Repeated requests", fmt(c.redundant?.repeated_requests)], ["Suspected loops", fmt(c.redundant?.loops)],
        ["Redundant queries", fmt(c.redundant?.redundant_queries)], ["Unnecessary retrievals", fmt(c.redundant?.unnecessary_retrievals)],
        ["Files re-read unchanged", fmt(c.redundant?.repeated_indexing)], ["Budget stops", fmt(c.budget_exceeded)]])),
        { hint: "Estimates from byte counts; window: retained events" }),
      panel("Model usage", facts([
        ["Measured tokens", c.measured?.reports ? [fmt(c.measured.tokens), " ", conf("CONFIRMED")] : [el("span", { text: "Not reported by connected clients " }), conf("UNKNOWN")]],
        ["Reports", fmt(c.measured?.reports)], ["Cost", ["Unknown ", conf("UNKNOWN")]],
        ["Tools", fmt(u.tools)], ["Retries", fmt(u.retries)], ["Delegations", fmt(u.delegations)], ["Seconds on tasks", fmt(Math.round(u.seconds || 0))],
      ]), { hint: "Only providers that report usage are measured; nothing is invented" })),
    el("div", { class: "grid cols-2" },
      panel("Budgets", budgets.length ? el("div", { class: "bars" }, budgets.map(([k, limit]) => u[k] == null
          // Not reported by any client: unknown, never zero.
          ? el("div", { class: "bar-row" }, el("span", { text: k }), el("span", { class: "muted", text: `unknown / ${fmt(limit)}` }), conf("UNKNOWN"))
          : el("div", { class: "bar-row" }, el("span", { text: k }), meter(u[k], limit), el("span", { class: "muted", text: `${fmt(u[k])} / ${fmt(limit)}` }))))
        : empty("No budgets configured", "Set budgets in .atipspec/workspace.json to stop runaway work."), { hint: "Totals across visible tasks" }),
      panel("Local resources", facts([["Index database", bytes(d.database_bytes)], ["State database", bytes(d.state_bytes)], ["Events retained", `${fmt(state.history.length)} (sequence ${fmt(d.sequence)})`],
        ["Files indexed", fmt(d.files)], ["Relations", fmt(d.relations)]]))),
    panel("Per task", table(["Task", "Client", "Phase", "Last signal", "Status", "Tools", "Retries", "Delegations", "Context (est.)", "Tokens (measured)", "Duration"],
      (d.tasks || []).slice(0, 60).map(t => ({ key: t.id, cells: [short(t.id), t.provider, t.phase, ago(t.updated), badge(statusOf(t)), { num: true, node: fmt(t.usage?.tools) }, { num: true, node: fmt(t.usage?.retries) }, { num: true, node: fmt(t.usage?.delegations) },
        { num: true, node: fmt(t.usage?.estimated_tokens) }, { num: true, node: t.usage?.tokens === null || t.usage?.tokens === undefined ? "—" : fmt(t.usage.tokens) }, duration(t.created, WORKING.includes(t.status) ? null : t.updated)] })),
      { onSelect: openTask, emptyText: "No tasks" }), { flush: true }),
  ];
}

function settings() {
  const host = el("div", { class: "content" }, empty("Running local diagnostics…", "No network access and no configuration changes."));
  const load = () => get("/diagnostics").then(data => { state.diagnostics = data; if (state.view === "settings") host.replaceChildren(...settingsBody(data)); })
    .catch(error => host.replaceChildren(empty("Diagnostics failed", String(error.message || error))));
  if (state.diagnostics) host.replaceChildren(...settingsBody(state.diagnostics)); else load();
  return [el("div", { class: "toolbar" }, el("button", { type: "button", text: "Run diagnostics again", on: { click: () => { state.diagnostics = null; render(); } } })), host];
}
function settingsBody(g) {
  const providers = Object.keys(g.providers || {});
  const caps = [...new Set(providers.flatMap(p => Object.keys(g.providers[p].states || {})))];
  const effects = g.effects || {};
  const byEffect = {};
  for (const [name, info] of Object.entries(effects.native || {})) (byEffect[info.effect] ||= []).push(name);
  return [
    panel("Checks", table(["Area", "State", "Detail"], (g.checks || []).map(c => ({ key: c.name, cells: [c.name, badge(c.state), el("span", { class: "wrap", text: c.detail })] }))), { flush: true, hint: g.ok ? "Mandatory checks pass" : "Some mandatory checks fail" }),
    el("div", { class: "grid cols-2" },
      panel("Provider capabilities", table(["Capability", ...providers], caps.map(cap => ({ key: cap, cells: [cap, ...providers.map(p => badge(g.providers[p].states[cap]))] }))), { flush: true, hint: "Declared per adapter from documented events; SUPPORTED needs a verified client version" }),
      panel("Configuration", facts([["Knowledge repository", g.configuration?.knowledge], ["Context budget", `${fmt(g.configuration?.tokens)} tokens`], ["Event retention", fmt(g.configuration?.retention)],
        ["Idle after", `${fmt(g.configuration?.idle_seconds)} s without a signal`], ["Budgets", JSON.stringify(g.configuration?.budgets || {})],
        ["Workspace rules", (g.configuration?.rules || []).length ? el("ul", {}, g.configuration.rules.map(r => el("li", { text: JSON.stringify(r) }))) : "None"],
        ["Versions", `AtipSpec ${g.version} · Python ${g.python} · SQLite ${g.sqlite}`]]))),
    el("div", { class: "grid cols-2" },
      panel("Declared tool effects", facts([["AtipSpec MCP", Object.entries(effects.mcp || {}).map(([k, v]) => `${k}: ${v}`).join(" · ")],
        ...Object.entries(byEffect).map(([effect, names]) => [`Native ${effect}`, names.join(", ")]),
        ["Shell", "Tokenized per segment; the most severe segment decides"], ["Anything else", "Treated as an edit with uncertain effects"]])),
      panel("Limitations", el("ul", {}, (g.limitations || []).map(l => el("li", { class: "wrap", text: l }))))),
  ];
}

// ---------------------------------------------------------------- shell
function warn(text) { const box = $("#warning"); box.textContent = text; box.hidden = !text; }
function go(view) { if (location.hash !== "#" + view) location.hash = view; else render(); }
function nav() {
  const d = state.data || {}, all = d.tasks || [];
  const counts = {
    board: d.board && d.board.waiting.length + d.board.notes.length,
    reviews: d.board?.waiting.length,
    quality: all.filter(t => ["implemented", "verification_pending", "failed"].includes(t.status)).length,
    activity: (d.agents || []).filter(a => sessionState(a) === "active").length,
  };
  const [first, ...rest] = Object.entries(VIEWS).map(([key, view]) => el("a", { href: "#" + key, "data-key": "nav-" + key, "aria-current": key === state.view ? "page" : null },
    svg("svg", { viewBox: "0 0 24 24", width: 16, height: 16, "aria-hidden": "true" }, svg("path", { d: view.icon, fill: "none", stroke: "currentColor", "stroke-width": 1.8, "stroke-linejoin": "round", "stroke-linecap": "round" })),
    el("span", { class: "label", text: tr(view.title) }),
    counts[key] ? el("span", { class: "count" + (key === "reviews" || key === "board" ? " alert" : ""), text: counts[key] }) : null));
  $("#nav").replaceChildren(first, el("details", { open: state.advanced || state.view !== "board" },
    el("summary", { text: tr("Advanced"), "data-key": "nav-advanced", on: { click: e => { state.advanced = !e.currentTarget.parentNode.open; } } }), rest));
}
function render() {
  const view = VIEWS[state.view] || VIEWS.board;
  const active = document.activeElement?.dataset?.key;
  document.documentElement.lang = state.data?.language || "en";
  const live = $("#connection"), foot = $(".footnote");
  if (live?.className === "pill live") live.textContent = tr("Live");
  if (foot) foot.hidden = state.view === "board"; // the index and the events are for the technical views
  $("#close").textContent = tr("Close");
  $("#title").textContent = tr(view.title);
  $("#subtitle").textContent = tr(view.subtitle);
  $("#filter").hidden = !view.filter;
  nav();
  if (!state.data) { $("#content").replaceChildren(empty("Waiting for the engine", "The page connects to the local event stream of this workspace.")); return; }
  const caret = active ? document.activeElement.selectionStart : null;
  const scroll = $("main").scrollTop;
  $("#content").replaceChildren(...view.render().flat());
  if (active) { const field = document.querySelector(`[data-key="${active}"]`); if (field) { field.focus(); try { field.setSelectionRange(caret, caret); } catch { /* not a text field */ } } }
  $("main").scrollTop = scroll;
}

function connect() {
  const stream = new EventSource("/events");
  const label = $("#connection");
  stream.onopen = () => { if (label.className === "pill lost") warn(""); label.className = "pill live"; label.textContent = tr("Live"); };
  stream.onerror = () => {
    warn("The local server is not answering: what you see may be out of date. If it was restarted, open the new address it printed.");
    label.className = "pill lost";
    label.textContent = state.data ? `Reconnecting · last event ${ago(state.lastAt)}` : "Engine unavailable";
  };
  stream.onmessage = message => {
    let update;
    try { update = JSON.parse(message.data); } catch { return; }
    if (update.stopped) { state.stopped = true; warn(update.stopped); return; }
    if (update.gap) warn("Some events fell outside the replay window. Totals are current; the timeline starts later.");
    const known = new Set(state.history.map(e => e.seq));
    state.history = (update.gap ? update.history : [...state.history, ...update.history.filter(e => !known.has(e.seq))]).slice(-1000);
    state.lastAt = update.history.length ? update.history[update.history.length - 1].at : state.lastAt;
    const first = !state.data;
    if (!update.snapshot) warn(UNREAD); else if (state.stopped || !first && !state.data.snapshot) warn("");
    state.stopped = false;
    state.data = update;
    $("#workspace").textContent = update.name || "Local workspace";
    $("#snapshot").textContent = update.snapshot || "—";
    $("#sequence").textContent = `Event #${update.sequence}`;
    // Views that fetch their own data keep their state; they refresh on demand.
    if (!first && ["workspace", "settings", "explorer"].includes(state.view)) { nav(); return; }
    render();
  };
}

function theme(next) {
  if (next) localStorage.setItem("atipspec-theme", next);
  const stored = next || localStorage.getItem("atipspec-theme");
  if (stored) document.documentElement.dataset.theme = stored;
  const value = stored || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  $("#theme").replaceChildren(svg("svg", { viewBox: "0 0 24 24", width: 16, height: 16, "aria-hidden": "true" },
    svg("path", { d: value === "dark" ? "M12 3a6 6 0 009 9 9 9 0 11-9-9z" : "M12 7a5 5 0 100 10 5 5 0 000-10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4", fill: "none", stroke: "currentColor", "stroke-width": 1.8 })));
}

window.addEventListener("hashchange", () => { state.view = location.hash.slice(1) in VIEWS ? location.hash.slice(1) : "board"; render(); $("#main").focus({ preventScroll: true }); });
document.addEventListener("keydown", event => {
  if (event.key === "/" && !event.ctrlKey && !event.metaKey && !["INPUT", "SELECT", "TEXTAREA"].includes(event.target.tagName) && !$("#filter").hidden) {
    event.preventDefault(); $("#filter input").focus();
  }
});
document.addEventListener("DOMContentLoaded", () => {
  state.view = location.hash.slice(1) in VIEWS ? location.hash.slice(1) : "board";
  theme();
  $("#theme").addEventListener("click", () => theme((document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark" ? "light" : "dark"));
  $("#filter input").addEventListener("input", e => { state.filter = e.target.value; render(); });
  $("#close").addEventListener("click", () => $("#drawer").close());
  // The board is painted again with each event: give the focus back to the card that opened the detail.
  $("#drawer").addEventListener("close", () => document.querySelector(`[data-key="${state.opened}"]`)?.focus());
  render();
  connect();
  setInterval(() => { if (state.data && ["overview", "activity"].includes(state.view) && !document.activeElement?.dataset?.key) render(); }, 5000);
});
