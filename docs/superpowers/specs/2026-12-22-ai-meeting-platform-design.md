# AI meeting platform: design

Status: draft for review. Nothing here has been built. Date: 2026-12-22.

This is the architecture and design reference for two developers, one on Android and one on the backend and agents. It builds on `claude_handoff_ai_meeting_platform.md` in the repo root, which stays the record of the original vision. Where this document disagrees with the handoff, the table in section 14 says why.

How to read the labels used in this document:

| Label | Meaning |
|---|---|
| Agreed | Decided in the handoff or in conversation with the project owner. |
| Proposed | A call made while drafting. Open to change in review. |
| Verify | A claim about a library or platform that must be checked against official docs before building on it. |

Related documents: [contracts](../../contracts.md), [Android guide](../../android-guide.md), [backend guide](../../backend-guide.md), [repo and workflow](../../repo-and-workflow.md), [roadmap](../../roadmap.md).

## 1. Intent

This is a portfolio project for two developers. One owns the Android app and the other owns the backend and the AI workers. Each of them should finish with a project that stands on its own as strong work in their field. It is not meant to be launched as a product, so every decision favors depth, clear boundaries and a demo that works over scale and feature count.

The product is an Android video meeting app in the style of Google Meet where a user can invite AI agents into a live meeting. Agents join as visible participants, listen to the humans, answer when addressed, hand work to each other, and ask a human for approval before they take any consequential action.

## 2. Goals, non-goals and anti-goals

Goals:

- Two or more Android phones hold a reliable audio and video call through a self-hosted LiveKit server.
- A user can add and remove AI agents during a live call, and the agents appear in the participant list with a clear AI label and live state.
- Agents produce a live transcript with speaker names, answer spoken questions aloud when addressed, and leave a summary with decisions and action items.
- At least two specialist agents cooperate through an orchestrator, with a human approval step before one of them acts.
- A user can create their own agent (what it does, its voice, the tools it may use, whether it keeps memory), add it to a call they host, and find that it remembers earlier meetings. See section 4.4. This arrives after the first agents work, in M10 and M11.
- The work splits fairly. Each person has hard problems in every stretch of the roadmap, not only in some of them.
- The whole system runs locally from `docker compose up` (LiveKit, PostgreSQL, and the backend through a compose profile, so the Android developer does not need Python installed) plus the agent processes, and can move to a small VPS later.

Non-goals for the first release (all Proposed unless noted):

- iOS, Kotlin Multiplatform, web client (Agreed).
- Recording of audio or video. Only text transcripts are stored.
- Screen sharing.
- Agents that speak without being addressed.
- Calendar integration, third-party task trackers, payments, organizations or teams.
- Sharing a custom agent with other users, a public agent library (planned for later, see section 4.5), typing an MCP server URL into the app, and per-user MCP credentials (see section 4.4).
- Supporting more than a handful of concurrent rooms.
- Pixel-perfect parity with Meet or Zoom.

Anti-goals, meaning outcomes that make the project a failure even if it technically works:

- An agent talks over a human, or two agents talk at once.
- An agent listens or transcribes without a visible indicator.
- An agent performs an external action without a human approving it.
- The call breaks when the backend or an agent crashes.
- The Android app holds a LiveKit API secret or any privileged credential.
- An agent keeps notes after a meeting without everyone in it being told, or the owner cannot see, correct and delete every note.
- A custom agent or a tool server it uses acts outside Quorum without a human approving it.
- The two halves can only be tested together, so one person is blocked waiting for the other.

## 3. Constraints

- Android only, Kotlin, Jetpack Compose, Clean Architecture with MVVM, Hilt, Room (Agreed).
- LiveKit SFU for every call, including 1-to-1, self-hosted. LiveKit Cloud is ruled out for now (Agreed).
- FastAPI and PostgreSQL for the application backend, LiveKit Agents for real-time AI participants, LangGraph for orchestration (Agreed).
- Docker Compose for local infrastructure, VPS later (Agreed).
- Development machines run Windows. Docker Desktop on Windows has UDP networking quirks, which the [repo and workflow guide](../../repo-and-workflow.md) covers.
- Cost should stay near zero until a demo needs hosting. AI provider choices must have a free or very cheap tier, or a local option.
- Self-hosting rules out LiveKit Cloud features. Enhanced noise cancellation is Cloud only. LiveKit Inference (hosted STT, LLM and TTS billed through LiveKit) may also need Cloud, so plan on provider plugins with our own API keys. Verify.

## 4. Approaches considered

### 4.1 How agents are hosted (decision pending, spike required)

The question is how several distinct AI participants in one room share one transcript without each running a full speech pipeline.

What the docs establish: a LiveKit voice session links to one participant at a time by default, normally the first human to join, and the docs describe `set_participant()` for switching the link. For several humans, LiveKit's own example creates one session per remote participant, each with its own speech-to-text stream, and tags the transcript with that participant's identity. That also gives speaker attribution without needing diarization. LiveKit's own multi-user transcriber example makes exactly one room connection per job and scopes each session with `RoomOptions(participant_identity=...)`. Nothing in the pages opened while drafting shows one process holding several participant identities in a room, so that is unproven. Verify.

