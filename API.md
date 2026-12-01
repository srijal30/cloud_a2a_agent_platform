# API

The contract between the backend service and its clients. Any change to a route, request model or
response model updates this file in the same commit. The running service also serves its exact spec
at `/openapi.json` and a try-it page at `/docs`; if they disagree with this file, fix that first.

## Conventions

- All routes take and return JSON. Timestamps are ISO 8601 UTC.
- **Auth:** every `/api` route except register and login needs `Authorization: Bearer <token>`. Tokens last
  12 hours. Any `401` means "log in again": send the user back to the login page.
- **Errors** on every route except the A2A JSON-RPC body: `{"error": {"code": "...", "message": "..."}}`.
  Common codes: `unauthorized` (401), `not_found` (404), `validation_error` (422, message names the field),
  plus route-specific codes listed below.
- **Ownership:** you only ever see your own agents, runs and events. Another user's agent is a `404`, not a `403`.
- Run status values: `running`, `done`, `failed`.
- **Live activity (polling pattern):** after starting a run, call
  `GET /api/events?root_run_id=<root_run_id>&after=<ts of the last event you have>` every second (omit `after`
  the first time). Append the returned events and stop when `root_status` is no longer `running`; then read the
  output from `GET /api/runs/<root_run_id>`.

## Frontend API

| Method and path | Purpose | Status |
| --- | --- | --- |
| `POST /api/auth/register` | Create a user, returns a token | built |
| `POST /api/auth/login` | Returns a token | built |
| `GET /api/me` | Current user | built |
| `GET /api/agents` | List my agents | built |
| `POST /api/agents` | Create an agent (grants nothing) | built |
| `GET /api/agents/{id}` | One agent | built |
| `PATCH /api/agents/{id}` | Edit an agent | built |
| `DELETE /api/agents/{id}` | Delete an agent and its grants | built |
| `GET /api/agents/{id}/permissions` | Read grants | built |
| `PUT /api/agents/{id}/permissions` | Replace grants | built |
| `PATCH /api/agents/{id}/permissions` | Set one grant | built |
| `GET /api/tools` | Tool list (fetched from the MCP service) | built |
| `GET /api/notes` | My notes | built |
| `POST /api/notes` | Create a note | built |
| `PATCH /api/notes/{name}` | Replace a note's text | built |
| `DELETE /api/notes/{name}` | Delete a note | built |
| `POST /api/agents/{id}/runs` | Start a run, body `{input}`, returns `{run_id, root_run_id}` right away | built |
| `GET /api/runs/recent?limit=&before=&agent_id=` | My newest runs, paged | built |
| `GET /api/runs?root_run_id=` | Runs in one workflow | built |
| `GET /api/runs/{run_id}` | Run status and output | built |
| `GET /api/runs/{run_id}/messages` | Step-by-step history | built |
| `GET /api/events/recent?limit=&before=` | My newest events, paged | built |
| `GET /api/events?root_run_id=&after=` | Events for live activity | built |

### Shared objects

**User**: `{"uid": "Kx3...", "username": "alice", "created_at": "2026-12-01T04:00:00Z"}`

**Agent**:

```json
{"id": "aB12...", "name": "Writer", "description": "Turns sources into a short cited summary.",
 "instructions": "You are a writer...", "model": null,
 "created_at": "2026-12-01T04:00:00Z", "updated_at": "2026-12-01T04:00:00Z"}
```

- `name` 1-100 chars; `description` 1-1000 (required: other agents read it to decide whether to call this one);
  `instructions` (the system prompt) 1-20,000; `model` null for the server default.

**Permissions**: `{"agent_id": "aB12...", "grants": {"mcp:web_search": true}, "updated_by": "Kx3...", "updated_at": "..."}`

- `grants` maps a permission key to allowed or not. **A missing key means denied.** Keys:

| Key | Allows |
| --- | --- |
| `mcp:<tool_name>` | Calling that tool at all (lowercase letters, digits, `_`) |
| `note:<note_name>:read` | Reading that note (with `mcp:notes_read`) |
| `note:<note_name>:write` | Reading and changing that note (with `mcp:notes_write` / `mcp:notes_append`) |
| `a2a:<agent_id>` | Calling that agent (with `mcp:call_agent`); also makes it show in `list_agents` |

