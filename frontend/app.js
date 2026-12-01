// Views and UI logic. All data is inserted as text (never innerHTML): agent output and
// web content are untrusted.

import { api, auth } from "./api.js";

const app = document.getElementById("app");
const nav = document.getElementById("nav");

// ---------- tiny DOM helper ----------

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "class") el.className = v;
    else if (k === "value") el.value = v;
    else if (k === "checked") el.checked = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : String(c));
  }
  return el;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Replace an element's children. Unlike replaceChildren, accepts nested arrays and skips null/false.
function set(el, ...children) {
  el.replaceChildren(...children.flat(Infinity).filter((c) => c != null && c !== false)
    .map((c) => (c instanceof Node ? c : String(c))));
}

// ---------- formatting ----------

function fmtTime(iso) {
  return iso ? new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";
}
function fmtClock(iso) {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
function ago(iso) {
  const s = (Date.now() - new Date(iso)) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 7200) return "1 hour ago";
  if (s < 86400) return `${Math.floor(s / 3600)} hours ago`;
  return fmtTime(iso);
}
function snippet(text, n = 90) {
  const t = (text || "").replace(/\s+/g, " ").trim();
  return t.length > n ? t.slice(0, n - 1) + "…" : t;
}
function firstSentence(text) {
  const t = (text || "").split("\n")[0];
  const i = t.indexOf(". ");
  return i === -1 ? t : t.slice(0, i + 1);
}
function namer(agents) {
  const names = Object.fromEntries(agents.map((a) => [a.id, a.name]));
  return (id) => names[id] || id;
}

// ---------- small building blocks ----------

const empty = (text) => h("p", { class: "muted empty" }, text);
const section = (title, ...content) => h("section", { class: "section" }, h("h3", {}, title), ...content);
const field = (label, input, hint) => h("label", { class: "field" }, h("span", { class: "label" }, label), input, hint ? h("span", { class: "muted small" }, hint) : null);
const errorBox = (e) => h("p", { class: "error" }, e?.message || String(e));
const statusPill = (status) => h("span", { class: `pill ${status}` }, status);

function eventLabel(e, nameOf) {
  if (e.kind === "agent") return { run_started: "run started", run_done: "run finished", run_failed: "run failed" }[e.action] || e.action;
  if (e.target?.startsWith("a2a:")) return `${e.action} → ${nameOf(e.target.slice(4))}`;
  if (e.target?.startsWith("note:")) return `${e.action} · ${e.target.split(":")[1]}`;
  return e.action;
}

function eventBadge(e) {
  if (e.decision === "denied") return h("span", { class: "badge denied" }, "Denied");
  if (e.kind === "agent" && e.action === "run_failed") return h("span", { class: "badge failed" }, "failed");
  if (e.decision === "allowed" && e.reason?.startsWith("tool failed")) return h("span", { class: "badge failed" }, "error");
  if (e.decision === "allowed") return h("span", { class: "badge ok" }, "allowed");
  return null;
}

function eventRow(e, nameOf) {
  const rows = [
    ["Agent", `${nameOf(e.agent_id)} (${e.agent_id})`],
    ["Kind", e.kind],
    ["Action", e.action],
    ["Permission key", e.target],
    ["Decision", e.decision],
    ["Reason", e.reason],
    ["Latency", e.latency_ms != null ? `${e.latency_ms} ms` : null],
    ["Run", e.run_id],
    ["Workflow", e.root_run_id],
    ["Time", fmtTime(e.ts)],
  ].filter(([, v]) => v != null && v !== "");
  return h("details", { class: `item ${e.decision === "denied" ? "is-denied" : ""}` },
    h("summary", {},
      h("span", { class: "muted mono small" }, fmtTime(e.ts)),
      h("span", { class: "strong" }, nameOf(e.agent_id)),
      h("span", {}, eventLabel(e, nameOf)),
      eventBadge(e)),
    h("dl", { class: "kv" }, rows.map(([k, v]) => [h("dt", {}, k), h("dd", { class: k === "Reason" && e.decision === "denied" ? "denied-text" : "" }, v)])));
}

function feedLine(e, nameOf) {
  return h("li", { class: e.decision === "denied" ? "is-denied" : "" },
    h("span", { class: "muted mono small" }, fmtClock(e.ts)),
    h("span", { class: "strong" }, nameOf(e.agent_id)),
    h("span", {}, eventLabel(e, nameOf)),
    eventBadge(e),
    e.decision === "denied" ? h("span", { class: "denied-text small" }, e.reason) : null);
}

