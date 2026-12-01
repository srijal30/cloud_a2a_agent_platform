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
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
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

const routes = { login: viewLogin, register: viewRegister, dashboard: viewDashboard, agents: viewAgents, logs: viewLogs, notes: viewNotes };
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
  app.replaceChildren(h("p", { class: "muted" }, "Loading…"));
  try {
    await routes[route](seq);
  } catch (e) {
    if (alive(seq)) app.replaceChildren(errorBox(e));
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
  nav.replaceChildren(
    link("dashboard", "Dashboard"), link("agents", "Agents"), link("logs", "Logs"), link("notes", "Notes"),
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
  app.replaceChildren(form);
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
  const [user, agents, runs, events] = await Promise.all([
    loadMe(), api.listAgents(), api.recentRuns({ limit: 50 }), api.recentEvents({ limit: 200 })]);
  if (!alive(seq)) return;
  const nameOf = namer(agents);
  const dayAgo = Date.now() - 86_400_000;
  const runs24 = runs.filter((r) => new Date(r.started_at) > dayAgo);
  const denied = events.filter((e) => e.decision === "denied");
  const denied24 = denied.filter((e) => new Date(e.ts) > dayAgo);
  const stat = (label, value, href) => h(href ? "a" : "div", { class: "stat", href }, h("div", { class: "stat-value" }, value), h("div", { class: "muted small" }, label));

  app.replaceChildren(
    h("h1", {}, `Hi, ${user.username}`),
    h("p", { class: "muted" }, `Member since ${new Date(user.created_at).toLocaleDateString()}`),
    h("div", { class: "stats" },
      stat("Agents", agents.length, "#/agents"),
      stat("Runs in the last 24 h", runs24.length),
      stat("Denied calls in the last 24 h", denied24.length, "#/logs")),
    section("Recent runs", runs.length ? h("div", { class: "list" }, runs.slice(0, 8).map((r) => runRow(r, nameOf)))
      : empty("No runs yet. Open an agent and give it a task.")),
    section("Recent denials", denied.length ? h("div", { class: "list" }, denied.slice(0, 5).map((e) => eventRow(e, nameOf)))
      : empty("Nothing has been denied recently.")));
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
      createSlot.replaceChildren(agentForm(ctx, null, {}, {
        onDone: render,
        onCancel: () => { createSlot.replaceChildren(); newButton.hidden = false; },
      }));
    },
  }, "New agent");

  app.replaceChildren(
    h("div", { class: "page-head" }, h("h1", {}, "Agents"), newButton),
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

    el.replaceChildren(notesBox, agentsBox, toolsBox);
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
  const card = h("details", {
    class: "card agent", ontoggle: () => { if (card.open && !loaded) { loaded = true; showDetails(); } },
  },
    h("summary", {}, h("div", { class: "agent-head" }, h("strong", {}, agent.name), h("span", { class: "muted" }, agent.description))),
    body);

  async function showDetails() {
    body.replaceChildren(h("p", { class: "muted" }, "Loading…"));
    try {
      const [perm, runs] = await Promise.all([api.getPermissions(agent.id), api.recentRuns({ limit: 5, agentId: agent.id })]);
      const runsBox = h("div");
      const drawRuns = (list) => runsBox.replaceChildren(list.length
        ? h("div", { class: "list" }, list.map((r) => runRow(r, ctx.nameOf))) : empty("No runs yet."));
      drawRuns(runs);
      const refreshRuns = async () => drawRuns(await api.recentRuns({ limit: 5, agentId: agent.id }));

      body.replaceChildren(
        runPanel(agent, ctx, refreshRuns),
        section("Permissions", permissionsSummary(ctx, perm.grants)),
        section("Instructions", h("pre", { class: "prose" }, agent.instructions)),
        section("Recent runs", runsBox),
        h("div", { class: "row actions" },
          h("button", { onclick: () => edit(perm.grants) }, "Edit"),
          h("button", { class: "danger", onclick: remove }, "Delete")));
    } catch (e) {
      body.replaceChildren(errorBox(e));
    }
  }

  function edit(grants) {
    body.replaceChildren(agentForm(ctx, agent, grants, { onDone: render, onCancel: showDetails }));
  }

  async function remove() {
    if (!confirm(`Delete ${agent.name}? Its past runs and logs are kept.`)) return;
    try { await api.deleteAgent(agent.id); render(); } catch (e) { alert(e.message); }
  }

  return card;
}