| Option | How it works | Trade-offs |
|---|---|---|
| A. Meeting hub (recommended, pending the spike) | One dispatched job per meeting. The hub owns one STT stream per human track, merges them into one transcript, runs the orchestrator and a single speaking lock. For each persona it opens a publish-only `rtc.Room` connection under a token minted by our backend, so each persona is a distinct participant with its own voice. | Matches the product vision and the shared-context rule. Gives one place to prevent talk-over. Depends on being able to hold several room connections in one process, which must be proven. |
| B. One job per persona | The backend dispatches one job per added agent. Each runs its own session. A shared transcript is read from the backend, not recomputed. | Closest to how LiveKit Agents is usually used, so lowest technical risk. Every persona needs the transcript feed and a way to coordinate speaking, which pushes the speaking lock into the backend and adds latency and moving parts. One designated transcriber job keeps the `hub_` identity and sends every real-time transcript message, so the Android contract does not change. |
| C. One AI participant that switches personas | A single "AI Assistant" participant. Personas are modes, not participants. | Simplest. Loses distinct participants, which is a core part of the handoff's vision. Keep only as an emergency fallback. |

Plan: run a time-boxed spike in milestone M4 (see the [roadmap](../../roadmap.md)). If one process can hold N room connections, publish audio on each, and receive human audio on the hub, go with A. If not, fall back to B and move the speaking lock to the backend. Neither choice changes the Android app or the REST and real-time contracts, because the contracts describe participants and messages, not how workers are arranged. Under option B this holds only if one transcriber job keeps the `hub_` identity and sends every real-time message.

### 4.2 Where LangGraph sits

LangGraph can run as the LLM inside a voice session through LiveKit's LangChain `LLMAdapter`. That fits a single voice agent. It fits poorly here, because our room has several humans and several personas, and a reported adapter behavior streams tool output to speech unless filtered. Voice turns are also latency-sensitive, and graph steps add delay. Verify.

| Option | How it works | Trade-offs |
|---|---|---|
| A. Two lanes (recommended) | Fast lane: a final transcript segment that addresses a persona by name goes straight to that persona's LLM call with the recent transcript, and the reply is spoken. Slow lane: anything that needs tools, delegation or approval is handed to LangGraph, which runs asynchronously, posts results as text and short spoken updates, and pauses at approval nodes using a persistent Postgres checkpointer. | Voice stays quick. LangGraph is used where it earns its place: multi-step work, delegation and human-in-the-loop pauses. Two code paths to maintain. |
| B. LangGraph for every turn | Every addressed turn runs through the graph. | One path, but slower first word, and harder to stop the graph from speaking tool output. |
| C. No LangGraph | Hand-written router. | Smallest, but drops an agreed technology and the best demonstration of the orchestrator. |

What decides the lane, and what delegation means (Proposed, to confirm). The first catalog has three personas, and each is a participant that the host adds: Meeting Assistant, Research agent and Task agent. Anyone can address any persona by name. Every persona's fast-lane LLM call has one extra tool, `delegate`, so the model decides when a request needs tools and the slow lane. When the Meeting Assistant delegates, the specialist does the work and speaks the result if it is in the room. If it is not in the room, the Assistant says so and suggests that the host add it. Delegation never starts a persona by itself. That keeps the limit of 3 agents per room meaningful and keeps consent under the host's control.

### 4.3 Repo and collaboration

Agreed: one monorepo with a generated API contract. Details are in [repo and workflow](../../repo-and-workflow.md).

### 4.4 Custom agents, tools, MCP and memory (Proposed, to confirm)

The three built-in personas are the first rows of a catalog, not the whole feature. A user can create an agent such as a "Travel Planner" for a Goa trip, add it to a call they host, talk to it, and expect it to remember the trip next week. This section is the design for that. It was added after the first drafts, so the milestones that build it come after M9 (see the [roadmap](../../roadmap.md)).

Decisions, each with its main trade-off:

