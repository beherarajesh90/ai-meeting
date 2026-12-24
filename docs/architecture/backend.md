# Backend and agents architecture

How the FastAPI backend and the agent workers are put together: processes, layers, the LiveKit integration, the hub's internals, the orchestrator, and how the data fits together. Working rules, the internal route list, provider criteria, persistence rules and tests are in the [backend guide](../backend-guide.md). The system around it is in [system architecture](system.md). Endpoint and message shapes are in [contracts](../contracts.md). The reasons and flows are in the [design doc](../superpowers/specs/2026-12-22-ai-meeting-platform-design.md).

Labels: Agreed means decided in the handoff. Proposed means a call made while drafting. Verify means check against official docs before building on it. Do not write LiveKit or LangGraph calls from memory.

## 1. Processes

```mermaid
flowchart LR
    subgraph BEP["Backend process (Uvicorn)"]
        ROUTES[API routers]
        INT[Internal routers]
        WH[Webhook handler]
        JOBS["Background jobs<br/>artifacts, retention cleanup,<br/>agent failure timers,<br/>room reconciliation"]
    end
    subgraph HUBP["Hub worker process (one job per live meeting with an active agent)"]
        HUB[Meeting hub]
    end
    PG[(PostgreSQL)]
    LK[LiveKit server]

    ROUTES --> PG
    INT --> PG
    WH --> PG
    JOBS --> PG
    HUB -- "internal HTTP with service token" --> INT
    HUB -- "LangGraph checkpoints" --> PG
    ROUTES -- "tokens, dispatch,<br/>room service, send-data" --> LK
    LK -- "webhooks" --> WH
    HUB <--> LK
```

The backend is one process. Background work runs inside it (Proposed): a simple in-process task runner is enough at this scale, and any job that was in flight is re-triggered from stored status after a restart. The hub is a separate worker process that registers with LiveKit under the agent name `meeting-hub`, which turns off automatic dispatch so the backend decides when a hub starts. Nothing outside `app/livekit/` imports LiveKit server classes.

## 2. Folder layout (Proposed)

```text
backend/
  app/
    main.py               app factory, router mounting, lifespan
    config.py             settings (pydantic-settings, environment variables)
    db/                   engine, session, base, Alembic env
    auth/                 routes, service, password and token helpers, dependencies
    meetings/             routes, service, models, join codes, presence
    agents/               catalog, meeting_agents service and state machine
    approvals/            routes, service, state machine, summary templates
    transcripts/          routes, service, sequence assignment
    artifacts/            routes, service, generation job
    tasks/                routes, service
    livekit/              token minting, room client, dispatch, control messages, webhook handler
    internal/             routes used only by agent workers
    errors.py             error type and handlers producing the shape in contracts
  migrations/             Alembic versions
  tests/
agents/
  hub/                    job entrypoint, per-meeting hub
  stt/                    per-track speech-to-text streams
  personas/               persona runtime: prompt, voice, speaking
  orchestrator/           LangGraph graphs for the slow lane
  tools/                  web search, task proposal
  tests/
common/
  providers/              adapters for STT, LLM and TTS shared by backend and agents
```

Each feature is a route, service and model file set. Routes parse and return, services hold rules and talk to the database, and models hold the tables. The `uv` workspace joins `backend/`, `agents/` and `common/`.

## 3. API layering and request lifecycle

```mermaid
flowchart LR
    REQ[HTTP request] --> MW[Middleware<br/>request id, logging]
    MW --> DEP[Dependencies<br/>current user, meeting membership,<br/>host check]
    DEP --> ROUTER[Router<br/>parse, validate]
    ROUTER --> SVC[Service<br/>rules, state machines]
    SVC --> REPO[(SQLAlchemy async session)]
    SVC --> LKADP[LiveKit adapter]
    SVC --> RESP[Response model]
    ERR[Error handler] -. any exception .-> RESP2[Error body with code and request id]
```

Every route that touches a meeting goes through the shared membership or host dependency. An id from the request body is never trusted on its own. Errors use one handler so the body always matches the shape in [contracts](../contracts.md). The approval `summary` is written by a service from a template per `action_type`, so a worker cannot write the text a human reads.

## 4. LiveKit integration

```mermaid
flowchart LR
    subgraph Backend
        TOK[Token minting<br/>humans and personas]
        DISP[Agent dispatch<br/>agent name meeting-hub]
        ROOMSVC[Room service<br/>delete room, remove participant]
        SEND[Send-data<br/>control messages to the hub]
        HOOK[Webhook handler<br/>signature check on raw body]
    end
    LK[LiveKit server]
    TOK -- "join-token, persona token" --> LK
    DISP --> LK
    ROOMSVC --> LK
    SEND --> LK
    LK -- "participant_joined, participant_left,<br/>room_finished, agent_job_ended" --> HOOK
```

