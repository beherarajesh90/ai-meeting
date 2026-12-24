# Roadmap

Each milestone has an Android list, a backend list, a list for both of you, and one acceptance test. The point of the split is balance. At no stage should one developer wait on the other, and each should have work that is hard and worth showing. Fakes and local tools that remove the waiting are described in the [Android guide](android-guide.md), section 7, and the [backend guide](backend-guide.md), section 13.

This replaces the single-track roadmap in the original handoff. The handoff's order is kept: prove the media path first, then add one agent, then the multi-agent work. What changes is that the backend gets real work from the start, and the agent spike moves earlier so a bad assumption is found early.

Everything here is Proposed. Time estimates are left out on purpose. Add them once you have done M1 and know your speed.

## How to use the checkboxes

Every item is a checkbox, written as `- [ ]` when open and `- [x]` when done. Tick an item in the same pull request that finishes it, so the roadmap on `main` always shows the real state. To untick an item, change `[x]` back to `[ ]` and say why in the pull request. On GitHub you can also click a checkbox in the rendered file, but that edits the file on the web, so prefer a normal pull request.

A milestone is done when its acceptance test is ticked, not when every other box is. If you drop an item, delete it and say why in the pull request, or move it to another milestone and add a line to `docs/decisions/`.

Related: [design doc](superpowers/specs/2026-12-22-ai-meeting-platform-design.md), [contracts](contracts.md), [repo and workflow](repo-and-workflow.md).

## Overview

| # | Milestone | Joint acceptance test |
|---|---|---|
| M0 | Repo, tooling and contracts skeleton | Both can clone, build, run CI and `docker compose up` |
| M1 | Foundations and accounts | Sign up and log in from a phone against the local backend |
| M2 | Meetings and the first call | Two phones join one room through a backend-issued token and see and hear each other |
| M3 | Call lifecycle and meeting history | Leave, rejoin, background, network change and end meeting all behave |
| M4 | Group calls and the agent hub spike | Three humans in a call, and the topology decision is recorded |
| M5 | First agent in the room | A host adds the Meeting Assistant and it appears on both phones with a live state |
| M6 | Listening and transcript | Live transcript with correct speaker names, surviving a reconnect |
| M7 | Voice responses | A spoken question to the assistant gets a spoken answer and a human can interrupt it |
| M8 | Artifacts | Ending a meeting produces a summary, decisions and action items that both phones can read |
| M9 | Multi-agent work and approvals | The Research agent answers, the Task agent proposes an action, a human approves, it runs |
| M10 | Custom agents and memory | A user creates "Travel Planner", settles Goa dates and budget in one meeting, and a later meeting recalls them. Deleting the first meeting's data makes it forget them |
| M11 | MCP tools | Travel Planner answers using an MCP read tool, a write tool runs only after approval, and the call continues with the MCP server stopped |
| M12 | Hardening and demo | A polished demo script runs start to finish, and the stack runs on a VPS or demo host |
| M13 | Agent library (future, after the first release) | One user publishes Travel Planner, a second user adds it to their catalog and uses it with empty memory of their own |

Stretch items, only after M9: in-room chat, screen sharing, Google sign-in, push notifications for invitations.

## M0: Repo, tooling and contracts skeleton

### Both
- [x] Create the Git repo and the GitHub remote (`beherarajesh90/quorum`)
- [x] Add `.gitignore`, `.gitattributes`, `.editorconfig`, a README and the folder layout with per-folder READMEs
- [x] Add `CODEOWNERS` with both developers on every path, and the pull request template
- [x] Turn on branch protection for `main`: one approval, code owner review, no force pushes, squash merge only
- [ ] The Android developer accepts the repo invitation and clones the repo
- [ ] Both set up Git so line endings match `.gitattributes`
- [ ] Write the CI workflow with the change-detection jobs and the `ci-gate` job (see [repo and workflow](repo-and-workflow.md), section 4), then add `ci-gate` as a required check
- [ ] Agree the first version of `contracts/` for the auth and meetings routes (stub first, see [repo and workflow](repo-and-workflow.md), section 5)