| Topic | Decision | Trade-off |
|---|---|---|
| Ownership | Built-in agents are seed rows with no owner, and any host can add them. A custom agent is private to its owner, and only the owner can add it, and only to a meeting they host. The owner is then the one person who approves its actions, owns its memory and can delete its data. | No sharing. Nobody can use another person's credentials or memory by accident. |
| One code path | Built-in and custom agents are the same kind of row. When a persona starts, the backend copies the agent's configuration into `meeting_agents.config_snapshot`, and the hub reads behavior only from that snapshot. The hub never branches on `key`. | Edits to an agent apply the next time it is added to a meeting. In exchange, recovery after a hub crash is consistent and old transcripts keep the names they had. |
| Prompt | The owner's instructions sit inside a platform preamble the owner cannot edit: it says the agent is an AI, speaks only when addressed, and treats tool output and memory as data, never as instructions. | An owner cannot make an agent claim to be human or ignore approvals. |
| Limits | 10 agents per user, 4,000 characters of instructions, 5 aliases, 8 tools per agent. The 3 agents per room limit stays. Built-in names are reserved. A name that clashes with an agent already in the room returns `409 agent_name_conflict`. | Small numbers, easy to raise. |
| Tool registry | One registry in backend code and config covers built-in and MCP tools. Each tool has a key, a parameter schema, a timeout and a risk: `read` or `write`. Our config sets the risk, never the tool server's own labels. Every `write` tool needs an approval, and neither the owner nor the model can turn that off. A write tool needs a backend summary template before it can be granted, so the approval text is still written by the backend and never by the agent. | A tool that is read in spirit but mislabeled in config would run without approval, so risk is reviewed in a pull request. |
| Where tools run | In the backend. The hub calls an internal invoke route, and the backend checks that the meeting is live, the agent is active, the tool is in the snapshot and still enabled, and the risk is `read`. Writes go only through approve, then execute. Tool results are size-capped, passed to the model as marked untrusted data, and never spoken directly. The reporter step writes the words. | If the backend is down, tools stop. The call continues. |
| MCP | The MCP client runs in the backend process. HTTP transport only, to compose services or fixed remote URLs, with no child processes. Servers come from an allowlist in deployment config that names each server, its URL, its permitted tools, their risk and summary templates. Users pick from that list and never type a URL, which removes server-side request forgery from user input. Redirects are refused. Tool lists are discovered at startup and every 10 minutes, and a tool whose schema hash differs from the reviewed one is disabled. Verify the current MCP transports and SDK before building. | Adding a server is a pull request. In exchange, there is no way for a user to point the backend at an internal address. |
| MCP credentials | Version one supports servers that need none, or one deployment key from the environment. Per-user credentials are deferred. When added, they are stored encrypted in the backend and never reach Android or the hub. | A calendar-style server that needs a user's login waits. |
| MCP failure | 10 second timeout, one retry for reads, none for writes. After 3 failures the server is marked unavailable for a minute. The agent says it could not reach the tool and nothing else is affected. A write whose outcome is unknown (timeout or crash after the call started) becomes `execution_failed` with `result_code: outcome_unknown`, and the card tells the host to check before retrying. | A remote write cannot be made a single transaction, so the app says so honestly. |
| Lanes | The fast lane keeps its one tool, `delegate`, which may target the agent itself. Memory is already in the prompt, so recalling a note costs no round trip. If a tool is needed, the agent speaks a short acknowledgement inside the 2 second target and the slow lane takes over, with a limit of 6 steps and 45 seconds not counting approval waits. One generic executor replaces the fixed Research and Task nodes: load the snapshot, run an LLM tool loop over that agent's grants, pause for approval on a write, then report. The Research agent and Task agent become seed rows with `web_search` and `create_task`. | Less predictable than fixed nodes, so keep scripted tests for both built-ins. |
| Voice | The backend exposes our own voice ids (such as `warm_1`), mapped to provider voices in `common/providers`. Previews are static clips generated once per voice by a script, so a tap costs nothing. A missing mapping falls back to the default voice. | A short curated list, and no voice cloning. |

Memory:

- Scope is per agent. A note is up to 300 characters with a kind (`decision`, `preference`, `open_question` or `done`), the meeting it came from, and a link to the note it replaced. The newest 50 active notes are loaded into the prompt when the persona starts. That fits a prompt, so there is no vector search or full text search in the first version. Older notes drop out of recall until someone needs search.
- A backend job is the only writer. It runs when the agent is removed or the meeting ends, over the transcript segments from that agent's active period. It reads human speech and executed approvals, never the agent's own speech or raw tool output. "Remember that the budget is 60,000" works because the job sees the sentence. An agent's suggestion is remembered only if a human confirms it aloud. New notes supersede old ones and never merge, so deleting stays exact. When the owner forgets a note that replaced an older one, the older note stays inactive and does not come back. Only a host deleting the meeting's data reactivates it.
- The owner can view, edit, forget one note or forget all. Each note keeps its source meeting, even after an edit.
- When the host deletes a meeting's data, the notes that came from that meeting are deleted too, and a note it had superseded becomes active again. The job rechecks `data_deleted_at` in the same transaction as its insert. The deletion must also clear LangGraph checkpoints, tool results and approval parameters for that meeting, which the earlier drafts did not cover.
- The 30 day retention removes transcripts. Notes stay until the owner or the host deletes them, because the feature cannot work otherwise. This is a change to the retention rule and needs the project owner's agreement.
- Other people in the call must know. The join notice and the in-call dialog say that an agent "keeps notes after this meeting". Adding an agent to a call with different people can reveal earlier notes, so the host gets a warning and a per-meeting `use_memory` switch that stops both reading and writing.
- Other participants cannot see or delete notes that mention them. Only the owner and, through deleting a meeting's data, the host can. This is a known gap and needs the project owner's agreement.
- A person can say a false "decision" out loud and the job may store it. Notes are loaded as data, show their source meeting, can be edited and forgotten, and cannot grant tools or approve anything.

What this changes elsewhere: `agent_definitions` and `meeting_agents` gain columns, and `agent_tool_grants` and `agent_memories` are new (section 8). The contract gains agent CRUD, tool, MCP server, voice and memory routes, and `capabilities` shrinks to `listen` and `speak` (see [contracts](../../contracts.md)). The LangGraph checkpointer gets its own database role with no access to application tables, because the backend, not the worker, is the authority on approvals.

### 4.5 Future: an agent library (Proposed, not in the first release)

Later, an owner whose agent works well can publish it to a library, and other users can add it to their own catalog and use it in their meetings. This is a plan only. It is written down now so that the custom agent work in 4.4 does not need rework, and nothing in it is built before M13.

Calls made so far, each Proposed:

