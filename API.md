# API

The contract between the backend service and its clients. Any change to a route, request model or
response model updates this file in the same commit. The running service also serves its exact spec
at `/openapi.json` and a try-it page at `/docs`; if they disagree with this file, fix that first.

## Conventions

- All routes take and return JSON.
- Errors on `/api` routes: `{"error": {"code": "...", "message": "..."}}` *(under construction, step 5)*.
- Auth: every `/api` route except register and login needs `Authorization: Bearer <token>`. A 401 means
  "log in again". *(under construction, step 5)*
- Run status values: `running`, `done`, `failed`.
- Live activity: poll `GET /api/events?root_run_id=...&after=<last ts>` every second until the root run
  is `done` or `failed`. *(under construction, step 5)*

## Frontend API (under construction, step 5)

Planned shapes are in the design doc (D10). Each will be documented here as it is built.

| Method and path | Purpose |
| --- | --- |
| `POST /api/auth/register` | Create a user, returns a token |
| `POST /api/auth/login` | Returns a token |
| `GET /api/me` | Current user |
| `GET /api/agents` | List my agents |
| `POST /api/agents` | Create an agent (grants nothing) |
| `GET /api/agents/{id}` | One agent |
| `PATCH /api/agents/{id}` | Edit an agent |
| `DELETE /api/agents/{id}` | Delete an agent and its grants |
| `GET /api/agents/{id}/permissions` | Read grants |
| `PUT /api/agents/{id}/permissions` | Replace grants |
| `PATCH /api/agents/{id}/permissions` | Set one grant, body `{key, value}` |
| `GET /api/tools` | Tool list (fetched from the MCP service) |
| `POST /api/agents/{id}/runs` | Start a run, body `{input}`, returns `{run_id}` right away |
| `GET /api/runs?root_run_id=` | Runs in one workflow |
| `GET /api/runs/{run_id}` | Run status and output |
| `GET /api/runs/{run_id}/messages` | Step-by-step history |
| `GET /api/events?root_run_id=&after=` | Events for live activity |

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
  "skills": [
    {"id": "write_summary", "name": "Write summary",
     "description": "Write a short cited summary from research notes and sources.", "tags": ["writing", "summary"]}
  ]
}
```

## Internal, not for the frontend

### `POST /agents/{agent_id}/a2a`

A2A JSON-RPC 2.0, method `SendMessage` only (A2A 1.0.0 subset: no streaming, push notifications,
`GetTask` or `CancelTask`). Called only by the MCP service's `send_to_agent` tool.

- Header `X-Internal-Token` (required). Wrong or missing: HTTP `401`. The client also sends `A2A-Version: 1.0`.
- Runs the target agent synchronously as a new run (`trigger="a2a"`) and replies when it finishes.
- `message.metadata` must carry our handoff keys:

| Key | Type | Meaning |
| --- | --- | --- |
| `skill_id` | str | One of the target agent's skill ids |
| `owner_uid` | str | Must match the target agent's owner |
| `hop_count` | int | Sender's hop count + 1. Above 3: rejected |
| `parent_run_id` | str or null | The sender's run |
| `root_run_id` | str or null | The chain's first run; becomes the task's `contextId` |

Every reply is HTTP `200` with a JSON-RPC body:

| Outcome | Result |
| --- | --- |
| Run finished | task, state `TASK_STATE_COMPLETED`, output in `artifacts[0].parts[0].text`, task `id` = new run id |
| Run failed (step limit, exception, timeout) | task, state `TASK_STATE_FAILED`, reason in `status.message` |
| Hop limit exceeded, or unknown skill | task, state `TASK_STATE_REJECTED`, reason in `status.message`; no run created |
| Unknown agent, or agent owned by someone else | error `-32602` |
| Bad metadata or no text parts | error `-32602` |
| Method other than `SendMessage` | error `-32601` |
| Not a JSON-RPC request / not JSON | error `-32600` / `-32700` |

Example request:

```json
{"jsonrpc": "2.0", "id": "1", "method": "SendMessage",
 "params": {"message": {"role": "ROLE_USER", "messageId": "c0ffee",
   "parts": [{"text": "Summarize these sources: ..."}],
   "metadata": {"skill_id": "write_summary", "owner_uid": "demo", "hop_count": 1,
                "parent_run_id": "5tJKeTh2OkicORxQwojc", "root_run_id": "5tJKeTh2OkicORxQwojc"}}}}
```

Example response:

```json
{"jsonrpc": "2.0", "id": "1",
 "result": {"task": {"id": "6doRm0mIzyChZadhy7fC", "contextId": "5tJKeTh2OkicORxQwojc",
   "status": {"state": "TASK_STATE_COMPLETED", "timestamp": "2026-12-01T03:43:23.512Z"},
   "artifacts": [{"artifactId": "9a1b...", "parts": [{"text": "MCP and A2A serve ..."}]}]}}}
```