| Need | How | Notes |
|---|---|---|
| Human token | `join-token` mints a 10 minute token for room `m_<meeting>` and identity `u_<user>` | `canUpdateOwnMetadata` stays false so humans cannot forge agent state |
| Persona token | The hub asks the backend through the internal API | Identity `agent_<meeting_agent>`, attributes in the token, own-attribute updates allowed |
| Starting the hub | Explicit dispatch with the meeting id in metadata | Token-based dispatch only applies when a room is first created, and agents here join rooms that already exist |
| Messaging a running hub | Server send-data to the hub's identity, or polling `pending-commands` | Choose in M5. What sender the receiver sees for server data is not documented, so test it. |
| Presence and failures | Webhooks, plus a scheduled reconciliation against the room list | Delivery is retried but not guaranteed |
| Ending a room | Room service delete | The backend sets agents to `removed` first so the exits are not read as crashes |

## 5. The agent hub

One hub job runs per live meeting that has at least one active agent. This is option A from the design doc, section 4.1, and it depends on the M4 spike proving that one process can hold several room connections. Under option B the same pieces are split across one job per persona, and the speaking floor moves into the backend.

```mermaid
flowchart TB
    subgraph Hub["Meeting hub job"]
        direction TB
        HUBCONN["Hub room connection<br/>identity hub_meeting"]
        subgraph STT["Per human audio track"]
            S1[STT stream user A]
            S2[STT stream user B]
        end
        MERGE[Transcript merger<br/>ordered final segments]
        ADDR[Addressing detection<br/>names and aliases]
        FLOOR["Speaking floor<br/>one speaker, queue of one,<br/>humans interrupt"]
        FAST[Fast lane<br/>persona LLM call, streaming]
        SLOW["Slow lane<br/>LangGraph runs"]
        subgraph PERS["Persona connections, publish only"]
            P1[agent_assistant]
            P2[agent_research]
            P3[agent_task]
        end
        CTRL[Control handler<br/>persona start and stop,<br/>approval resolved, meeting end]
    end
    HUBCONN --> S1
    HUBCONN --> S2
    S1 --> MERGE
    S2 --> MERGE
    MERGE -- "append segment" --> API[(Backend internal API)]
    MERGE --> ADDR
    ADDR --> FAST
    FAST -- "delegate tool called" --> SLOW
    FAST --> FLOOR
    SLOW --> FLOOR
    FLOOR --> P1
    FLOOR --> P2
    FLOOR --> P3
    CTRL --> PERS
    CTRL --> SLOW
```

Rules inside the hub (Proposed, detail in the [backend guide](../backend-guide.md), sections 5 to 7):

- Transcribe human tracks only. Agent speech enters the transcript from its text. Each final segment carries a `segment_key` the hub generates, so a retried append never duplicates a line.
- STT streams open and close as humans join and leave, and all close when no active agent has `can_listen`.
- Human audio activity stops any persona that is speaking, marks the unfinished text as interrupted, and returns the persona to `listening`.
- The hub cannot report its own crash. The backend finds out through webhooks and timers, restarts the hub and the lost personas up to 3 times in 5 minutes, and then marks the agents `failed`.

## 6. Orchestrator (slow lane)

Every persona's fast-lane call has a `delegate` tool. If the model calls it, the request becomes a LangGraph run inside the hub, checkpointed in PostgreSQL after every node. A `graph_runs` row lets a new hub find work to resume.

```mermaid
flowchart TD
    START([Delegated request]) --> ROUTER{Router<br/>pick target persona}
    ROUTER -- "Research" --> RESEARCH[Research node<br/>web search tool]
    ROUTER -- "Task" --> TASK[Task node<br/>build proposed action]
    ROUTER -- "target not in room" --> NOTIN[Reporter says the agent is not here,<br/>suggests the host add it]
    RESEARCH --> REPORT[Reporter<br/>writes the words, text and speech]
    TASK --> APPROVAL[Approval node<br/>propose action, pause at checkpoint]
    APPROVAL -- "approved" --> EXEC[Backend execute route<br/>creates the task]
    APPROVAL -- "rejected or expired" --> REPORT
    EXEC --> REPORT
    NOTIN --> DONE([End])
    REPORT --> DONE
```