### Backend
- [ ] Create the `uv` workspace with `backend/`, `agents/` and `common/`
- [ ] FastAPI skeleton with `/health` and `/ready`, with the health tests written first
- [ ] Set up Ruff, a type checker and pytest
- [ ] Choose how OpenAPI is exported and committed, and note it in `docs/decisions/`
- [ ] Write the compose file for LiveKit and PostgreSQL, the LiveKit config and `.env.example`
- [ ] Run the first-day smoke test from the repo guide and record what happens on Windows in `docs/decisions/`
- [ ] Write stub routes and examples for the auth and meetings routes, and export `contracts/openapi.yaml`

### Android
- [ ] Install Android Studio, JDK 17 and the Android SDK
- [ ] Create the Gradle project with the module list from the Android guide, the version catalog and a lint setup
- [ ] Build and run it on a device or emulator before committing it
- [ ] Add one passing unit test and one Compose preview
- [ ] Choose the OpenAPI client generator, generate the client in a Gradle task, and record the decision in `docs/decisions/`

### Acceptance
- [ ] Both developers can clone, build their side, push a pull request, see CI go green, and run the compose stack

## M1: Foundations and accounts

### Backend
- [ ] Alembic migration for `users` and `refresh_tokens`
- [ ] Register, login, refresh, logout and `GET /me`, matching [contracts](contracts.md), with Argon2 hashing
- [ ] One-use rotating refresh tokens
- [ ] Rate limits on login and register
- [ ] Shared error handler, request ids and structured logs
- [ ] A test for each rule above, written first
- [ ] Dockerfile and the `backend` compose profile, so the Android developer can run it without Python
- [ ] Contract test that checks every response against `openapi.yaml`

### Android
- [ ] Theme, navigation, and the sign-in and sign-up screens
- [ ] Fake repositories, and previews for each screen state
- [ ] ViewModel tests
- [ ] Encrypted token storage
- [ ] Auth interceptor with a single refresh on `401`, and sign-out if refresh fails
- [ ] Switch from the fake repository to the real one

### Acceptance
- [ ] A user signs up and logs in on a phone against the local backend over the LAN, closes the app and returns still signed in, and a bad password shows the right message

## M2: Meetings and the first call

### Backend
- [ ] Meetings, members and join codes
- [ ] `join-token` with the LiveKit token grants from [contracts](contracts.md)
- [ ] Local LiveKit server config for LAN use, including the Windows networking spike from the repo guide
- [ ] Webhook receiver skeleton with signature check

### Android
- [ ] Home screen, create and join, and pre-join with permissions
- [ ] `CallSession` over the LiveKit SDK, the call screen and the participant grid
- [ ] Can start with CLI-issued tokens before the backend route is ready

### Acceptance
- [ ] Two phones on the LAN each sign in, one creates a meeting and shares a code, the other joins, both see and hear each other, and both leave cleanly
- [ ] The result of the Docker UDP spike is recorded in `docs/decisions/`

## M3: Call lifecycle and meeting history

### Backend
- [ ] Presence from webhooks
- [ ] `live` and `ended` transitions, host end meeting, and empty-room auto end
- [ ] Meetings list endpoint, meeting detail and history, and basic delete of meeting data
- [ ] Tests for state transitions and webhook handling

### Android
- [ ] Mute, camera, speaker and route picker, and leave
- [ ] Ongoing-call foreground service and notification
- [ ] Permission edge cases
- [ ] Reconnecting and poor-network UI, rotation and Bluetooth
- [ ] Home history from Room with refresh

### Acceptance
- [ ] The device checklist in the Android guide passes
- [ ] The host ends the meeting and the other phone is told
- [ ] A meeting shows in both histories
- [ ] The foreground service works on Android 13 and on 14 or newer

## M4: Group calls and the agent hub spike

### Backend
- [ ] Spike (time-boxed, throwaway code allowed): one hub process joins a room, opens N connections as different identities, publishes audio on each and receives human audio
- [ ] Spike: a per-track STT stream on a human track with a free or local provider, with transcript text attributed to the right person
- [ ] Measure end-to-end speech to text latency
- [ ] Write the spike report in `docs/decisions/` naming option A, B or C from design doc section 4.1, with evidence