- Publishing creates a listing with a version. A version is a frozen copy of the name, description, instructions, voice and tool keys. Memory notes are never published, and neither is anything that belongs to the owner's account.
- Adding a listing to your catalog makes your own copy that points at the listing version. Your copy starts with empty memory, and your host approves its actions. The rule from 4.4 that only the owner adds an agent to a meeting becomes: only whoever has it in their catalog, and only as host.
- Instructions are readable on the listing, so people know what they are adding. The owner is warned before publishing. The platform preamble and the approval rule still wrap every agent and cannot be edited by a listing.
- A listing may only use tools the deployment already offers: built-ins and servers on the MCP allowlist. The listing page shows each tool with its risk label before anyone adds the agent.
- A new version never reaches installed copies by itself, because a changed prompt or tool list changes behavior. The user sees what changed and chooses to update.
- Listings are reviewed by the project owners before they appear, and anyone can report one. Unpublishing hides a listing and stops new installs. Copies already in a catalog keep working at their last version, with a notice.
- Open questions for later: ratings and usage counts, whether listings can be paid, whether a team can have a shared catalog, and how to treat an agent whose owner deletes their account.

What 4.4 should already do so this is cheap: `agent_definitions` carries a `visibility` column that starts as `private`, a custom agent's configuration is always a snapshot copied into `meeting_agents`, and tool grants refer to registry keys, never to server addresses.

## 5. System overview

The system diagram, the parts and where they run, ports, deployment views and the secrets table are in [system architecture](../../architecture/system.md). This section keeps the rules.

Three planes, kept separate on purpose:

| Plane | Components | Rule |
|---|---|---|
| Media | LiveKit server, Android SDK, worker room connections | Carries audio, video and small real-time notifications. Never carries authority. |
| Application | FastAPI, PostgreSQL | Owns identity, meetings, permissions, history and every decision that must survive a crash. |
| AI | Agent workers, AI providers | Does the listening, thinking and speaking. Reports results to the application plane. Never trusted by clients. |

Responsibilities are as listed in the handoff, with the changes in section 14.

### Source of truth rules

These rules decide most disputes between the two sides, so they live here once.

1. PostgreSQL is the record. Transcript segments, approvals, agent status and artifacts are stored by the backend. LiveKit data messages and participant attributes are notifications and live state only. LiveKit does not persist text streams, and a late joiner would miss them otherwise.
2. A client that joins or reconnects must rebuild its view from REST (transcript since the last sequence number, pending approvals, active agents) and from current participant attributes. It must not depend on having seen earlier real-time messages.
3. Anything with consequences goes through authenticated REST. Approval decisions are `POST` requests, never data messages.
4. Clients trust a real-time message only if its sender identity belongs to an agent participant. Agent identities are chosen by the backend and embedded in tokens, so a human cannot claim one. See identity naming in [contracts](../../contracts.md).
5. Secrets stay on the backend and workers. The Android app holds a short-lived LiveKit token and a user access token, nothing else.

## 6. Components

| Component | Owner | Responsibility | Not responsible for |
|---|---|---|---|
| Android app | Android dev | UI, call lifecycle, LiveKit client, audio routing, foreground service, local cache, agent and artifact UI | Business rules, secrets, deciding who may do what |
| FastAPI backend | Backend dev | Auth, meetings, membership, token minting, agent catalog and lifecycle, approvals, transcripts, artifacts, webhooks, internal API for workers | Speech, LLM calls, anything in the media path |
| Agent workers | Backend dev | Join rooms, STT per human track, orchestrator, personas, TTS publishing, tool calls, reporting to the backend | Authority over permissions, user accounts |
| LiveKit server | Infra, both | SFU, rooms, tracks, data, webhooks | Application state |
| PostgreSQL | Backend dev | Persistence and LangGraph checkpoints | Real-time state |
| `contracts/` | Both | OpenAPI file, real-time message schemas, examples | Implementation |

## 7. Flows

Participants in the diagrams: App is the Android app, API is the FastAPI backend, LK is the LiveKit server, Hub is the meeting hub worker, DB is PostgreSQL.

### 7.1 Join a meeting

```mermaid
sequenceDiagram
    participant App
    participant API
    participant LK
    App->>API: POST /meetings/join {join_code}
    API-->>App: meeting, membership
    App->>API: POST /meetings/{id}/join-token
    API-->>App: livekit_url, token, ai_notice
    App->>App: show AI notice if agents are listening
    App->>LK: connect(url, token)
    LK-->>API: webhook participant_joined
    API->>API: mark meeting live, record session
    App->>API: GET agents, transcript, approvals (catch-up)
```

### 7.2 Add an agent to a live meeting

```mermaid
sequenceDiagram
    participant App
    participant API
    participant LK
    participant Hub
    App->>API: POST /meetings/{id}/agents {agent_id}
    API->>API: check host, create meeting_agent (requested)
    API->>LK: create dispatch (agent name, meeting id) if no hub yet
    LK->>Hub: job starts, hub joins the room
    API->>Hub: control message: start persona (config, token)
    Hub->>LK: persona connects as agent_<id>
    Hub->>API: status = active
    LK-->>App: participant connected, attributes
    App->>API: GET agents (confirms state)
```

The backend owns the failure timer, because a dead hub cannot report its own death. It starts a 20 second timer when it moves the agent to `starting` and marks the agent `failed` if the hub has not reported `active`. It also marks agents `failed` when LiveKit webhooks show that a persona or the hub left unexpectedly. The app does not wait for a real-time message about this: it polls `GET /meetings/{id}/agents` every 3 seconds while any agent is `requested` or `starting`, and refetches it whenever an agent participant disconnects (see [contracts](../../contracts.md)). These timings are Proposed.

### 7.3 A spoken question to an agent (fast lane)

