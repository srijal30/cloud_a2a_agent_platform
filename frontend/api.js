// Every backend call lives here, one function per endpoint in API.md.

const TOKEN_KEY = "agent_platform_token";

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export const auth = {
  get token() {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  set(token) {
    try { localStorage.setItem(TOKEN_KEY, token); } catch { /* private mode: token lasts this page only */ }
    memoryToken = token;
  },
  clear() {
    try { localStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ }
    memoryToken = null;
  },
};
let memoryToken = null;

function query(params) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v != null && v !== "") q.set(k, v);
  const s = q.toString();
  return s ? `?${s}` : "";
}

async function request(method, path, body) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = auth.token || memoryToken;
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 401 && !path.startsWith("/api/auth/")) {
    auth.clear();
    location.hash = "#/login";
    throw new ApiError(401, "unauthorized", "Your session ended. Please log in again.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.error?.code || "error", data?.error?.message || res.statusText);
  return data;
}

export const api = {
  // Auth
  register: (username, password, registration_key) =>
    request("POST", "/api/auth/register", { username, password, registration_key }),
  login: (username, password) => request("POST", "/api/auth/login", { username, password }),
  me: () => request("GET", "/api/me"),

  // Agents
  listAgents: () => request("GET", "/api/agents"),
  createAgent: (agent) => request("POST", "/api/agents", agent),
  getAgent: (id) => request("GET", `/api/agents/${encodeURIComponent(id)}`),
  updateAgent: (id, fields) => request("PATCH", `/api/agents/${encodeURIComponent(id)}`, fields),
  deleteAgent: (id) => request("DELETE", `/api/agents/${encodeURIComponent(id)}`),

  // Permissions and tools
  getPermissions: (id) => request("GET", `/api/agents/${encodeURIComponent(id)}/permissions`),
  replacePermissions: (id, grants) => request("PUT", `/api/agents/${encodeURIComponent(id)}/permissions`, { grants }),
  setGrant: (id, key, value) => request("PATCH", `/api/agents/${encodeURIComponent(id)}/permissions`, { key, value }),
  listTools: () => request("GET", "/api/tools"),

  // Runs
  startRun: (agentId, input) => request("POST", `/api/agents/${encodeURIComponent(agentId)}/runs`, { input }),
  getRun: (runId) => request("GET", `/api/runs/${encodeURIComponent(runId)}`),
  workflowRuns: (rootRunId) => request("GET", `/api/runs${query({ root_run_id: rootRunId })}`),
  recentRuns: ({ limit, before, agentId } = {}) =>
    request("GET", `/api/runs/recent${query({ limit, before, agent_id: agentId })}`),
  runMessages: (runId) => request("GET", `/api/runs/${encodeURIComponent(runId)}/messages`),

  // Events
  workflowEvents: (rootRunId, after) => request("GET", `/api/events${query({ root_run_id: rootRunId, after })}`),
  recentEvents: ({ limit, before } = {}) => request("GET", `/api/events/recent${query({ limit, before })}`),

  // Notes
  listNotes: () => request("GET", "/api/notes"),
  createNote: (name, text) => request("POST", "/api/notes", { name, text }),
  updateNote: (name, text) => request("PATCH", `/api/notes/${encodeURIComponent(name)}`, { text }),
  deleteNote: (name) => request("DELETE", `/api/notes/${encodeURIComponent(name)}`),
};