### Android
- [ ] Three or more participants: adaptive grid, active speaker and participant list
- [ ] Participant list handles an `agent_` identity with a badge and state, tested against a script that connects as a fake agent
- [ ] Design review of the transcript, approval and agent tile screens as previews

### Acceptance
- [ ] Three humans in a call
- [ ] The spike report is merged. If option A failed, the design doc and backend guide are updated before M5 starts

## M5: First agent in the room

### Backend
- [ ] Agent catalog, with the first agent migration already in the custom-agent shape (owner, a `visibility` column that starts as `private`, instructions, voice id, tool grants, a config snapshot on `meeting_agents`) and the built-ins as seed rows. No memories table yet
- [ ] `meeting_agents` lifecycle and state machine
- [ ] Explicit dispatch, hub start and persona connection, with status reporting
- [ ] Control channel from the backend to the hub, chosen and recorded (server send-data or polling)
- [ ] Real-time transport chosen (data messages or text streams) and recorded in [contracts](contracts.md)
- [ ] `ai_notice` in `join-token`
- [ ] Unique-active constraint on meeting agents
- [ ] Failure timer, webhook-based failure detection and hub recovery
- [ ] Dockerfile and `agents` compose profile with a fake provider mode (`AGENT_PROVIDERS=fake`)
- [ ] Tests for the above

### Android
- [ ] Agent catalog, add-agent sheet for the host, agent tile with states, and remove agent
- [ ] AI banner and the AI notice interstitial driven by `ai_notice`
- [ ] In-call dialog for people already present when an agent starts listening
- [ ] Failed and retry states, and polling while an agent is starting
- [ ] Picture-in-picture during a call

### Acceptance
- [ ] The host adds the Meeting Assistant during a live call, it appears on both phones with the AI badge and a `listening` state, the host removes it and it disappears
- [ ] If the hub is killed, the agent shows `failed` on both phones and the call carries on

## M6: Listening and transcript

### Backend
- [ ] Per-track STT streams and the merged transcript
- [ ] Backend `seq` assignment and persistence
- [ ] Transcript messages with `interrupted` and `links`, using the transport chosen in M5
- [ ] Transcript endpoint with `after_seq`
- [ ] Listening state follows `can_listen`, and STT stops when the last agent leaves
- [ ] Per-meeting usage counters

### Android
- [ ] Live transcript view with partial and final text, speaker names, agent badges and scroll behavior
- [ ] Gap handling, message buffering and the full catch-up routine on reconnect
- [ ] Offline-first transcript: Room is the single source for the transcript screen
- [ ] Local full-text search across meetings
- [ ] Tests for ordering and gaps

### Acceptance
- [ ] Two people talk, and both phones show a correct live transcript with the right names
- [ ] One phone reconnects mid-meeting and ends up with no missing lines and no duplicates
- [ ] Removing the agent stops transcription and clears the banner

## M7: Voice responses

### Backend
- [ ] Addressing detection and persona prompts
- [ ] Fast lane with LLM streaming
- [ ] TTS publishing through the persona connection
- [ ] Speaking floor and interruption handling
- [ ] Text fallbacks on TTS or LLM failure
- [ ] Latency measurement, target under 2 seconds from end of speech to first audio (Proposed)

### Android
- [ ] Speaking indicators, activity line on the agent tile, and a local "silence this agent" control
- [ ] Audio behavior checks: echo, volume and interruption feel
- [ ] System audio integration: audio focus when a phone call arrives, headset button to mute, Bluetooth edge cases
- [ ] Tests for state display from messages

### Acceptance
- [ ] Saying "Assistant, what did we just talk about?" gets a spoken answer within the target
- [ ] Talking over the answer stops it
- [ ] Two quick questions to two agents never produce two voices at once

## M8: Artifacts

### Backend
- [ ] Summary, decision and action-item generation as a background job with a stored `artifact_status`
- [ ] Retry and an on-demand generate route
- [ ] Artifacts store and endpoint
- [ ] Retention cleanup job, and delete meeting data
- [ ] Prompt tests with fixed transcripts, so output quality can be compared across changes