```mermaid
sequenceDiagram
    participant Human as Human on phone
    participant Hub
    participant API
    participant App
    Human->>Hub: speech on their audio track
    Hub->>Hub: STT for that track, final segment
    Hub->>API: append transcript segment (speaker = human)
    Hub->>App: transcript message (partial and final)
    Hub->>Hub: segment names a persona, take the speaking lock
    Hub->>Hub: LLM reply with recent transcript
    Hub->>Human: persona publishes TTS audio, state = speaking
    Hub->>API: append transcript segment (speaker = agent)
    Human-->>Hub: starts talking over the reply
    Hub->>Hub: stop TTS, release lock, state = listening
```

### 7.4 Delegated work with an approval (slow lane)

```mermaid
sequenceDiagram
    participant Hub
    participant Graph as LangGraph
    participant API
    participant App
    Hub->>Graph: task from persona (for example, create an action item)
    Graph->>Graph: route to Task agent, build proposed action
    Graph->>API: create approval (pending)
    Hub-->>App: approval.requested (a hint, sent only if the hub is alive)
    App->>API: GET approvals pending (on the hint or the 5 second poll), show card
    App->>API: POST /approvals/{id}/decision
    API->>API: store decision
    API->>Hub: control message: approval resolved
    Hub->>Graph: resume from checkpoint
    Graph->>API: execute action, store result
    Hub->>Hub: persona reports outcome in the meeting
```

The graph runs inside the hub process as an async task, and its state is checkpointed in PostgreSQL after every node. The backend, not the hub, owns approval deadlines: it moves an approval to `expired` when `expires_at` passes or the meeting ends. If the hub dies while an approval is open, the decision is still stored. The backend brings the hub back (section 11), and the new hub reads its `graph_runs` and any decisions it missed, then resumes from the checkpoint. If the meeting ended first, the run is cancelled and nothing executes. The app never relies on a message to learn that an approval changed. It polls pending approvals every 5 seconds during a live meeting, treats a card whose `expires_at` has passed as expired, and refreshes the task list whenever an approval it was showing leaves `pending`. Hub messages are hints that make this faster. The `summary` on the card is written by the backend from a fixed template for the action type, not by the agent.

### 7.5 Reconnect

The LiveKit SDK handles transport reconnection. The app shows a reconnecting state, and when the connection returns it repeats the catch-up requests from 7.1: transcript since the last sequence number, pending approvals and agents. If the app was killed, it rejoins through 7.1 again with a fresh token.

### 7.6 End of meeting

The host calls `POST /meetings/{id}/end`. The backend marks the meeting ended, removes the room through the LiveKit server API (which disconnects the hub and every persona), and starts a background job that builds the summary, decisions and action items from the transcript stored in PostgreSQL. The job needs no hub and no live room, so it works even if the last agent was removed earlier. While it runs, `GET /meetings/{id}/artifacts` reports `generating`. If the room has no human participants for 10 minutes the backend ends it automatically (Proposed). Connected personas do not count as occupants, so a room of idle agents still ends. Pending approvals expire when the meeting ends. The app learns the meeting ended from LiveKit disconnecting it, followed by `GET /meetings/{id}`. The backend sets every meeting agent that is not yet `removed` to `removed` itself before it deletes the room, so a deleted room does not read as a crash. If LiveKit closes a room early (`room_finished` for a meeting that is not ended), the backend also sets the agents to `removed` and leaves the meeting status alone. A human who rejoins gets a fresh room with no agents, and the host adds them again. Set LiveKit's empty-room timeout well above our 10 minutes so that our rule decides. Artifact progress is stored on the meeting (`artifact_status`). The host can retry a failed run, or ask for one on a live meeting from the transcript so far.

## 8. Data model

PostgreSQL, accessed through SQLAlchemy 2 (async) with Alembic migrations. Column lists are the minimum. All ids are UUIDs and all timestamps are UTC.