- Notes tools and `call_agent` need **both** their `mcp:` key and the per-note or per-agent key.
- The UI groups these into "Use notes" (all four `mcp:notes_*` keys plus `note:` keys) and "Connect to other
  agents" (`mcp:list_agents`, `mcp:call_agent` plus `a2a:` keys); the API just stores the map.
- `updated_by` and `updated_at` are null if the grants were never set.

### `POST /api/auth/register`

No auth. Registration needs the shared registration key from the admin; changing that key never affects
users who already registered.

- Body: `{"username": str, "password": str, "registration_key": str}`. Username 3-32 of letters, digits,
  `_`, `.`, `-` (stored lowercase, so case-insensitive); password 8-200 chars.
- `201`: `{"token": str, "expires_in": 43200, "user": User}`
- `403` `registration_closed` (no key configured on the server) or `bad_registration_key`
- `409` `username_taken`
- `422` `validation_error`

```json
// request
{"username": "alice", "password": "correct-horse", "registration_key": "k3y-from-admin"}
// 201
{"token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...", "expires_in": 43200,
 "user": {"uid": "Kx3...", "username": "alice", "created_at": "2026-12-01T04:00:00Z"}}
```

### `POST /api/auth/login`

No auth.

- Body: `{"username": str, "password": str}` (username is case-insensitive)
- `200`: same as register
- `401` `bad_credentials`: wrong username or password (same message for both)

### `GET /api/me`

- `200`: User
- `401` `unauthorized`

### `GET /api/agents`

- `200`: list of Agent, oldest first

### `POST /api/agents`

Creates an agent with **no grants**: it can't call any tool until permissions are set.

- Body: `{"name", "description", "instructions", "model"?}` (see Agent)
- `201`: Agent
- `422` `validation_error`

```json
// request
{"name": "Writer", "description": "Turns sources into a short cited summary.",
 "instructions": "You are a writer..."}
```

### `GET /api/agents/{id}`