### Android
- [ ] Artifacts screen: summary, decisions, action items, and the generating and ready states
- [ ] Meeting history detail with transcript and artifacts, and an offline cached copy
- [ ] Incremental history sync with `updated_since`
- [ ] Local purge when `data_deleted_at` is set
- [ ] Retry for a failed generation
- [ ] Share a summary as text

### Acceptance
- [ ] After ending a meeting, both phones show the same summary, decisions and action items
- [ ] The host deletes the meeting data, and the other phone shows it gone after its next refresh or when it opens the meeting

## M9: Multi-agent work and approvals

### Backend
- [ ] LangGraph slow lane as one generic executor (load snapshot, LLM tool loop over the agent's grants, approval pause on a write, reporter), with the Research agent and Task agent as seed rows using `web_search` and `create_task`
- [ ] Tool registry with a risk per tool, and the internal invoke route for `read` tools
- [ ] The hub's checkpointer uses its own database role with no access to application tables
- [ ] Postgres checkpointer, with pause and resume across a worker restart
- [ ] Approval table and decision route
- [ ] Execution check, duplicate detection, timeouts and step limits
- [ ] Web search tool with a free tier
- [ ] Scripted tests for the Research agent and Task agent, because the generic executor is less predictable than fixed nodes

### Android
- [ ] Approval cards in the call, approve and reject, expired state and outcome message
- [ ] Agent activity feed on the tiles
- [ ] Task list for a meeting, from `tasks`
- [ ] Handle the reconnect case with a pending approval
- [ ] Approve or reject from a notification while the app is in the background (the call service keeps the connection alive)

### Acceptance
- [ ] Saying "Research agent, find out X" gets a short spoken answer and posted sources
- [ ] Saying "Task agent, create an action item for Y" shows an approval card. Approval creates the task and rejection does not
- [ ] Restarting the worker while the card is open does not lose it: the backend brings the hub back, the graph resumes from its checkpoint, and the stored decision is applied

## M10: Custom agents and memory

Design: [design doc, section 4.4](superpowers/specs/2026-12-22-ai-meeting-platform-design.md). Do the groundwork in M5 and M9 first (see the notes there), so this milestone adds features and does not rework the base.

### Backend
- [ ] Agent create, read, update and delete routes with limits, reserved names and alias checks (`409 agent_name_conflict`, `409 agent_in_use`)
- [ ] Tool and voice catalogs, and voice preview clips made by a script
- [ ] Only the owner can add a custom agent, and only to a meeting they host
- [ ] Memory job on agent removal and meeting end, reading the agent's active window of human speech and executed approvals
- [ ] Memory routes: list, edit, forget one, forget all
- [ ] Deletion cascade: deleting a meeting's data removes its notes (a superseded note becomes active again) and clears checkpoints, tool results and approval parameters
- [ ] `use_memory` on add-agent, and `uses_memory` in `ai_notice` and `meeting_agent`
- [ ] Tests, including fixed-transcript tests for what the memory job writes and skips

### Android
- [ ] Agents tab with your agents and the built-in ones, create and edit screens with validation and drafts
- [ ] Voice picker with audio focus, and tool picker with risk labels
- [ ] Memory screen with edit, forget one and forget all
- [ ] `use_memory` switch in the add-agent sheet, and the notices that say an agent keeps notes
- [ ] Custom agent tile and an activity chip that shows when it recalls a note

### Acceptance
- [ ] A user creates "Travel Planner" and settles dates and a budget in meeting 1
- [ ] In meeting 2 it recalls them when asked, without anyone restating them
- [ ] The host deletes meeting 1's data, and in meeting 3 it no longer knows them

## M11: MCP tools

### Backend
- [ ] MCP client in the backend, with the deployment allowlist, schema pinning and failure handling
- [ ] Remote write execution with `outcome_unknown` handling
- [ ] A small trip-planning MCP server in compose with one read tool and one write tool, so the demo does not depend on a third party
- [ ] Tests with the MCP container stopped

### Android
- [ ] Server and tool availability in the tool picker
- [ ] Approval cards for long parameters and for `outcome_unknown`
- [ ] Unavailable states, and the agent activity feed for tool calls

### Acceptance
- [ ] Travel Planner answers using the read tool
- [ ] The write tool runs only after the host approves
- [ ] With the MCP container stopped, the agent says it could not reach the tool and the call continues

## M12: Hardening and demo

### Backend
- [ ] Rate limits, and retention verified
- [ ] Security review of tokens and data messages, plus logs and health
- [ ] Production images, health checks and restart policies for backend and workers
- [ ] Deployment to a VPS or demo host with TLS, advertised address and firewall rules, and a TURN decision
- [ ] Load check with real numbers, written down

### Android
- [ ] Accessibility pass, empty and error states, app icon
- [ ] Release build with TLS only
- [ ] Network handoff and background tests on more devices
- [ ] Performance work: baseline profile, a macrobenchmark of the call screen, battery check
- [ ] Short demo-mode toggle that makes the flow reliable on stage

### Both
- [ ] Write the demo script, once the "what should a viewer see" question is answered. Include the Travel Planner story: create it, use it with a tool, and have a later meeting recall it
- [ ] Write the README setup steps so that a stranger can follow them
- [ ] Record a demo

### Acceptance
- [ ] The demo script runs end to end on real devices, the README steps work for someone new, and a recorded demo exists

## M13: Agent library (future, after the first release)

Design: [design doc, section 4.5](superpowers/specs/2026-12-22-ai-meeting-platform-design.md). Do not start this before M12 is done and both developers agree it is worth it. The list below is a first cut and will change.

### Backend
- [ ] Listings and versions: publishing freezes name, description, instructions, voice and tool keys. Memory is never included
- [ ] Add a listing to your catalog as your own copy with empty memory, and the rule that only the person who has it can add it, as host
- [ ] Update flow: a new version never reaches an installed copy until the user accepts it
- [ ] Review before a listing appears, report and unpublish, and installed copies keep working with a notice
- [ ] Checks at publish time: only tools the deployment offers, with risk labels shown on the listing
- [ ] Tests, including that memory and account data never appear in a listing

### Android
- [ ] Library: browse, search, a listing page with instructions and tools with their risk labels
- [ ] Publish flow with a warning that instructions become readable, and an unpublish action
- [ ] Add to my catalog, and an update prompt that shows what changed
- [ ] Notice on an installed copy whose listing was unpublished

### Acceptance
- [ ] One user publishes Travel Planner and a second user adds it to their catalog
- [ ] The second user's copy starts with no memory and asks its own host before any write
- [ ] The owner publishes a new version and the second user's copy does not change until they accept it

## How the load balances

| Stretch | Android | Backend |
|---|---|---|
| M1 to M3 | Heavy: call, foreground service, audio, reconnect | Medium: auth, meetings, tokens, webhooks, lifecycle, migrations, CI |
| M4 | Medium: group grid, active speaker, agent-aware participant list | Heavy: the hub spike |
| M5 to M7 | Heavy: picture-in-picture, offline-first transcript with search, system audio integration | Heavy: dispatch, STT, LLM, TTS, speaking floor |
| M8 to M9 | Medium to heavy: history sync, notification approvals, offline reading | Heavy: orchestration, persistence, approval enforcement |
| M10 to M11 | Medium to heavy: agent editor, pickers, memory screen, approval cards for tool results | Heavy: agent CRUD, memory job and deletion cascade, tool registry, MCP client |
| M12 | Medium to heavy: benchmarks, release build, device matrix | Heavy: deployment and security |
| M13 | Medium: library browse, publish and update screens | Medium to heavy: listings, versions, review and moderation |

M4 is the one stretch where Android is lighter. Use it for design review of the transcript and approval screens, for performance groundwork on the call screen, and for the fake-agent script that both sides use. Both developers write the end-to-end acceptance scripts together.

## Rules for changing this plan

- Moving a feature between milestones is fine. Write one line in `docs/decisions/` saying why.
- Dropping the acceptance test of a milestone is not fine. Change the test with the other developer's agreement.
- If M4 shows the agent topology does not work, stop and update the design doc before starting M5.