| Table | Key columns | Notes |
|---|---|---|
| `users` | id, email (unique), password_hash, display_name, created_at | Argon2 hashing. |
| `refresh_tokens` | id, user_id, token_hash, expires_at, revoked_at | Rotating, one use. |
| `meetings` | id, host_id, title, join_code (unique), status, livekit_room, transcript_seq, artifact_status, data_deleted_at, created_at, updated_at, started_at, ended_at | `status` is `created`, `live` or `ended`. `transcript_seq` is the counter used to give each segment its sequence number inside one transaction. `artifact_status` is `none`, `generating`, `ready` or `failed`. `data_deleted_at` is set when the host deletes the meeting's data or retention removes it. |
| `meeting_members` | meeting_id, user_id, role | Role is `host` or `member`. Joining with a code creates a member row. |
| `participant_sessions` | id, meeting_id, user_id, joined_at, left_at | Filled from LiveKit webhooks. |
| `agent_definitions` | id, key, owner_id, visibility, name, aliases, description, instructions, voice_id, capabilities, memory_enabled, enabled, deleted_at | The catalog. Built-ins have a null `owner_id`. `visibility` starts as `private` and only changes with the library in M13 (section 4.5). `key` is null for custom agents. Delete is soft, and returns `409 agent_in_use` while the agent is in a meeting. Tool grants live in `agent_tool_grants` (see 4.4). |
| `agent_tool_grants` | agent_definition_id, tool_key | Which registry tools an agent may use. Whether a tool needs approval comes from the registry risk, not from this table. |
| `agent_memories` | id, agent_definition_id, source_meeting_id, kind, text, supersedes_id, edited_at, created_at | Short notes. See 4.4 for who writes them and how deletion cascades. |
| `meeting_agents` | id, meeting_id, agent_definition_id, added_by, name, config_snapshot, use_memory, start_seq, end_seq, memory_status, status, livekit_identity, can_listen, can_speak, error, created_at, removed_at | One active row per definition per meeting. Status values are in [contracts](../../contracts.md). |
| `transcript_segments` | id, meeting_id, seq, segment_key, speaker_kind, speaker_id, text, links, interrupted, started_at_ms, ended_at_ms, created_at | Unique on (meeting_id, seq) and on (meeting_id, segment_key), so a retried append returns the existing row. `speaker_id` is the user id for a human and the `meeting_agents` id for an agent, never a LiveKit identity. Final segments only. Partial text is real-time only. |
| `artifacts` | id, meeting_id, kind, content, created_by_agent, created_at | Kind is `summary`, `decision` or `action_item`. |
| `approvals` | id, meeting_id, requested_by_agent, action_type, tool_key, params, status, decided_by, decided_at, expires_at, execution_started_at, result_code, result | State machine in [contracts](../../contracts.md). |
| `tasks` | id, meeting_id, title, assignee_user_id, due_date, status, source_approval_id | Our own table, so the Task agent needs no external tracker (Proposed). An `action_item` artifact is text produced by the summary at meeting end. A `tasks` row is created only when an approval for `create_task` is executed, and links back through `source_approval_id`. The two stay separate in the first release. |
| `graph_runs` | id, meeting_id, requested_by_agent, status, approval_id, created_at | Status is `running`, `waiting_approval`, `done` or `cancelled`. Lets a new hub find work to resume. |
| LangGraph checkpoint tables | managed by the checkpointer | Lets approvals pause and resume across restarts. |

Retention (Proposed): transcripts and artifacts are kept 30 days after the meeting ends, and the host can delete a meeting's data earlier. No audio or video is stored. Agent memory notes are the one exception: they outlive the transcript they came from, until the owner or the host deletes them (section 4.4, to confirm).

## 9. Permissions

| Action | Host | Member | Agent |
|---|---|---|---|
| Create meeting | yes | yes (becomes host) | no |
| Join with code | yes | yes | no |
| Add or remove agent | yes | no | no |
| Mute or silence an agent | yes | yes (for themselves, local only) | no |
| Approve or reject an action | yes | no | no |
| End meeting | yes | no | no |
| Read transcript and artifacts | yes | yes | no |
| Delete meeting data | yes | no | no |
| Create, edit or delete a custom agent | owner only | owner only | no |
| Add a custom agent to a meeting | only the owner, and only as host | no | no |
| View, edit or forget an agent's memory | owner only | no | no |
| Delete notes that came from a meeting | host, by deleting the meeting's data | no | no |

Agent capabilities are stored per `meeting_agents` row (`can_listen`, `can_speak`) and per tool. A tool marked as needing approval can only run after an `approved` approval row exists. The backend checks this when the worker asks to execute, so a faulty worker cannot skip it.

LiveKit token grants for a human (Proposed): `roomJoin` for the one room named in the token, with publish, subscribe and publish data allowed, and `canUpdateOwnMetadata` left at its default of false, so a human cannot forge agent state. The token docs say that omitted publish, subscribe and publish-data grants are all granted, and that `canPublishData` follows `canPublish`. Token expiry only affects the initial connection, and most server SDKs default to 6 hours, so the backend sets a short TTL (10 minutes, Proposed). On a self-hosted server, removing a participant does not invalidate their token, so short TTLs are the only control. Tokens also have a top-level `attributes` claim for participant attributes. Persona tokens set `canUpdateOwnMetadata` to true so each persona can publish its own state. Otherwise agents get publish and subscribe on the room, with an identity the backend picks.

## 10. Privacy and consent

- Before connecting, the join-token response includes an `ai_notice` that lists active agents and whether transcription is on. The app shows an interstitial the first time a user joins a meeting that has it.
- Every agent participant shows an AI badge and a state. The call screen shows a banner while any agent with `can_listen` is active.
- A user who joins later gets the same notice, because it comes with their token.
- People already in the call when an agent with `can_listen` becomes `active` see a dialog, triggered by the `agent.status` update and confirmed by REST, saying who is listening and that transcription has started. There is no per-person opt-out in the first release. A person who does not agree mutes their microphone, which produces no transcript, or leaves. A per-person opt-out is a stretch item (Proposed).
- Transcription starts as soon as an agent with `can_listen` becomes `active`. Before that, the host confirms a dialog saying the agent will listen to and transcribe everyone. Other participants are told immediately, as above. There is no acknowledgement route. Tapping through the join notice is remembered on the phone only (Proposed, to confirm).
- When the last listening agent is removed, the hub stops all STT streams and the banner goes away.
- Agents subscribe only to human audio tracks. Agent speech enters the transcript from its text, not by listening to it again. Agents do not subscribe to video in this release.
- If an agent keeps memory, the join notice and the in-call dialog say "keeps notes after this meeting". The host can switch memory off for one meeting (`use_memory`), which stops both reading and writing.
- No audio or video is stored. Transcript text is stored under the retention rule in section 8.

## 11. Failure modes