Rules: tool output is never sent straight to speech, only the reporter's words. Every run has a timeout and a step limit. Duplicate tasks are caught by a key built from the meeting, the action type and a hash of the params. The backend owns approval deadlines and moves an approval to `expired` itself. Actions that change anything outside the model run only after the backend confirms an `approved` approval, and the backend performs approval-gated actions itself through `POST /internal/v1/approvals/{id}/execute`.

### From fixed nodes to one executor (M9)

The diagram above shows the first two agents. The build in M9 is one generic executor, so a user-made agent in M10 needs no new graph. The Research agent and Task agent are seed rows that differ only in instructions and tool grants.

```mermaid
flowchart TD
    START([Delegated request]) --> LOAD[Load the agent's config snapshot]
    LOAD --> LOOP{LLM tool loop<br/>max 6 steps, 45 seconds}
    LOOP -- "read tool" --> INVOKE[Backend invoke route<br/>built-in or MCP, result size-capped]
    INVOKE --> LOOP
    LOOP -- "write tool" --> APPROVAL[Approval node<br/>backend writes the summary, pause at checkpoint]
    APPROVAL -- "approved" --> EXEC[Backend execute route]
    APPROVAL -- "rejected or expired" --> REPORT
    EXEC --> REPORT[Reporter<br/>writes the words]
    LOOP -- "answer ready or limit hit" --> REPORT
    REPORT --> DONE([End])
```

Tool results go back to the model as marked untrusted data and are never spoken. Memory notes are loaded into the prompt when the persona starts, so the fast lane needs no extra call. The memory writer is a separate backend job that runs when an agent is removed or the meeting ends. Rules and trade-offs are in the [design doc, section 4.4](../superpowers/specs/2026-12-22-ai-meeting-platform-design.md).

The catalog of personas, their tools and which tools need approval is in the [backend guide](../backend-guide.md), section 7.

## 7. Data model relationships

The columns of each table are in the [design doc](../superpowers/specs/2026-12-22-ai-meeting-platform-design.md), section 8. This shows how the tables relate.

```mermaid
erDiagram
    users ||--o{ refresh_tokens : has
    users ||--o{ meetings : hosts
    users ||--o{ meeting_members : joins
    meetings ||--o{ meeting_members : has
    meetings ||--o{ participant_sessions : records
    users ||--o{ participant_sessions : has
    meetings ||--o{ meeting_agents : runs
    agent_definitions ||--o{ meeting_agents : defines
    meetings ||--o{ transcript_segments : has
    meetings ||--o{ artifacts : produces
    meetings ||--o{ approvals : raises
    meetings ||--o{ tasks : holds
    approvals ||--o| tasks : creates
    meetings ||--o{ graph_runs : tracks
    approvals ||--o| graph_runs : pauses
    users ||--o{ agent_definitions : owns
    agent_definitions ||--o{ agent_tool_grants : grants
    agent_definitions ||--o{ agent_memories : remembers
    meetings ||--o{ agent_memories : sourced_from
```

The ownership and tool grant relationships arrive with the first agent migration in M5. The two `agent_memories` relationships arrive in M10. Deleting a meeting's data removes the `agent_memories` rows whose `source_meeting_id` points at it.

Ownership of facts: PostgreSQL is the record for transcript, approvals, agent status, artifacts, tasks and agent memory. Real-time messages and participant attributes are notifications and live state only.

## 8. Concurrency and failure

- The backend is async end to end: FastAPI, SQLAlchemy async and asyncpg. No blocking calls in routes.
- In the hub, each STT stream, each persona connection and each graph run is its own task with a single owner. The speaking floor is one object per meeting with a lock and a queue of one.
- Every external call (STT, LLM, TTS, search) has a timeout. On failure the behavior is in the design doc, section 11: a slow LLM turns into a short text reply, a failed TTS becomes text, and a failed STT is retried and then reported as degraded.
- Idempotency: transcript appends use `segment_key`, adding an agent returns the existing row, and an approval decision is accepted once.
- State machines (meeting, meeting agent, approval) are in [contracts](../contracts.md), section 5, and are enforced in the services, not in the routers.

## 9. Testing seams

| Seam | Real | Fake |
|---|---|---|
| LiveKit server calls | `app/livekit/` adapter | A fake adapter that records calls |
| STT, LLM, TTS | `common/providers/` adapters, or the fake mode with `AGENT_PROVIDERS=fake` | Scripted outputs |
| Room object in the hub | LiveKit room | A fake room with scripted participants and audio |
| Database | PostgreSQL | A real test database, never a mock |
| Clock | System | An injected clock for timers and expiry |

Test levels and failure tests are in the [backend guide](../backend-guide.md), section 12.