function runRow(r, nameOf) {
  const body = [
    h("div", { class: "label" }, "Task"), h("pre", { class: "prose" }, r.input),
    r.status === "done" ? [h("div", { class: "label" }, "Output"), h("pre", { class: "prose output" }, r.output)] : null,
    r.status === "failed" ? h("p", { class: "error" }, r.error) : null,
    h("p", { class: "muted small" },
      `${r.trigger === "a2a" ? "called by another agent" : r.trigger} · ${r.step_count} steps · run ${r.id}`),
  ];
  return h("details", { class: "item" },
    h("summary", {},
      h("span", { class: "strong" }, nameOf(r.agent_id)),
      statusPill(r.status),
      h("span", { class: "muted grow" }, snippet(r.input)),
      h("span", { class: "muted small" }, ago(r.started_at))),
    h("div", { class: "item-body" }, body));
}

// ---------- routing ----------

const routes = { login: viewLogin, register: viewRegister, dashboard: viewDashboard, agents: viewAgents, run: viewRun, logs: viewLogs, notes: viewNotes };
const WIDE = new Set(["notes"]); // routes that use the full window width
const PUBLIC = new Set(["login", "register"]);
let viewSeq = 0; // bumped on every navigation, so work for an old view (e.g. polling) stops
let me = null;
const alive = (seq) => seq === viewSeq;