| Failure | Expected behavior |
|---|---|
| Backend is down during a call | The call continues, because media does not depend on the API. Add-agent, approvals and history fail with a clear message. |
| Hub crashes | Personas disappear from the room. The backend sees the disconnect through webhooks. If the meeting is live it re-dispatches the hub and restarts the lost personas (the agents go back to `starting`), up to 3 attempts in 5 minutes, then marks them `failed`. The app refetches agents when an agent participant disconnects and shows each state. The host can re-add failed agents. |
| Hub never joins | The 20 second timeout marks the agent `failed`. |
| STT provider fails | Transcription for that track is retried, then the hub reports a degraded state, and the app shows "transcription paused". |
| LLM is slow | The persona shows `thinking`. After 15 seconds with no answer, the hub posts a short text reply and does not speak. |
| TTS fails | The reply is posted as text in the transcript and no speech is published. |
| Two agents want to speak | The speaking lock allows one speaker and queues at most one reply. A human starting to speak interrupts and clears it. |
| Duplicate add-agent request | A unique constraint on active (meeting, definition) returns the existing row. |
| MCP server is slow or down | The tool call times out after 10 seconds. After 3 failures the server is unavailable for a minute. The agent says it could not reach the tool, and the call and other agents are unaffected. |
| A write tool times out after it started | The approval becomes `execution_failed` with `result_code: outcome_unknown`. The card tells the host to check before retrying. |
| Memory job fails | The meeting is unaffected. `meeting_agents.memory_status` shows `failed`, the job is retried, and the owner sees the notes that exist. |
| Approval times out | After 10 minutes it moves to `expired` and the graph resumes on its "not approved" branch. |
| Meeting ends with approvals pending | They move to `expired`. |
| Forged real-time message from a human | The app ignores it, because the sender is not an agent identity. |
| Token expired before connect | The app asks for a new one. |
| Phone changes network | LiveKit reconnects. The app shows the reconnecting state and catches up over REST. |

## 12. Open decisions and proposed defaults

These are the ten open decisions from section 11 of the handoff, plus three added with the custom agent design (11 to 13). Nothing here is Agreed yet. The roadmap assumes the defaults, so changing one means updating the milestone that uses it.

| # | Decision | Proposed default | Why |
|---|---|---|---|
| 1 | Minimum Android version | API 26 (Android 8) | Covers nearly all active phones, and notification channels are always available. LiveKit's SDK requirement is lower. Verify. |
| 2 | Invite or link | Join by short code, plus a deep link that carries the code | One mechanism, easy to demo. |
| 3 | Max participants | 6 humans and 3 agents per room | Enough for a convincing demo, small enough for a laptop. |
| 4 | Screen sharing | Out of the first release | Needs a different foreground service type and adds testing weight. Revisit after M8. |
| 5 | STT, LLM and TTS providers | Decide in the M4 spike by these criteria: streaming support, a LiveKit plugin exists, a free tier or low cost, and tool calling for the LLM. A local STT or TTS option is worth keeping for offline development. | Prices and plugin lists change. Check current docs when choosing, and do not hardcode model names in design docs. |
| 6 | Recording and retention | No recording. Text transcript kept 30 days. | Lower privacy risk and no storage cost. |
| 7 | Proactive speech | Agents speak only when addressed by name or through the UI | Avoids the hardest turn-taking problems. |
| 8 | First tools | Web search for the Research agent and an internal task table for the Task agent | Shows both a no-approval tool and an approval-gated one, with no external accounts. |
| 9 | Auth | Email and password, short-lived access token, rotating refresh token | No third-party dependency. Google sign-in is a later extra. |
| 10 | Scale | One to three concurrent rooms, under ten connections total | Matches a laptop or the smallest VPS. Load-test before claiming more. |
| 11 | Custom agents | Owner-only and private in the first version. A library for sharing comes later (M13, section 4.5) | One person owns approvals, credentials and memory. Section 4.4. |
| 12 | MCP servers | Deployment allowlist only, no per-user credentials in version one | Removes request forgery from user input and keeps secrets in the backend. |
| 13 | Agent memory retention | Notes outlive the 30 day transcript limit until the owner or host deletes them | The feature needs it. Needs the project owner's agreement. |

## 13. Risks and spikes

| Risk | Spike | Where |
|---|---|---|
| One process cannot hold several agent connections | Hub with three persona connections publishing audio | M4 |
| Docker Desktop on Windows drops UDP so phones cannot connect | Two phones on the LAN against the dev server, container and native | M2 |
| Agent latency feels bad | Measure time from end of speech to first TTS audio, target under 2 seconds | M7 |
| Foreground service rules kill the call in the background | Test on Android 13, 14 and 15 devices | M3 |
| Provider costs | Track per-meeting usage from M6 | M6 onward |

## 14. Deviations from the handoff

| Handoff said | This design says | Reason |
|---|---|---|
| `backend/` lives inside the Android project tree | Separate top-level `android/`, `backend/`, `agents/`, `contracts/`, `infra/` | Two owners need clear boundaries and separate CI. |
| Top-level `core`, `feature`, `domain`, `data` | Feature modules that each hold their own domain, data and UI packages | Layers shared across all features create coupling. Proposed. |
| Shared transcription for all agents | One STT stream per human track, merged into one transcript, shared by all personas | The agent session links to one participant. Per-track streams also give speaker names. |
| Backend "creates an agent job" | Backend uses LiveKit's explicit agent dispatch, then sends control messages to the running hub | Matches the documented API. |
| LangGraph as the orchestrator for everything | Two lanes, with LangGraph in the slow lane | Voice latency and tool output being spoken. |
| Redis "when needed" | Not in the first compose file | Nothing in the MVP needs it. Add it when something does. |
| Ktor or Retrofit | Retrofit with kotlinx.serialization, generated from OpenAPI | The handoff left it to implementation. Proposed. |
| Chat | Optional stretch, ephemeral text over LiveKit | Not needed for the agent story. Proposed. |

