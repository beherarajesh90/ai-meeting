# Backend and agents guide

For the backend developer. It covers the FastAPI app, the agent workers and orchestrator, the internal channel between them, persistence, and testing. Product intent and the rules about sources of truth are in the [design doc](superpowers/specs/2026-12-22-ai-meeting-platform-design.md). Public API and message shapes are in [contracts](contracts.md) and are not repeated here.

Labels: Proposed means drafted here and open to change. Verify means check the current official docs before building on it. Do not write LiveKit or LangGraph calls from memory.

## 1. Stack

| Area | Choice | Status |
|---|---|---|
| Language | Python 3.12 | Proposed |
| Web | FastAPI, Uvicorn | Agreed |
| Database | PostgreSQL, SQLAlchemy 2 async, asyncpg, Alembic | Proposed (Postgres agreed) |
| Settings | pydantic-settings reading environment variables | Proposed |
| Auth | Argon2 password hashing, JWT access tokens, rotating refresh tokens stored hashed | Proposed |
| Real-time AI | LiveKit Agents (Python) | Agreed |
| Orchestration | LangGraph with a Postgres checkpointer | Agreed (checkpointer Proposed) |
| Packaging | `uv` workspace with `backend/` and `agents/` as two packages sharing a small common library | Proposed |
| Quality | Ruff, mypy or pyright, pytest | Proposed |
| Logging | Structured JSON logs with a request id on every line | Proposed |

## 2. Backend layout

The folder layout for `backend/`, `agents/` and `common/`, and how the pieces fit, are in [backend architecture](architecture/backend.md), sections 1 to 3. Keep each feature as route, service and model files, and keep LiveKit server classes inside `app/livekit/`.

## 3. API behavior rules

The shapes are in [contracts](contracts.md). These are the behavior rules the contract cannot express.

- Every route checks membership or host role through a shared dependency. Never trust an id from the request body alone.
- Errors use the shared handler so the response always matches the error shape.
- `join-token` checks the meeting is not `ended`, the caller is a member, and the room is under its participant limit (6 humans and 3 agents, Proposed). It then mints a short-lived token. The LiveKit API secret is read from settings and never logged. Verify the SDK call for tokens and the grant names.
- `POST /meetings/{id}/agents` is idempotent. A unique partial index on (meeting_id, agent_definition_id) for active rows prevents duplicates.
- Transcript sequence numbers are assigned in one transaction by incrementing `meetings.transcript_seq`. Clients rely on `seq` being gapless and increasing.
- Approval decisions are accepted only while the approval is `pending` and not past `expires_at`. The decision and the control message to the hub must not leave the database in a half state. Write the decision first, then notify. If notification fails, the hub also checks pending decisions when it reconnects, so a lost message is recovered.
- Rate limit login and register by IP and by email, before any password hashing. The numbers are settings (`rate_limit_*` in `app/config.py`). The limiter is in memory and per process, and it uses the socket address, never `X-Forwarded-For`. Decisions and trade-offs are in [decision 0004](decisions/0004-auth-tokens-and-limits.md).
- The approval `summary` is written by the backend from a template per `action_type`, filled with `params` that are validated against a schema for that action. Workers send only `action_type` and `params`.
- A persona or hub leaving counts as unexpected unless its meeting agent is `stopping` or `removed`, or the meeting is `ended`. The backend sets agents to `stopping` before it asks the hub to stop them, and sets everything to `removed` before it deletes a room.

## 4. LiveKit integration