async function render() {
  const seq = ++viewSeq;
  let route = location.hash.replace(/^#\/?/, "").split("?")[0] || "dashboard";
  if (!routes[route]) route = "dashboard";
  if (!auth.token && !PUBLIC.has(route)) { location.hash = "#/login"; return; }
  if (auth.token && PUBLIC.has(route)) { location.hash = "#/dashboard"; return; }
  renderNav(route);
  app.className = WIDE.has(route) ? "wide" : "";
  set(app, h("p", { class: "muted" }, "Loading…"));
  try {
    await routes[route](seq);
  } catch (e) {
    if (alive(seq)) set(app, errorBox(e));
  }
}

async function loadMe() {
  if (!me) me = await api.me();
  return me;
}

function renderNav(route) {
  if (!auth.token) { nav.hidden = true; return; }
  nav.hidden = false;
  const link = (name, label) => h("a", { href: `#/${name}`, class: route === name ? "active" : "" }, label);
  const user = h("span", { class: "muted small" });
  loadMe().then((u) => { user.textContent = u.username; }).catch(() => {});
  set(nav, 
    link("dashboard", "Dashboard"), link("agents", "Agents"), link("run", "Run"), link("logs", "Logs"), link("notes", "Notes"),
    h("span", { class: "spacer" }), user,
    h("button", { class: "ghost small", onclick: () => { auth.clear(); me = null; location.hash = "#/login"; } }, "Log out"));
}

window.addEventListener("hashchange", render);
render();

// ---------- login and register ----------

function authForm(title, fields, submitFn, footer) {
  const inputs = Object.fromEntries(fields.map(([, name, type, autocomplete]) =>
    [name, h("input", { name, type, autocomplete, required: true })]));
  const error = h("p", { class: "error", hidden: true });
  const button = h("button", { class: "primary", type: "submit" }, title);
  const form = h("form", {
    class: "card auth", onsubmit: async (ev) => {
      ev.preventDefault();
      button.disabled = true;
      error.hidden = true;
      try {
        const values = Object.fromEntries(Object.entries(inputs).map(([k, el]) => [k, el.value]));
        const res = await submitFn(values);
        auth.set(res.token);
        me = res.user;
        location.hash = "#/dashboard";
      } catch (e) {
        error.textContent = e.message;
        error.hidden = false;
        button.disabled = false;
      }
    },
  }, h("h1", {}, title), fields.map(([label, name]) => field(label, inputs[name])), error, button, footer);
  set(app, form);
  inputs[fields[0][1]].focus();
}

function viewLogin() {
  authForm("Log in",
    [["Username", "username", "text", "username"], ["Password", "password", "password", "current-password"]],
    (v) => api.login(v.username, v.password),
    h("p", { class: "muted small" }, "No account? ", h("a", { href: "#/register" }, "Register")));
}

function viewRegister() {
  authForm("Register",
    [["Username", "username", "text", "username"], ["Password", "password", "password", "new-password"],
     ["Registration key", "key", "password", "off"]],
    (v) => api.register(v.username, v.password, v.key),
    h("p", { class: "muted small" }, "Ask the project owner for the registration key. Have an account? ",
      h("a", { href: "#/login" }, "Log in")));
}

// ---------- dashboard ----------

async function viewDashboard(seq) {
  const [user, agents, runs, events, notes] = await Promise.all([
    loadMe(), api.listAgents(), api.recentRuns({ limit: 50 }), api.recentEvents({ limit: 200 }), api.listNotes()]);
  if (!alive(seq)) return;
  const nameOf = namer(agents);
  const dayAgo = Date.now() - 86_400_000;
  const runs24 = runs.filter((r) => new Date(r.started_at) > dayAgo).length;
  const denied = events.filter((e) => e.decision === "denied");
  const denied24 = denied.filter((e) => new Date(e.ts) > dayAgo).length;
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const more = (href, label) => h("p", { class: "more" }, h("a", { href }, label));

  set(app,
    h("h1", {}, `Hi, ${user.username}`),
    h("p", { class: "muted" }, `Member since ${new Date(user.created_at).toLocaleDateString()}`),

    section("Recent runs",
      h("p", { class: "muted small" }, `${plural(runs24, "run")} in the last 24 hours`),
      runs.length ? h("div", { class: "list" }, runs.slice(0, 6).map((r) => runRow(r, nameOf)))
        : empty("No runs yet."),
      more("#/run", "All runs →")),

    section("Recent denials",
      h("p", { class: "muted small" }, `${plural(denied24, "denied call")} in the last 24 hours`),
      denied.length ? h("div", { class: "list" }, denied.slice(0, 5).map((e) => eventRow(e, nameOf)))
        : empty("Nothing has been denied recently."),
      more("#/logs", "All logs →")),

    section("Recently updated notes",
      notes.length ? h("div", { class: "list" }, notes.slice(0, 5).map((n) => h("a", { class: "item note-row", href: `#/notes?n=${encodeURIComponent(n.name)}` },
        h("code", { class: "strong" }, n.name),
        h("span", { class: "muted small" }, `${ago(n.updated_at)} by ${n.updated_by === "user" ? "you" : nameOf(n.updated_by.replace(/^agent:/, ""))}`))))
        : empty("No notes yet."),
      more("#/notes", "All notes →")));
}

// ---------- runs ----------

async function viewRun(seq) {
  const PAGE = 20;
  const [agents, first] = await Promise.all([api.listAgents(), api.recentRuns({ limit: PAGE })]);
  if (!alive(seq)) return;
  const nameOf = namer(agents);
  let runs = first;
  let hasMore = first.length === PAGE;
  const list = h("div", { class: "list" });
  const loadMore = h("button", {
    onclick: async () => {
      loadMore.disabled = true;
      try {
        const page = await api.recentRuns({ limit: PAGE, before: runs.at(-1).started_at });
        runs = runs.concat(page);
        hasMore = page.length === PAGE;
        draw();
      } catch (e) { alert(e.message); } finally { loadMore.disabled = false; }
    },
  }, "Load more");

  function draw() {
    set(list, runs.length ? runs.map((r) => runRow(r, nameOf)) : empty("No runs yet."));
    loadMore.hidden = !hasMore;
  }

  draw();
  set(app,
    h("h1", {}, "Run Agent"),
    runBox(agents, nameOf, new URLSearchParams(location.hash.split("?")[1] || "").get("agent")),
    h("h1", { class: "section-gap" }, "History"),
    h("p", { class: "muted small" }, "Every run, newest first, including runs started by other agents. Click one for its task and output."),
    list, h("div", { class: "center" }, loadMore));
}

// ---------- agents ----------

// Tools that are switched on and off by a feature section, not individually.
const NOTE_TOOLS = ["notes_list", "notes_read", "notes_write", "notes_append"];
const AGENT_TOOLS = ["list_agents", "call_agent"];
const FEATURE_OF = Object.fromEntries([
  ...NOTE_TOOLS.map((t) => [t, "Use notes"]),
  ...AGENT_TOOLS.map((t) => [t, "Connect to other agents"]),
]);

async function viewAgents(seq) {
  const [agents, tools, notes] = await Promise.all([
    api.listAgents(), api.listTools().catch((e) => ({ error: e })), api.listNotes()]);
  if (!alive(seq)) return;
  const ctx = {
    agents,
    notes,
    tools: Array.isArray(tools) ? tools : [],
    toolsError: Array.isArray(tools) ? null : tools.error,
    nameOf: namer(agents),
  };
  const createSlot = h("div");
  const newButton = h("button", {
    class: "primary", onclick: () => {
      newButton.hidden = true;
      set(createSlot, agentForm(ctx, null, {}, {
        onDone: render,
        onCancel: () => { set(createSlot); newButton.hidden = false; },
      }));
    },
  }, "New agent");

  set(app, 
    h("div", { class: "page-head" }, h("h1", {}, "Edit Agents"), newButton),
    createSlot,
    agents.length ? h("div", { class: "cards" }, agents.map((a) => agentCard(a, ctx)))
      : empty("No agents yet. Create one to get started."));
}

// Turn a grants map into what the form shows, and back.
function grantsToState(grants) {
  const on = (k) => grants[k] === true;
  const noteAccess = {};
  for (const k of Object.keys(grants)) {
    const m = k.match(/^note:([a-z0-9-]+):(read|write)$/);
    if (m && on(k)) noteAccess[m[1]] = noteAccess[m[1]] === "write" || m[2] === "write" ? "write" : "read";
  }
  const connected = Object.keys(grants).filter((k) => k.startsWith("a2a:") && on(k)).map((k) => k.slice(4));
  const tools = new Set(Object.keys(grants).filter((k) => k.startsWith("mcp:") && on(k)).map((k) => k.slice(4)));
  return {
    tools,
    notesOn: NOTE_TOOLS.some((t) => tools.has(t)) || Object.keys(noteAccess).length > 0,
    noteAccess,
    agentsOn: AGENT_TOOLS.some((t) => tools.has(t)) || connected.length > 0,
    connected,
  };
}

function stateToGrants(state) {
  const grants = {};
  for (const t of state.tools) if (!FEATURE_OF[t]) grants[`mcp:${t}`] = true;
  if (state.notesOn) {
    for (const t of NOTE_TOOLS) grants[`mcp:${t}`] = true;
    for (const [name, access] of Object.entries(state.noteAccess)) grants[`note:${name}:${access}`] = true;
  }
  if (state.agentsOn) {
    for (const t of AGENT_TOOLS) grants[`mcp:${t}`] = true;
    for (const id of state.connected) grants[`a2a:${id}`] = true;
  }
  return grants;
}

// The permissions part of the create and edit form.
function permissionsEditor(ctx, selfId, grants) {
  const state = grantsToState(grants);
  const el = h("div", { class: "perms" });
  const noteNames = new Set(ctx.notes.map((n) => n.name));

  function draw() {
    // --- Notes ---
    const addableNotes = ctx.notes.filter((n) => !(n.name in state.noteAccess));
    const noteSelect = h("select", {}, h("option", { value: "" }, "Choose a note…"),
      addableNotes.map((n) => h("option", { value: n.name }, n.name)));
    const notesBox = h("fieldset", {},
      h("legend", {}, h("label", { class: "toggle inline" },
        h("input", { type: "checkbox", checked: state.notesOn, onchange: (e) => { state.notesOn = e.target.checked; draw(); } }),
        "Use notes")),
      state.notesOn ? [
        h("p", { class: "muted small" }, "Pick the notes this agent can use. Mention in the instructions how it should use each one, for example \"append a line to research-log after every task\"."),
        Object.keys(state.noteAccess).length
          ? h("ul", { class: "plain" }, Object.entries(state.noteAccess).map(([name, access]) => h("li", { class: "row" },
            h("code", { class: "grow" }, name, noteNames.has(name) ? "" : " (deleted)"),
            h("label", { class: "toggle inline" }, h("input", { type: "radio", name: `note-${name}`, checked: access === "read",
              onchange: () => { state.noteAccess[name] = "read"; } }), "Read"),
            h("label", { class: "toggle inline" }, h("input", { type: "radio", name: `note-${name}`, checked: access === "write",
              onchange: () => { state.noteAccess[name] = "write"; } }), "Read & write"),
            h("button", { type: "button", class: "ghost small", onclick: () => { delete state.noteAccess[name]; draw(); } }, "Remove"))))
          : h("p", { class: "muted small" }, "No notes added yet."),
        addableNotes.length
          ? h("div", { class: "row" }, noteSelect, h("button", { type: "button", onclick: () => {
            if (noteSelect.value) { state.noteAccess[noteSelect.value] = "read"; draw(); }
          } }, "Add"))
          : h("p", { class: "muted small" }, ctx.notes.length ? "All your notes are added." : "",
            h("a", { href: "#/notes" }, "Create a note"), " first, then add it here."),
      ] : null);

    // --- Connected agents ---
    const others = ctx.agents.filter((a) => a.id !== selfId);
    const addableAgents = others.filter((a) => !state.connected.includes(a.id));
    const agentSelect = h("select", {}, h("option", { value: "" }, "Choose an agent…"),
      addableAgents.map((a) => h("option", { value: a.id }, a.name)));
    const agentsBox = h("fieldset", {},
      h("legend", {}, h("label", { class: "toggle inline" },
        h("input", { type: "checkbox", checked: state.agentsOn, onchange: (e) => { state.agentsOn = e.target.checked; draw(); } }),
        "Connect to other agents")),
      state.agentsOn ? [
        h("p", { class: "muted small" }, "Agents this one may give tasks to. It reads their descriptions to decide whom to call."),
        state.connected.length
          ? h("ul", { class: "plain" }, state.connected.map((id) => {
            const agent = others.find((a) => a.id === id);
            return h("li", { class: "row" },
              h("span", { class: "grow" }, h("strong", {}, agent ? agent.name : `${id} (deleted)`),
                agent ? h("span", { class: "muted small" }, " · ", snippet(agent.description, 70)) : null),
              h("button", { type: "button", class: "ghost small", onclick: () => {
                state.connected = state.connected.filter((x) => x !== id); draw();
              } }, "Remove"));
          }))
          : h("p", { class: "muted small" }, "No connected agents yet."),
        addableAgents.length
          ? h("div", { class: "row" }, agentSelect, h("button", { type: "button", onclick: () => {
            if (agentSelect.value) { state.connected.push(agentSelect.value); draw(); }
          } }, "Add"))
          : h("p", { class: "muted small" }, others.length ? "All your other agents are connected." : "Create another agent first."),
      ] : null);

    // --- All tools ---
    const featureOn = { "Use notes": state.notesOn, "Connect to other agents": state.agentsOn };
    const toolsBox = h("fieldset", {},
      h("legend", {}, "Tools"),
      h("p", { class: "muted small" }, "Everything this agent is allowed to call. Greyed tools are set by the sections above."),
      ctx.toolsError ? h("p", { class: "error" }, `Couldn't load the tool list: ${ctx.toolsError.message}`) : null,
      ctx.tools.map((t) => {
        const feature = FEATURE_OF[t.name];
        return h("label", { class: `toggle ${feature ? "locked" : ""}` },
          h("input", {
            type: "checkbox", disabled: !!feature,
            checked: feature ? featureOn[feature] : state.tools.has(t.name),
            onchange: (e) => { if (e.target.checked) state.tools.add(t.name); else state.tools.delete(t.name); },
          }),
          h("span", {}, h("code", {}, t.name), " ",
            h("span", { class: "muted small" }, feature ? `set by "${feature}"` : firstSentence(t.description))));
      }));

    set(el, notesBox, agentsBox, toolsBox);
  }

  draw();
  return { el, value: () => stateToGrants(state) };
}

// Read-only summary for the card.
function permissionsSummary(ctx, grants) {
  const s = grantsToState(grants);
  const plain = [...s.tools].filter((t) => !FEATURE_OF[t]);
  const line = (label, content) => h("div", { class: "summary-line" }, h("span", { class: "muted" }, label), content);
  return h("div", { class: "summary" },
    line("Tools", plain.length ? plain.map((t) => h("code", { class: "chip" }, t)) : h("span", { class: "muted" }, "none")),
    line("Notes", s.notesOn && Object.keys(s.noteAccess).length
      ? Object.entries(s.noteAccess).map(([n, a]) => h("span", { class: "chip" }, `${n} · ${a === "write" ? "read & write" : "read"}`))
      : h("span", { class: "muted" }, "none")),
    line("Connected agents", s.agentsOn && s.connected.length
      ? s.connected.map((id) => h("span", { class: "chip" }, ctx.nameOf(id)))
      : h("span", { class: "muted" }, "none")));
}

function agentCard(agent, ctx) {
  const body = h("div", { class: "card-body" });
  let loaded = false;
  let openInEdit = false;
  // Buttons inside <summary> would also toggle the card, so they stop that and act themselves.
  const headButton = (label, cls, action) => h("button", {
    class: cls, onclick: (ev) => { ev.preventDefault(); ev.stopPropagation(); action(); },
  }, label);
  const card = h("details", {
    class: "card agent", ontoggle: () => {
      if (card.open && !loaded) { loaded = true; openInEdit ? startEdit() : showDetails(); }
    },
  },
    h("summary", {},
      h("div", { class: "agent-head grow" }, h("strong", { class: "agent-name" }, agent.name), h("span", { class: "muted" }, agent.description)),
      h("div", { class: "row head-actions" },
        headButton("Run", "primary small", () => { location.hash = `#/run?agent=${encodeURIComponent(agent.id)}`; }),
        headButton("Edit", "small", () => {
          if (card.open && loaded) { startEdit(); return; }
          openInEdit = true;
          card.open = true; // fires toggle, which loads straight into the edit form
        }))),
    body);

  async function startEdit() {
    set(body, h("p", { class: "muted" }, "Loading…"));
    try { edit((await api.getPermissions(agent.id)).grants); } catch (e) { set(body, errorBox(e)); }
  }

  async function showDetails() {
    set(body, h("p", { class: "muted" }, "Loading…"));
    try {
      const [perm, runs] = await Promise.all([api.getPermissions(agent.id), api.recentRuns({ limit: 5, agentId: agent.id })]);
      const runsBox = h("div");
      const drawRuns = (list) => set(runsBox, list.length
        ? h("div", { class: "list" }, list.map((r) => runRow(r, ctx.nameOf))) : empty("No runs yet."));
      drawRuns(runs);

      set(body, 
        section("Permissions", permissionsSummary(ctx, perm.grants)),
        section("Instructions", h("pre", { class: "prose" }, agent.instructions)),
        section("Recent runs", runsBox),
        h("div", { class: "row actions" },
          h("button", { onclick: () => edit(perm.grants) }, "Edit"),
          h("button", { class: "danger", onclick: remove }, "Delete")));
    } catch (e) {
      set(body, errorBox(e));
    }
  }

  function edit(grants) {
    set(body, agentForm(ctx, agent, grants, { onDone: render, onCancel: showDetails }));
  }

  async function remove() {
    if (!confirm(`Delete ${agent.name}? Its past runs and logs are kept.`)) return;
    try { await api.deleteAgent(agent.id); render(); } catch (e) { alert(e.message); }
  }

  return card;
}

// Run any agent: pick it, give it a task, watch live activity, see the output.
function runBox(agents, nameOf, preselect = null) {
  if (!agents.length) return empty("Create an agent first, then run it here.");
  const select = h("select", {}, agents.map((a) => h("option", { value: a.id }, a.name)));
  if (preselect && agents.some((a) => a.id === preselect)) select.value = preselect;
  const input = h("textarea", { rows: 3, maxlength: 20000, placeholder: "What should the agent do?" });
  const button = h("button", { class: "primary" }, "Run");
  const out = h("div", { class: "run-out" });

  button.addEventListener("click", async () => {
    const task = input.value.trim();
    if (!task) { input.focus(); return; }
    button.disabled = true;
    select.disabled = true;
    const status = h("p", { class: "muted" }, "Starting…");
    const feed = h("ol", { class: "feed" });
    const result = h("div");
    set(out, status, feed, result);
    const seq = viewSeq;
    try {
      const { root_run_id } = await api.startRun(select.value, task);
      status.textContent = `Running ${nameOf(select.value)}… (live activity below)`;
      let after = null;
      let state = "running";
      while (state === "running" && alive(seq)) {
        await sleep(1000);
        const res = await api.workflowEvents(root_run_id, after);
        for (const e of res.events) { feed.append(feedLine(e, nameOf)); after = e.ts; }
        state = res.root_status;
      }
      if (!alive(seq)) return;
      const run = await api.getRun(root_run_id);
      set(status, statusPill(run.status), ` ${nameOf(run.agent_id)} · ${run.step_count} steps`);
      set(result, run.status === "done"
        ? [h("div", { class: "label" }, "Output"), h("pre", { class: "prose output" }, run.output)]
        : h("p", { class: "error" }, run.error));
    } catch (e) {
      set(status, errorBox(e));
    } finally {
      button.disabled = false;
      select.disabled = false;
    }
  });

  return h("div", { class: "card run-box" },
    field("Agent", select),
    field("Task", input),
    h("div", { class: "row" }, button),
    out);
}

// Create (agent = null) or edit an agent, including its permissions. Saved together on submit.
function agentForm(ctx, agent, grants, { onDone, onCancel }) {
  const isNew = !agent;
  const name = h("input", { value: agent?.name || "", required: true, maxlength: 100 });
  const description = h("input", { value: agent?.description || "", required: true, maxlength: 1000 });
  const instructions = h("textarea", { rows: 8, required: true, maxlength: 20000 });
  instructions.value = agent?.instructions || "";
  const perms = permissionsEditor(ctx, agent?.id, grants);
  const error = h("p", { class: "error", hidden: true });
  const submit = h("button", { class: "primary", type: "submit" }, isNew ? "Create agent" : "Save");

  return h("form", {
    class: "card form", onsubmit: async (ev) => {
      ev.preventDefault();
      submit.disabled = true;
      error.hidden = true;
      const body = { name: name.value.trim(), description: description.value.trim(), instructions: instructions.value };
      try {
        const id = isNew ? (await api.createAgent(body)).id : (await api.updateAgent(agent.id, body)).id;
        await api.replacePermissions(id, perms.value());
        onDone();
      } catch (e) {
        error.textContent = e.message;
        error.hidden = false;
        submit.disabled = false;
      }
    },
  },
    h("h2", {}, isNew ? "New agent" : `Edit ${agent.name}`),
    field("Name", name),
    field("Description", description, "What this agent does. Other agents read this to decide whether to call it."),
    field("Instructions", instructions, "The system prompt. Everything the agent does comes from this."),
    h("h3", {}, "Permissions"),
    h("p", { class: "muted small" }, "The agent can only use what you allow here. Changes apply from its next tool call."),
    perms.el,
    error,
    h("div", { class: "row" }, submit, h("button", { type: "button", onclick: onCancel }, "Cancel")));
}

// ---------- logs ----------

async function viewLogs(seq) {
  const PAGE = 50;
  const [agents, first] = await Promise.all([api.listAgents(), api.recentEvents({ limit: PAGE })]);
  if (!alive(seq)) return;
  const nameOf = namer(agents);
  let events = first;
  let hasMore = first.length === PAGE;
  let deniedOnly = false;
  const list = h("div", { class: "list" });

  const more = h("button", {
    onclick: async () => {
      more.disabled = true;
      try {
        const page = await api.recentEvents({ limit: PAGE, before: events.at(-1).ts });
        events = events.concat(page);
        hasMore = page.length === PAGE;
        draw();
      } catch (e) {
        alert(e.message);
      } finally {
        more.disabled = false;
      }
    },
  }, "Load more");

  function draw() {
    const shown = deniedOnly ? events.filter((e) => e.decision === "denied") : events;
    set(list, ...(shown.length ? shown.map((e) => eventRow(e, nameOf))
      : [empty(deniedOnly ? "No denied events in what's loaded." : "No activity yet.")]));
    more.hidden = !hasMore;
  }

  draw();
  set(app, 
    h("div", { class: "page-head" }, h("h1", {}, "Logs"),
      h("label", { class: "toggle" },
        h("input", { type: "checkbox", onchange: (e) => { deniedOnly = e.target.checked; draw(); } }), "Denied only")),
    h("p", { class: "muted small" }, "Every tool call, agent call and run, newest first. Click a line for details."),
    list, h("div", { class: "center" }, more));
}

// ---------- markdown (safe subset) ----------

// Renders a small Markdown subset straight to DOM nodes (never HTML strings), so note text can't inject markup.
// Supports headings, paragraphs, **bold**, *italic*, `code`, fenced code blocks, lists, quotes, rules, links.
function renderMarkdown(text) {
  const root = h("div", { class: "markdown" });
  const lines = (text || "").replace(/\r\n/g, "\n").split("\n");
  let i = 0;
  let para = [];
  const flush = () => { if (para.length) { root.append(h("p", {}, inline(para.join(" ")))); para = []; } };

  while (i < lines.length) {
    const line = lines[i];
    let m;
    if (/^```/.test(line)) {
      flush();
      const code = [];
      for (i++; i < lines.length && !/^```/.test(lines[i]); i++) code.push(lines[i]);
      root.append(h("pre", { class: "code" }, h("code", {}, code.join("\n"))));
      i++;
    } else if ((m = line.match(/^(#{1,6})\s+(.*)$/))) {
      flush();
      root.append(h(`h${Math.min(m[1].length + 1, 6)}`, { class: "md-h" }, inline(m[2])));
      i++;
    } else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      flush(); root.append(h("hr")); i++;
    } else if (/^\s*([-*+]|\d+[.)])\s+/.test(line)) {
      flush();
      const ordered = /^\s*\d/.test(line);
      const items = [];
      for (; i < lines.length && (m = lines[i].match(/^\s*([-*+]|\d+[.)])\s+(.*)$/)); i++) items.push(h("li", {}, inline(m[2])));
      root.append(h(ordered ? "ol" : "ul", {}, items));
    } else if (/^>\s?/.test(line)) {
      flush();
      const quote = [];
      for (; i < lines.length && /^>\s?/.test(lines[i]); i++) quote.push(lines[i].replace(/^>\s?/, ""));
      root.append(h("blockquote", {}, inline(quote.join(" "))));
    } else if (!line.trim()) {
      flush(); i++;
    } else {
      para.push(line.trim()); i++;
    }
  }
  flush();
  return root;
}