- `200`: Agent
- `404` `not_found` (also for another user's agent)

### `PATCH /api/agents/{id}`

Changes only the fields present in the body (any of `name`, `description`, `instructions`, `model`).

- `200`: the updated Agent
- `404`, `422`

### `DELETE /api/agents/{id}`

Deletes the agent and its grants. Its past runs and events are kept.

- `204`: no body
- `404`

### `GET /api/agents/{id}/permissions`

- `200`: Permissions (`grants` is `{}` for a new agent)
- `404`

### `PUT /api/agents/{id}/permissions`

Replaces all grants. The agent form saves this way (it computes the whole map from its checkboxes).

- Body: `{"grants": {"mcp:web_search": true, "mcp:call_agent": true, "mcp:list_agents": true, "a2a:aB12": true}}`
- `200`: Permissions
- `404`; `422` for an invalid key

### `PATCH /api/agents/{id}/permissions`

Sets one grant, leaving the others alone. This is what a permission toggle calls; the change applies from the
agent's very next tool call.

- Body: `{"key": "mcp:notes_write", "value": false}`
- `200`: Permissions (all grants, after the change)
- `404`; `422` for an invalid key

### Notes

Notes belong to you. Agents can only use the notes you grant them (`note:<name>:read|write`), through the
`notes_*` tools.

**Note**: `{"name": "research-log", "text": "...", "created_at": "...", "updated_at": "...", "updated_by": "user"}`

- `name`: 1-64 lowercase letters, digits or `-`, starting with a letter or digit. Unique per user and fixed once
  created (grants and agent instructions refer to it).
- `text`: up to 20,000 chars.
- `updated_by`: `"user"`, or `"agent:<agent_id>"` for the agent that last changed it.

### `GET /api/notes`

- `200`: list of Note, most recently updated first

### `POST /api/notes`

- Body: `{"name": str, "text"?: str}`
- `201`: Note
- `409` `note_exists`; `422`

### `PATCH /api/notes/{name}`

- Body: `{"text": str}` (replaces the text)
- `200`: Note
- `404`; `422`

### `DELETE /api/notes/{name}`

Grants that mention the note stay but do nothing; an agent that tries it gets "no note named ...".

- `204`
- `404`

### `GET /api/tools`

The MCP service's tools, for the permission checkboxes.

- `200`: list of `{"name", "description", "permission_key", "input_schema"}`; `permission_key` is `mcp:<name>`
- Tools today: `web_search`, `web_fetch`, `notes_list`, `notes_read`, `notes_write`, `notes_append`,
  `list_agents`, `call_agent`.

```json
[{"name": "web_search", "description": "Search the web. Returns a list of {title, url, snippet}.",
  "permission_key": "mcp:web_search", "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}}},
 {"name": "call_agent", "description": "Give another agent a task...", "permission_key": "mcp:call_agent",
  "input_schema": {"type": "object"}}]
```

### Run objects

**Run**:

```json
{"id": "EmxIDF8FkDHx5Xlm5V80", "agent_id": "demo-researcher", "trigger": "manual",
 "parent_run_id": null, "root_run_id": "EmxIDF8FkDHx5Xlm5V80", "hop_count": 0,
 "input": "What is WebAssembly used for?", "status": "done", "output": "WebAssembly (Wasm) is used for ...",
 "error": null, "step_count": 5, "started_at": "2026-12-01T04:12:49.512Z", "finished_at": "2026-12-01T04:12:54.103Z"}
```

- `trigger`: `manual` (Run button), `a2a` (started by another agent's `call_agent`), `schedule`.
- A workflow is the runs sharing one `root_run_id`: the run you started plus the runs of agents it called
  (`parent_run_id` links each to its caller, `hop_count` is its depth).
- `output` is set when `done`; `error` when `failed` (step limit, exception, `timeout`, or
  `interrupted (the server stopped mid-run)`).

**Message** (one step of a run's history):

```json
{"seq": 1, "role": "model", "text": null,
 "tool_calls": [{"id": "c1", "name": "web_search", "args": {"query": "WebAssembly uses"}}],
 "tool_result": null, "ts": "2026-12-01T04:12:50.001Z"}
```

- `role` is `user` (the task), `model` (text and/or `tool_calls`), or `tool` (`tool_result`:
  `{"id", "name", "content", "is_error"}`; `content` is the tool's output as text, at most ~4,000 chars).

**Event** (live activity and audit log):

```json
{"id": "Dj35uV3Qo4XtIe4ERMSZ", "ts": "2026-12-01T04:12:50.334Z", "agent_id": "demo-researcher",
 "run_id": "EmxIDF8FkDHx5Xlm5V80", "root_run_id": "EmxIDF8FkDHx5Xlm5V80",
 "kind": "mcp", "action": "web_search", "target": "mcp:web_search",
 "decision": "allowed", "reason": "granted", "latency_ms": 777}
```

- `kind` `mcp` (a tool call), `a2a` (a `call_agent` call), `agent` (`action` is `run_started`, `run_done`
  or `run_failed`), `scheduler`.
- `target` is the permission key that decided the call: for a denial, the key that failed (e.g.
  `note:research-log:write`); otherwise the most specific key granted (`a2a:<agent_id>`, `note:<name>:write`,
  or `mcp:<tool>`).
- `decision` is `allowed` or `denied` for `mcp` and `a2a` events, null otherwise. **Show `denied` events
  prominently with their `reason`** (e.g. `mcp:web_search is turned off for this agent`,
  `note:research-log:write is not granted to this agent`). An allowed call has `reason` `granted`, or, if the tool then
  failed, a reason starting with `tool failed:`.

### `POST /api/agents/{id}/runs`

Starts the agent in the background and returns immediately.

- Body: `{"input": str}` (1-20,000 chars)
- `202`: `{"run_id": str, "root_run_id": str}` (equal for a run you start)
- `404` (unknown agent or someone else's), `422`

### `GET /api/runs/recent?limit=<n>&before=<ts>&agent_id=<id>`

Your newest runs across all workflows, one page at a time.

- `limit` 1-100 (default 20); `agent_id` (optional) for one agent's runs
- `before` (optional): only runs that started strictly earlier. For the next page, pass the `started_at` of the
  last run you received. Older runs are always reachable this way.
- `200`: list of Run, newest first

### `GET /api/runs?root_run_id=<id>`

- `200`: list of Run in the workflow, oldest first (empty if it isn't yours)

### `GET /api/runs/{run_id}`

- `200`: Run
- `404`

### `GET /api/runs/{run_id}/messages`

- `200`: list of Message in order
- `404`

### `GET /api/events/recent?limit=<n>&before=<ts>`

Your newest events across all workflows (the logs page), one page at a time.

- `limit` 1-200 (default 50)
- `before` (optional): only events strictly earlier; pass the `ts` of the last event you received for the next page
- `200`: list of Event, **newest first** (unlike the per-workflow route below, which is oldest first)

### `GET /api/events?root_run_id=<id>&after=<ts>`

- `after` (optional): ISO timestamp; only events strictly later are returned. Pass the `ts` of the last event
  you received, exactly as returned.
- `200`: `{"root_status": "running" | "done" | "failed", "events": [Event, ...]}`, oldest first
- `404`: no such workflow, or not yours

```json
{"root_status": "running",
 "events": [{"id": "...", "ts": "2026-12-01T04:12:51.020Z", "agent_id": "demo-researcher", "run_id": "...",
             "root_run_id": "...", "kind": "mcp", "action": "list_agents", "target": "mcp:list_agents",
             "decision": "allowed", "reason": "granted", "latency_ms": 12}]}
```

## Public A2A

### `GET /agents/{agent_id}/.well-known/agent-card.json`

The agent's A2A Agent Card (A2A 1.0.0 fields). No auth.

- `200`: Agent Card
- `404`: no such agent

Example response:

```json
{
  "name": "Writer",
  "description": "Turns sources into a short cited summary.",
  "supportedInterfaces": [
    {"url": "http://localhost:8000/agents/demo-writer/a2a", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
  ],
  "version": "0.1.0",
  "capabilities": {"streaming": false, "pushNotifications": false},
  "defaultInputModes": ["text/plain"],
  "defaultOutputModes": ["text/plain"],
  "skills": [{"id": "general", "name": "Writer", "description": "Turns sources into a short cited summary.", "tags": []}]
}
```

`skills` always has one entry generated from the agent's name and description (A2A cards list skills; agents
here don't define their own).

## Internal, not for the frontend

### `POST /agents/{agent_id}/a2a`

A2A JSON-RPC 2.0, method `SendMessage` only (A2A 1.0.0 subset: no streaming, push notifications,
`GetTask` or `CancelTask`). Called only by the MCP service's `call_agent` tool.

- Header `X-Internal-Token` (required). Wrong or missing: HTTP `401`. The client also sends `A2A-Version: 1.0`.
- Runs the target agent synchronously as a new run (`trigger="a2a"`) and replies when it finishes.
- `message.metadata` must carry our keys:

| Key | Type | Meaning |
| --- | --- | --- |
| `owner_uid` | str | Must match the target agent's owner |
| `hop_count` | int | Sender's hop count + 1. Above 3: rejected |
| `parent_run_id` | str or null | The sender's run |
| `root_run_id` | str or null | The chain's first run; becomes the task's `contextId` |

Every reply is HTTP `200` with a JSON-RPC body:

| Outcome | Result |
| --- | --- |
| Run finished | task, state `TASK_STATE_COMPLETED`, output in `artifacts[0].parts[0].text`, task `id` = new run id |
| Run failed (step limit, exception, timeout) | task, state `TASK_STATE_FAILED`, reason in `status.message` |
| Hop limit exceeded | task, state `TASK_STATE_REJECTED`, reason in `status.message`; no run created |
| Unknown agent, or agent owned by someone else | error `-32602` |
| Bad metadata or no text parts | error `-32602` |
| Method other than `SendMessage` | error `-32601` |
| Not a JSON-RPC request / not JSON | error `-32600` / `-32700` |

Example request:

```json
{"jsonrpc": "2.0", "id": "1", "method": "SendMessage",
 "params": {"message": {"role": "ROLE_USER", "messageId": "c0ffee",
   "parts": [{"text": "Summarize these sources: ..."}],
   "metadata": {"owner_uid": "Rxa0VfAu4bYb85raKZQh", "hop_count": 1,
                "parent_run_id": "5tJKeTh2OkicORxQwojc", "root_run_id": "5tJKeTh2OkicORxQwojc"}}}}
```

Example response:

```json
{"jsonrpc": "2.0", "id": "1",
 "result": {"task": {"id": "6doRm0mIzyChZadhy7fC", "contextId": "5tJKeTh2OkicORxQwojc",
   "status": {"state": "TASK_STATE_COMPLETED", "timestamp": "2026-12-01T03:43:23.512Z"},
   "artifacts": [{"artifactId": "9a1b...", "parts": [{"text": "MCP and A2A serve ..."}]}]}}}
```