function runPanel(agent, ctx, onFinished) {
  const input = h("textarea", { rows: 2, maxlength: 20000, placeholder: `Give ${agent.name} a task…` });
  const button = h("button", { class: "primary" }, "Run");
  const out = h("div", { class: "run-out" });

  button.addEventListener("click", async () => {
    const task = input.value.trim();
    if (!task) { input.focus(); return; }
    button.disabled = true;
    const status = h("p", { class: "muted small" }, "Starting…");
    const feed = h("ol", { class: "feed" });
    const result = h("div");
    out.replaceChildren(status, feed, result);
    const seq = viewSeq;
    try {
      const { root_run_id } = await api.startRun(agent.id, task);
      status.textContent = "Running… (live activity below)";
      let after = null;
      let state = "running";
      while (state === "running" && alive(seq)) {
        await sleep(1000);
        const res = await api.workflowEvents(root_run_id, after);
        for (const e of res.events) { feed.append(feedLine(e, ctx.nameOf)); after = e.ts; }
        state = res.root_status;
      }
      if (!alive(seq)) return;
      const run = await api.getRun(root_run_id);
      status.replaceChildren(statusPill(run.status), ` · ${run.step_count} steps`);
      result.replaceChildren(run.status === "done"
        ? h("pre", { class: "prose output" }, run.output)
        : h("p", { class: "error" }, run.error));
      onFinished?.().catch?.(() => {});
    } catch (e) {
      status.replaceChildren(errorBox(e));
    } finally {
      button.disabled = false;
    }
  });

  return h("div", { class: "run-panel" }, h("div", { class: "row" }, input, button), out);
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
    list.replaceChildren(...(shown.length ? shown.map((e) => eventRow(e, nameOf))
      : [empty(deniedOnly ? "No denied events in what's loaded." : "No activity yet.")]));
    more.hidden = !hasMore;
  }

  draw();
  app.replaceChildren(
    h("div", { class: "page-head" }, h("h1", {}, "Logs"),
      h("label", { class: "toggle" },
        h("input", { type: "checkbox", onchange: (e) => { deniedOnly = e.target.checked; draw(); } }), "Denied only")),
    h("p", { class: "muted small" }, "Every tool call, agent call and run, newest first. Click a line for details."),
    list, h("div", { class: "center" }, more));
}

// ---------- notes ----------

async function viewNotes(seq) {
  const [agents, notes] = await Promise.all([api.listAgents(), api.listNotes()]);
  const perms = await Promise.all(agents.map((a) => api.getPermissions(a.id).catch(() => ({ grants: {} }))));
  if (!alive(seq)) return;
  const nameOf = namer(agents);

  // Which agents can use each note, from their grants.
  const access = {};
  agents.forEach((a, i) => {
    const s = grantsToState(perms[i].grants);
    if (!s.notesOn) return;
    for (const [note, level] of Object.entries(s.noteAccess)) (access[note] ||= []).push(`${a.name} (${level === "write" ? "read & write" : "read"})`);
  });

  const createSlot = h("div");
  const newButton = h("button", { class: "primary", onclick: () => { newButton.hidden = true; createSlot.replaceChildren(noteCreateForm()); } }, "New note");

  function noteCreateForm() {
    const name = h("input", { required: true, maxlength: 64, pattern: "[a-z0-9][a-z0-9-]*", placeholder: "e.g. research-log" });
    const text = h("textarea", { rows: 5, maxlength: 20000 });
    const error = h("p", { class: "error", hidden: true });
    return h("form", {
      class: "card form", onsubmit: async (ev) => {
        ev.preventDefault();
        error.hidden = true;
        try { await api.createNote(name.value.trim(), text.value); render(); }
        catch (e) { error.textContent = e.message; error.hidden = false; }
      },
    },
      h("h2", {}, "New note"),
      field("Name", name, "Lowercase letters, digits and '-'. This is how agents and instructions refer to it, and it can't be changed later."),
      field("Text", text),
      error,
      h("div", { class: "row" }, h("button", { class: "primary", type: "submit" }, "Create note"),
        h("button", { type: "button", onclick: () => { createSlot.replaceChildren(); newButton.hidden = false; } }, "Cancel")));
  }

  function noteItem(n) {
    const body = h("div");
    const who = n.updated_by === "user" ? "you" : nameOf(n.updated_by.replace(/^agent:/, ""));
    function show() {
      body.replaceChildren(
        h("pre", { class: "prose" }, n.text || "(empty)"),
        h("div", { class: "row" },
          h("span", { class: "muted small grow" }, access[n.name] ? `Used by ${access[n.name].join(", ")}` : "No agent can use this note yet."),
          h("button", { class: "small", onclick: editMode }, "Edit"),
          h("button", { class: "small danger", onclick: remove }, "Delete")));
    }
    function editMode() {
      const text = h("textarea", { rows: 8, maxlength: 20000 });
      text.value = n.text;
      body.replaceChildren(text, h("div", { class: "row" },
        h("button", { class: "primary small", onclick: async () => {
          try { Object.assign(n, await api.updateNote(n.name, text.value)); show(); } catch (e) { alert(e.message); }
        } }, "Save"),
        h("button", { class: "small", onclick: show }, "Cancel")));
    }
    async function remove() {
      if (!confirm(`Delete the note ${n.name}? Agents that use it will get "no note named ${n.name}".`)) return;
      try { await api.deleteNote(n.name); render(); } catch (e) { alert(e.message); }
    }
    show();
    return h("div", { class: "item note" },
      h("div", { class: "row" }, h("code", { class: "strong" }, n.name),
        h("span", { class: "muted small grow right" }, `updated ${ago(n.updated_at)} by ${who}`)),
      body);
  }

  app.replaceChildren(
    h("div", { class: "page-head" }, h("h1", {}, "Notes"), newButton),
    h("p", { class: "muted small" }, "Your notes. Agents can read or write only the notes you give them in their permissions."),
    createSlot,
    notes.length ? h("div", { class: "list" }, notes.map(noteItem)) : empty("No notes yet."));
}