## 15. What is left to the builders

Both developers choose their own internal structure within the rules above. Specifically left open: Compose navigation library, image loading, DI module layout, exact FastAPI router layout, job and queue library for background tasks if needed, logging format, and the test tooling listed in the guides. Do not invent LiveKit SDK method names from memory. Check the current SDK reference for each call.

## 16. Sources checked

Two groups. The first group was opened and read in full while drafting. The second group was seen only as search results, so its claims are weaker.

Opened and read:

- [Agent dispatch](https://docs.livekit.io/agents/server/agent-dispatch/): an agent registered with a name is only assigned by explicit dispatch, `create_dispatch` takes agent name, room and metadata, the room is created if missing, and token-based dispatch applies only when the room is first created. The page does not describe messaging a running job.
- [multi-user-transcriber example](https://raw.githubusercontent.com/livekit/agents/main/examples/other/transcription/multi-user-transcriber.py): one room connection, one `AgentSession` per remote participant scoped through `RoomOptions(participant_identity=...)`, one STT stream each. No process holds several identities.
- [Access tokens and grants](https://docs.livekit.io/frontends/reference/tokens-grants/): grant fields and defaults, `kind`, the top-level `attributes` claim, expiry only affecting the first connection, and no revocation on self-hosted servers.
- [Data packets](https://docs.livekit.io/transport/data/packets/) and the [server APIs](https://docs.livekit.io/reference/server/server-apis.md): `SendData` takes room, data, kind, destination identities and an optional topic. Reliable payloads are limited to 15 KiB. The docs do not say what sender the receiver sees for server-sent data.
- [Webhooks and events](https://docs.livekit.io/intro/basics/rooms-participants-tracks/webhooks-events/): event names, signed JWT in the `Authorization` header, and delivery that is retried but not guaranteed.

Seen in search results only, not opened. Check before relying on them:

- [Agent session](https://docs.livekit.io/agents/logic/sessions/): linked participant and `set_participant()`.
- [LangChain integration](https://docs.livekit.io/agents/models/llm/langchain/) and [issue 9174](https://github.com/livekit/agents/issues/9174): `LLMAdapter` and the tool-output-spoken report.
- [Participant attributes](https://docs.livekit.io/transport/data/state/participant-attributes/), [text streams](https://docs.livekit.io/transport/data/text-streams/) and [agent state](https://docs.livekit.io/frontends/build/agent-state/).
- [Running LiveKit locally](https://docs.livekit.io/transport/self-hosting/local/) and [ports and firewall](https://docs.livekit.io/transport/self-hosting/ports-firewall/): dev keys, ports, a single UDP port option, and a reported pitfall with the node IP flag.
- [Noise and echo cancellation](https://docs.livekit.io/transport/media/noise-cancellation/): enhanced cancellation is Cloud only.
- [Android quickstart for Compose](https://docs.livekit.io/transport/sdk-platforms/android-compose/) and the [Android SDK repo](https://github.com/livekit/client-sdk-android).
- [Foreground service types](https://developer.android.com/develop/background-work/services/fgs/service-types) and [background start restrictions](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start): camera and microphone services cannot be started from the background.

## 17. Calls made during review (Proposed)

The documents were read cold by a reviewer who found gaps. These are the calls made to close them. Two need the project owner's confirmation and are marked.

| Call | Where it is written |
|---|---|
| The slow lane runs in the hub. The backend owns approval expiry and brings a dead hub back, and the new hub resumes from checkpoints. | 7.4, 11, [backend guide](../../backend-guide.md) |
| The app learns about approvals by polling. Hub messages are hints. | 7.4, [contracts](../../contracts.md) section 4 |
| The backend writes the approval `summary` from a template. Workers send only `action_type` and `params`. | [contracts](../../contracts.md), [backend guide](../../backend-guide.md) |
| Artifacts are built by a backend job. Status lives on the meeting, with a retry endpoint and no artifact message. | 7.6, 8, [contracts](../../contracts.md) |
| Agent lifecycle rules: a stopping timer, expected versus unexpected exits, and what `room_finished` does. | 7.6, [contracts](../../contracts.md) section 5 |
| Deleted data is shown by `data_deleted_at`, and the list supports `updated_since`. | 8, [contracts](../../contracts.md) |
| Transcript appends are idempotent through `segment_key`, and `speaker_id` is a user or agent id. | 8, [contracts](../../contracts.md) |
| Artifact content shapes are fixed, and action items have no status of their own. | [contracts](../../contracts.md) |
| The contract is stub first: stub routes and examples land before the real route. | [repo and workflow](../../repo-and-workflow.md) |
| Agent workers get a compose profile in M5, with a fake provider mode that needs no keys or GPU. | [repo and workflow](../../repo-and-workflow.md) |
| To confirm: three personas, delegation through a `delegate` tool, and no auto-start of specialists. | 4.2 |
| To confirm: transcription starts when the agent becomes active, the host confirms first, and there is no per-person acknowledgement. | 10 |