function inline(text) {
  const out = [];
  const re = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\s][^*]*\*|_[^_\s][^_]*_)|(\[[^\]]+\]\([^)\s]+\))/g;
  let last = 0;
  let m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    if (m[1]) out.push(h("code", {}, t.slice(1, -1)));
    else if (m[2]) out.push(h("strong", {}, inline(t.slice(2, -2))));
    else if (m[3]) out.push(h("em", {}, inline(t.slice(1, -1))));
    else {
      const [, label, url] = t.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/);
      out.push(/^(https?:|mailto:)/i.test(url) ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, label) : t);
    }
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

// ---------- notes ----------

// Chat-app layout: a sidebar of notes on the left, the selected note filling the right.
let notesView = "preview"; // "preview" or "raw", remembered while the page is open

async function viewNotes(seq) {
  const [agents, notes] = await Promise.all([api.listAgents(), api.listNotes()]);
  const perms = await Promise.all(agents.map((a) => api.getPermissions(a.id).catch(() => ({ grants: {} }))));
  if (!alive(seq)) return;
  const nameOf = namer(agents);

  const access = {};
  agents.forEach((a, i) => {
    const st = grantsToState(perms[i].grants);
    if (!st.notesOn) return;
    for (const [note, level] of Object.entries(st.noteAccess)) {
      (access[note] ||= []).push(`${a.name} (${level === "write" ? "read & write" : "read"})`);
    }
  });

  const wanted = new URLSearchParams(location.hash.split("?")[1] || "").get("n");
  let selected = notes.find((n) => n.name === wanted) ? wanted : notes[0]?.name || null;
  const sidebar = h("aside", { class: "notes-sidebar" });
  const pane = h("section", { class: "notes-pane" });

  function select(name) {
    selected = name;
    drawSidebar();
    const note = notes.find((n) => n.name === name);
    if (note) showNote(note); else showEmpty();
  }

  function drawSidebar() {
    set(sidebar,
      h("div", { class: "notes-sidebar-head" },
        h("h1", {}, "Notes"),
        h("button", { class: "primary small", onclick: () => { selected = null; drawSidebar(); showCreate(); } }, "New")),
      notes.length
        ? h("div", { class: "notes-items" }, notes.map((n) => h("button", {
          class: `note-link ${n.name === selected ? "active" : ""}`, onclick: () => select(n.name),
        }, h("span", { class: "note-link-name" }, n.name), h("span", { class: "muted small" }, ago(n.updated_at)))))
        : h("p", { class: "muted small pad" }, "No notes yet."));
  }

  function showNote(n) {
    const who = n.updated_by === "user" ? "you" : nameOf(n.updated_by.replace(/^agent:/, ""));
    const body = h("div", { class: "note-body" });
    const toggle = h("div", { class: "segmented" },
      ["preview", "raw"].map((mode) => h("button", {
        class: notesView === mode ? "active" : "",
        onclick: () => { notesView = mode; showNote(n); },
      }, mode === "preview" ? "Preview" : "Raw")));
    set(body, !n.text ? empty("This note is empty.")
      : notesView === "preview" ? renderMarkdown(n.text) : h("pre", { class: "raw" }, n.text));

    set(pane,
      h("header", { class: "note-head" },
        h("div", { class: "grow" },
          h("h2", { class: "note-title" }, n.name),
          h("p", { class: "muted small" }, `Updated ${ago(n.updated_at)} by ${who} · `,
            access[n.name] ? `Used by ${access[n.name].join(", ")}` : "No agent can use this note yet")),
        toggle,
        h("button", { onclick: () => editNote(n) }, "Edit"),
        h("button", { class: "danger", onclick: () => removeNote(n) }, "Delete")),
      body);
  }

  function editNote(n) {
    const text = h("textarea", { class: "note-editor", maxlength: 20000 });
    text.value = n.text;
    const error = h("p", { class: "error", hidden: true });
    set(pane,
      h("header", { class: "note-head" },
        h("h2", { class: "note-title grow" }, n.name),
        h("button", { class: "primary", onclick: async () => {
          try { Object.assign(n, await api.updateNote(n.name, text.value)); select(n.name); }
          catch (e) { error.textContent = e.message; error.hidden = false; }
        } }, "Save"),
        h("button", { onclick: () => showNote(n) }, "Cancel")),
      error,
      h("p", { class: "muted small" }, "Markdown is supported: # headings, **bold**, *italic*, `code`, lists, links."),
      text);
    text.focus();
  }

  async function removeNote(n) {
    if (!confirm(`Delete the note ${n.name}? Agents that use it will get "no note named ${n.name}".`)) return;
    try {
      await api.deleteNote(n.name);
      notes.splice(notes.indexOf(n), 1);
      select(notes[0]?.name || null);
    } catch (e) { alert(e.message); }
  }

  function showCreate() {
    const name = h("input", { required: true, maxlength: 64, pattern: "[a-z0-9][a-z0-9\\-]*", placeholder: "e.g. research-log" });
    const text = h("textarea", { class: "note-editor", maxlength: 20000 });
    const error = h("p", { class: "error", hidden: true });
    set(pane, h("form", {
      class: "note-create",
      onsubmit: async (ev) => {
        ev.preventDefault();
        error.hidden = true;
        try {
          const created = await api.createNote(name.value.trim(), text.value);
          notes.unshift(created);
          select(created.name);
        } catch (e) { error.textContent = e.message; error.hidden = false; }
      },
    },
      h("header", { class: "note-head" },
        h("h2", { class: "grow" }, "New note"),
        h("button", { class: "primary", type: "submit" }, "Create"),
        h("button", { type: "button", onclick: () => select(notes[0]?.name || null) }, "Cancel")),
      field("Name", name, "Lowercase letters, digits and '-'. Agents and instructions refer to the note by this name, and it can't be changed later."),
      h("span", { class: "label" }, "Text (Markdown supported)"),
      text,
      error));
    name.focus();
  }

  function showEmpty() {
    set(pane, h("div", { class: "notes-empty" },
      h("h2", {}, "No note selected"),
      h("p", { class: "muted" }, "Notes are text you share with agents: a style guide they read, or a log they append to. Agents can use only the notes you give them in their permissions."),
      h("button", { class: "primary", onclick: () => { selected = null; drawSidebar(); showCreate(); } }, "New note")));
  }

  set(app, h("div", { class: "notes-layout" }, sidebar, pane));
  select(selected);
}