| Need | How | Notes |
|---|---|---|
| Local server | `livekit-server` in dev mode or from `infra/compose`, with development keys | See [repo and workflow](repo-and-workflow.md). Verify config keys. |
| Human tokens | Backend mints on `join-token` | Identity `u_<user_id>`, room `m_<meeting_id>`. |
| Agent tokens | Backend mints on request from the hub | Identity `agent_<meeting_agent_id>`, attributes from [contracts](contracts.md). |
| Starting the hub | Explicit agent dispatch by agent name `meeting-hub` with the meeting id in the metadata | The worker registers with that name, which turns off automatic dispatch. Dispatch through a token only applies when a room is first created, and agents here join rooms that already exist, so use the dispatch API. The docs do not describe messaging a job after dispatch, so section 8 defines our own channel. See the [dispatch docs](https://docs.livekit.io/agents/server/agent-dispatch/). |
| Webhooks | `POST /webhooks/livekit`, signature checked with the SDK receiver on the raw body | Updates `participant_sessions` and meeting `status`, and detects dead hubs and personas (`participant_left` for an `agent_` or `hub_` identity, `agent_job_ended`). Delivery is not guaranteed, so also reconcile against the room list on a schedule. |
| Ending a room | Room service delete room | Called on meeting end. |

## 5. The hub (agent worker)

### Topology decision

Which option from design doc section 4.1 is used depends on the spike in milestone M4. This guide describes option A, the meeting hub, and says what changes under option B.

### Responsibilities

One hub job runs per live meeting that has at least one active agent.

1. Join the room under the hub identity.
2. For every human audio track, open an STT stream and label results with the human's identity. When a human joins or leaves, open or close their stream. When no active agent has `can_listen`, close all streams.
3. Merge final results into one ordered transcript. Send each final segment to the backend internal API, which assigns `seq`. After the backend returns `seq`, send the real-time `transcript.final` message. Send `transcript.partial` messages as text arrives.
4. For each active persona, hold a room connection under `agent_<meeting_agent_id>` with a token from the backend. Set `app.agent_state` on it.
5. Run the speaking floor (section 6) and the two lanes (section 7).
6. Receive control messages from the backend (section 8), act on them, and report status back. The hub cannot report its own crash. The backend detects that through webhooks and timers.
7. On meeting end the room is deleted and the hub shuts down. The hub does not write summaries. A backend background job builds artifacts from the stored transcript (design doc, section 7.6), so it works without a hub.

### Under option B (one job per persona)

Each persona is its own dispatched job. Each job reads the transcript from a shared source (the backend feed or a LiveKit data topic written by one designated transcriber job). The speaking lock moves to the backend, which grants speaking turns over the internal API. Everything else is the same.

### Addressing

A final transcript segment addresses a persona when it contains the persona's name or an alias at the start of a sentence or after a greeting ("Hey Research agent", "Assistant, can you"). Start with simple normalized matching on the catalog's `name` and `aliases`, and add a small classifier later only if matching is not good enough. The UI can also address an agent directly through a future "ask" action. Agents never answer a segment they spoke themselves.

## 6. Speaking floor

One object per meeting, inside the hub, enforces these rules (Proposed):

- Only one persona speaks at a time. A persona must hold the floor to publish audio.
- At most one reply waits in the queue. Newer requests replace it.
- If any human audio activity starts while a persona speaks, the persona stops, its state becomes `listening`, and the unfinished text is marked as interrupted in the transcript.
- A persona does not start speaking until the human who addressed it has been quiet for a short, configurable time.
- A speaking turn has a maximum length, so a long answer is cut into a short spoken part and the rest posted as text.

Interruption handling and turn detection are features of LiveKit's voice pipeline. Verify what it already does for a single linked participant, and write only the rules for multiple humans and personas yourself.

## 7. Two lanes

### Fast lane

Input: a final segment that addresses a persona. Steps: build a prompt from the persona prompt and the last N minutes of transcript, call the LLM with streaming, and speak the answer while it arrives. Keep tool use out of this lane. If the request needs a tool, hand it to the slow lane and speak a short acknowledgement.

### Slow lane (LangGraph)

Input: a task from a persona or from the router. The graph has these roles: a router that picks the specialist, a Research node (web search tool, no approval needed), a Task node (builds a proposed action and needs approval), an approval node that creates an `approvals` row and pauses, and a reporter that sends the outcome back to the meeting as a short spoken line and a text message. Use a Postgres checkpointer so a paused graph survives a worker restart. Verify the checkpointer package and its setup in the current LangGraph docs.

Rules for the graph:

- A graph run is tied to a meeting and a requesting persona. State stores ids, not secrets.
- Tools that change anything outside the model run only after the backend confirms an `approved` approval.
- Tool output is never sent straight to speech. A reporter node writes the words.
- Every run has a timeout and a maximum number of steps.
- Duplicate tasks are detected by a key built from the meeting, the action type and a hash of the params.

### Where the slow lane runs, and recovery

The graph runs inside the hub process as an async task, one per request, and its state is checkpointed in PostgreSQL after every node. Each run also has a `graph_runs` row, so a new hub can see what was in flight. When the backend sees the hub or a persona leave unexpectedly during a live meeting, it re-dispatches the hub and restarts the lost personas, up to 3 attempts in 5 minutes (see the agent state machine in [contracts](contracts.md)). A new hub starts by reading the pending `graph_runs` for its meeting and the decisions it missed (`pending-commands`), and resumes each from its checkpoint. The backend moves approvals to `expired` itself when `expires_at` passes or the meeting ends. If the hub is alive, it resumes the graph on its "not approved" branch. If it is not, the run is cancelled when the meeting ends and nothing executes.

### The agent catalog and delegation (Proposed, to confirm)

| Persona (`key`) | Aliases (examples) | Tools | Needs approval for |
|---|---|---|---|
| Meeting Assistant (`meeting_assistant`) | assistant, meeting assistant | `delegate`, summary on request | none |
| Research agent (`research_agent`) | research, researcher | `web_search`, `delegate` | none |
| Task agent (`task_agent`) | tasks, task agent | `create_task`, `delegate` | `create_task` |

Every persona's fast-lane call includes a `delegate(task, target)` tool. If the model calls it, the request goes to the slow lane, and the router picks the target persona. If the target persona is in the room, it works and speaks the result. If it is not, the delegating persona says so and the host is invited to add it. Delegation never starts a persona by itself.

### Custom agents, tools and memory (Proposed, to confirm)

The catalog above is the seed data. Custom agents, tools, MCP and memory are designed in the [design doc, section 4.4](superpowers/specs/2026-12-22-ai-meeting-platform-design.md), and built in M10 and M11. What this guide needs to carry is the rules that touch the hub and the internal channel.

- The hub reads each persona's behavior from `meeting_agents.config_snapshot`, copied from the definition when the persona starts. It never branches on `key`. `persona.start` carries ids only, because control messages are limited to 15 KiB, and the hub fetches the snapshot through `GET /internal/v1/meetings/{id}/config`.
- Built-in agents are configurable per user. The snapshot for a built-in persona is its base definition plus the adding host's rows in `user_agent_settings`. Core tools cannot be removed, and the hub sees only the snapshot.
- One tool registry in backend code and config covers built-in and MCP tools. Each entry has a key, a parameter schema, a timeout and a risk of `read` or `write`. Config sets the risk. A `write` tool always needs an approval, and it cannot be granted without a summary template.
- Tools run in the backend, including the MCP client. The hub calls `POST /internal/v1/meeting-agents/{id}/tools/{tool_key}/invoke`. The backend checks that the meeting is live, the agent is active, the tool is in the snapshot and enabled, and its risk is `read`. A `write` tool goes through `approvals` and `execute`. The invoke result is size-capped and marked as untrusted data in the prompt.
- The slow lane is one generic executor: load the snapshot, run an LLM tool loop over that agent's grants (at most 6 steps and 45 seconds, not counting approval waits), pause on a write, then report. It replaces the fixed Research and Task nodes. Keep scripted tests for the two built-ins, because a generic loop is less predictable than fixed nodes.
- The fast lane still has only `delegate`. A persona that needs a tool says a short acknowledgement and hands over. Memory notes are already in its prompt, so recall costs no round trip.
- MCP servers come from an allowlist file in deployment config. HTTP only, no redirects, 10 second timeout, one retry for reads and none for writes, three failures mark a server unavailable for a minute, and a changed schema hash disables a tool until reviewed. A write that times out after it started ends as `execution_failed` with `result_code: outcome_unknown`. Verify the current MCP transports and SDK before building.
- Memory is written only by a backend job that runs when an agent is removed or the meeting ends. It reads human speech and executed approvals in the agent's active window (`start_seq` to `end_seq`), never the agent's own speech or raw tool output. The job checks `data_deleted_at` in its insert transaction. Notes load into the prompt at persona start, newest 50, as data.
- Deleting a meeting's data also deletes the notes it produced, and clears LangGraph checkpoints, tool results and approval parameters for that meeting.
- The hub's LangGraph checkpointer connects with its own database role that cannot read or write application tables. The backend is the authority on approvals, so a faulty worker must not be able to edit them.
- Voice ids are ours (such as `warm_1`) and map to provider voices in `common/providers`. A missing mapping falls back to the default voice. Preview clips are static files made by a script.

## 8. Internal channel between backend and workers

Workers talk to the backend over HTTP on an internal path, and the backend talks to the hub through control messages. Neither is part of the public contract with Android.

### Worker to backend: `/internal/v1/...`

Authentication is a shared service token in a header, from the environment, and these routes are not exposed publicly (Proposed). The shapes below are the plan, to be turned into an OpenAPI section for internal routes.

| Method and path | Purpose |
|---|---|
| `GET /internal/v1/meetings/{id}/config` | Active agents, definitions, limits, human participants |
| `POST /internal/v1/meetings/{id}/transcript-segments` | Append a final segment. The body carries a `segment_key` that the hub generates, and a repeat with the same key returns the existing `seq`, so a retry never duplicates a line. |
| `POST /internal/v1/meeting-agents/{id}/status` | Report `starting`, `active`, `failed`, `removed` with an error |
| `POST /internal/v1/meeting-agents/{id}/token` | Mint a LiveKit token for that persona |
| `POST /internal/v1/meetings/{id}/approvals` | Propose an action with `action_type` and `params`. For a tool call, `action_type` is the tool key and the backend stores it as `tool_key`. The backend validates `params`, writes the `summary` from its template and sets `expires_at`. |
| `POST /internal/v1/meeting-agents/{id}/tools/{tool_key}/invoke` | Run a `read` tool for a persona. Rejected for `write` tools, which go through approvals. Added in M9 for built-ins and M11 for MCP. |
| `POST /internal/v1/approvals/{id}/execute` | The backend checks the approval is `approved` and not expired, performs the action itself (for `create_task`, it inserts the `tasks` row in one transaction; for a remote MCP write it records `execution_started_at`, calls once and stores the result, because a remote call cannot join a transaction), and sets `executed` or `execution_failed`. Workers never perform approval-gated actions on their own. |
| `GET /internal/v1/meetings/{id}/pending-commands` | Fallback for recovering lost control messages |

### Backend to hub: control messages

The backend needs to reach a running hub to add or remove a persona and to tell it an approval was decided. The plan is to use LiveKit's server-side send-data call addressed to the hub identity, with a topic such as `ctrl`. Server-sent data arrives with no human sender identity, which helps the hub know a message did not come from a client. The server call is `RoomService.SendData` with room, data, a reliable kind, destination identities and a topic, and it needs a token with the admin grant. Reliable payloads are limited to 15 KiB. The docs do not say what sender the receiving side sees for server-sent data, so test that in M5 before relying on it as proof that a message came from the backend. If it does not work, the hub polls `pending-commands` every two seconds instead. Choose in M5 and record the decision here.

Control message types: `persona.start`, `persona.stop`, `approval.resolved`, `meeting.end`.

## 9. Providers and costs

Provider choice is open (design doc, decision 5). Criteria when choosing:

- STT: streaming, a LiveKit plugin or simple adapter, good latency, clear pricing or a free tier. Keep a local option such as an open model for development with no cost.
- LLM: streaming, tool calling, a free or small tier for development, and a way to cap spend. Check the current provider docs before naming a model or price. If Anthropic models are used, follow the current Claude API docs.
- TTS: streaming, natural enough for a demo, different voices per persona, and a LiveKit plugin or simple adapter.
- Search tool: a free-tier search API.

Wrap every provider in an adapter in `common/providers/` so the hub does not import a provider SDK directly. That keeps swapping cheap and lets tests use fakes. Put API keys in the environment of each process that calls a provider. The backend's artifact job calls the LLM too, so the adapters live in a shared package, `common/providers`, in the `uv` workspace and are imported by both `backend/` and `agents/`. The LiveKit secret does not go in that package. Log token counts and audio seconds per meeting so costs are visible (starting in M6).

LiveKit Cloud only features are not used. Enhanced noise cancellation is Cloud only, so rely on the phone's built-in processing. LiveKit Inference may need Cloud too, so use direct provider plugins. Verify.

## 10. Persistence and migrations

The tables are in the design doc, section 8. Rules:

- Every schema change is an Alembic migration with an upgrade that works on an existing database.
- Migrations run in CI against a clean Postgres and against the previous version.
- Test data comes from factories, not from fixtures shared across tests.
- The LangGraph checkpointer creates its own tables. Run its setup as part of the same migration process.
- Artifact generation runs as a backend background job that reads the transcript from PostgreSQL. A simple in-process task runner is enough at this scale. Status is stored in `meetings.artifact_status` (`none`, `generating`, `ready`, `failed`). A run that errors, or takes longer than 5 minutes, sets `failed`, and the host can retry through `POST /meetings/{id}/artifacts/generate`. After a restart, any meeting still `generating` is re-triggered.
- A scheduled cleanup task deletes transcripts and artifacts older than the retention period (30 days after the meeting ends, Proposed).

## 11. Observability

- Request id on every request, copied into logs and the error body.
- Structured logs with meeting id and agent id where relevant.
- `/health` and `/ready`.
- Per-meeting counters: STT seconds, LLM tokens, TTS characters, answer latency.
- A simple latency number for the demo: time from the end of a human sentence to the first agent audio.

## 12. Testing

| Level | What | Tools (Proposed) |
|---|---|---|
| Unit | State machines, speaking floor, addressing, auth helpers, permission checks | pytest |
| API | Each route with an authenticated client and a real test database. The fixtures create and migrate `quorum_test` in the compose Postgres, so `docker compose up -d` comes first. | pytest, httpx AsyncClient, Postgres from compose |
| Contract | Responses validate against `openapi.yaml`, and every file in `contracts/examples/` validates | pytest, a JSON schema validator |
| Agent logic | Hub with fake STT, LLM, TTS and a fake room object: addressing, interruption, queueing, approval pause and resume | pytest |
| Integration | Real local LiveKit: a hub joins, a scripted participant publishes audio, a transcript segment appears | pytest, marked slow, run in CI nightly or on demand |
| Failure | Kill a worker mid-meeting, delay an LLM, fail TTS, and check the behavior in the design doc, section 11 | pytest and manual |

## 13. Working before Android exists

- Use the interactive docs FastAPI generates and a small script collection to call every endpoint.
- Use LiveKit's CLI or a script as a second participant to publish audio into a room, so the hub can be tested with no phone.
- Use the examples in `contracts/examples/` as fixtures, so your responses match what Android will decode.
- Provide a scripted "fake client" that prints incoming real-time messages, so you can see what Android would see.

## 14. Backend-owned deliverables by milestone

The full table is in the [roadmap](roadmap.md). The portfolio value on this side is a well-structured FastAPI service with proper auth and migrations, a LiveKit integration that handles tokens, dispatch and webhooks correctly, a real-time agent system with a speaking floor, an orchestrator that can pause for human approval and resume, and tests that cover failure behavior.
