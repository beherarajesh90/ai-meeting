# Roadmap

Each milestone has an Android column, a backend column and one joint acceptance test. The point of the columns is balance. At no stage should one developer wait on the other, and each should have work that is hard and worth showing. Fakes and local tools that remove the waiting are described in the [Android guide](android-guide.md), section 7, and the [backend guide](backend-guide.md), section 13.

This replaces the single-track roadmap in the original handoff. The handoff's order is kept: prove the media path first, then add one agent, then the multi-agent work. What changes is that the backend gets real work from the start, and the agent spike moves earlier so a bad assumption is found early.

Everything here is Proposed. Time estimates are left out on purpose. Add them once you have done M1 and know your speed.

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
| M10 | Hardening and demo | A polished demo script runs start to finish, and the stack runs on a VPS or demo host |

Stretch items, only after M9: in-room chat, screen sharing, Google sign-in, push notifications for invitations.

## M0: Repo, tooling and contracts skeleton

| Android | Backend | Both |
|---|---|---|
| Create the Gradle project skeleton with the module list from the Android guide, the version catalog and a lint setup | Create the `uv` workspace, FastAPI skeleton with `/health`, Ruff and type checking | Create the Git repo and GitHub remote, `.gitattributes`, branch protection and CODEOWNERS (see [repo and workflow](repo-and-workflow.md)) |
| Choose the OpenAPI client generator and record the decision | Choose how OpenAPI is exported and committed | Write the CI workflow with the `ci-gate` job |
| | Write the compose file for LiveKit and PostgreSQL and `.env.example` | Backend writes stub routes and examples for the auth and meetings routes and exports `openapi.yaml`, and both agree the first version of `contracts/` (stub first, see [repo and workflow](repo-and-workflow.md)) |

Acceptance: both developers can clone, build their side, push a pull request, see CI go green, and run the compose stack.

## M1: Foundations and accounts

| Android | Backend |
|---|---|
| Theme, navigation, sign-in and sign-up screens, encrypted token storage, auth interceptor with refresh | Users table and migration, register, login, refresh, logout, `/me`, Argon2, rotating refresh tokens, rate limits |
| Fake repositories and previews for each screen state | Error shape and handlers, request ids, structured logs, tests, Dockerfile and `backend` compose profile so the Android developer can run it without Python |

Acceptance: a user signs up and logs in on a phone against the local backend over the LAN, closes the app and returns still signed in, and a bad password shows the right message.

## M2: Meetings and the first call

| Android | Backend |
|---|---|
| Home screen, create and join, pre-join with permissions | Meetings, members and join codes, `join-token` with the LiveKit token grants |
| `CallSession` over the LiveKit SDK, call screen, participant grid | Local LiveKit server config for LAN use, the Windows networking spike from the repo guide |
| Can start with CLI-issued tokens before the backend route is ready | Webhook receiver skeleton and signature check |

Acceptance (the first milestone from the handoff): two phones on the LAN each sign in, one creates a meeting and shares a code, the other joins, both see and hear each other, and both leave cleanly. Record the result of the Docker UDP spike in `docs/decisions/`.

## M3: Call lifecycle and meeting history

| Android | Backend |
|---|---|
| Mute, camera, speaker and route picker, leave, ongoing-call foreground service, notification, permission edge cases | Presence from webhooks, `live` and `ended` transitions, host end meeting, empty-room auto end |
| Reconnecting and poor-network UI, rotation, Bluetooth | Meetings list endpoint, meeting detail, history, basic delete of meeting data |
| Home history from Room with refresh | Tests for state transitions and webhook handling |

Acceptance: run the device checklist in the Android guide. Also, the host ends the meeting and the other phone is told, a meeting shows in both histories, and the foreground service works on at least Android 13 and 14 or newer.

## M4: Group calls and the agent hub spike

| Android | Backend |
|---|---|
| Three or more participants: adaptive grid, active speaker, participant list | Spike (time-boxed, throwaway code allowed): one hub process joins a room, opens N connections as different identities, publishes audio on each and receives human audio |
| Participant list handles an `agent_` identity with a badge and state, tested against a script that connects as a fake agent | Spike: a per-track STT stream on a human track with a free or local provider, with transcript text attributed to the right person |
| Hold design review of the transcript, approval and agent tile screens as previews | Measure end-to-end speech to text latency |

Acceptance: three humans in a call and a spike report in `docs/decisions/` saying option A, B or C from design doc section 4.1, with evidence. If A fails, update the design doc and backend guide before M5.

## M5: First agent in the room

| Android | Backend |
|---|---|
| Agent catalog, add-agent sheet for the host, agent tile with states, remove agent | Agent catalog, `meeting_agents` lifecycle and state machine, explicit dispatch, hub start, persona connection, status reporting |
| AI banner, AI notice interstitial driven by `ai_notice`, and the in-call dialog for people already present when an agent starts listening | Control channel from the backend to the hub (choose and record: server send-data or polling), and the real-time transport choice (data messages or text streams), both recorded in [contracts](contracts.md) |
| Failed and retry states, polling while an agent is starting, picture-in-picture during a call | `ai_notice` in `join-token`, unique-active constraint, failure timer, webhook-based failure detection and hub recovery, Dockerfile and `agents` compose profile with a fake provider mode (`AGENT_PROVIDERS=fake`), tests |

Acceptance: the host adds the Meeting Assistant during a live call, it appears on both phones with the AI badge and a `listening` state, the host removes it and it disappears. If the hub is killed, the agent shows `failed` on both phones and the call carries on.

## M6: Listening and transcript

| Android | Backend |
|---|---|
| Live transcript view with partial and final text, speaker names and agent badges, scroll behavior | Per-track STT streams, merged transcript, backend `seq` assignment, persistence |
| Gap handling, message buffering and the full catch-up routine on reconnect | Transcript messages with `interrupted` and `links`, using the transport chosen in M5 |
| Offline-first transcript: Room is the single source for the transcript screen, with local full-text search across meetings, plus tests for ordering and gaps | Transcript endpoint with `after_seq`, listening state follows `can_listen`, STT stops when the last agent leaves |
| | Per-meeting usage counters |

Acceptance: two people talk, both phones show a correct live transcript with the right names, and one phone reconnects mid-meeting and ends up with no missing lines and no duplicates. Removing the agent stops transcription and clears the banner.

## M7: Voice responses

| Android | Backend |
|---|---|
| Speaking indicators, activity line on agent tile, local "silence this agent" control | Addressing detection, persona prompts, fast lane with LLM streaming |
| Audio behavior checks (echo, volume, interruption feel) and system audio integration: audio focus when a phone call arrives, headset button to mute, Bluetooth edge cases | TTS publishing through the persona connection, speaking floor, interruption handling, text fallbacks on TTS or LLM failure |
| Tests for state display from messages | Latency measurement, target under 2 seconds from end of speech to first audio (Proposed) |

Acceptance: saying "Assistant, what did we just talk about?" gets a spoken answer within the target. Talking over the answer stops it. Two quick questions to two agents never produce two voices at once.

## M8: Artifacts

| Android | Backend |
|---|---|
| Artifacts screen: summary, decisions, action items, generating and ready states | Summary, decision and action-item generation as a background job with a stored `artifact_status`, a retry and an on-demand generate route |
| Meeting history detail with transcript and artifacts, offline cached copy | Artifacts store and endpoint, retention cleanup job, delete meeting data |
| Incremental history sync with `updated_since`, local purge when `data_deleted_at` is set, offline reading, retry for a failed generation, and sharing a summary as text | Prompt tests with fixed transcripts so output quality can be compared across changes |

Acceptance: after ending a meeting, both phones show the same summary, decisions and action items, and the host can delete the meeting data and the other phone shows it gone after its next refresh or when it opens the meeting.

## M9: Multi-agent work and approvals

| Android | Backend |
|---|---|
| Approval cards in the call, approve and reject, expired state, outcome message | LangGraph slow lane with router, Research node, Task node, approval node, reporter |
| Agent activity feed on the tiles | Postgres checkpointer, pause and resume across a worker restart |
| Task list for a meeting, from `tasks` | Approval table, decision route, execution check, duplicate detection, timeouts and step limits |
| Handle the reconnect case with a pending approval, and approve or reject from a notification while the app is in the background (the call service keeps the connection alive) | Web search tool with a free tier |

Acceptance: say "Research agent, find out X". It speaks a short answer and posts sources. Say "Task agent, create an action item for Y". An approval card appears, approval creates the task, rejection does not, and restarting the worker while the card is open does not lose it: the backend brings the hub back, the graph resumes from its checkpoint, and the stored decision is applied.

## M10: Hardening and demo

| Android | Backend |
|---|---|
| Accessibility pass, empty and error states, app icon, release build with TLS only | Rate limits, retention verified, security review of tokens and data messages, logs and health |
| Network handoff and background tests on more devices, plus performance work: baseline profile, a macrobenchmark of the call screen, battery check | Deployment to a VPS or demo host with TLS, advertised address, firewall rules, TURN decision |
| Short demo-mode toggle that makes the flow reliable on stage | Load check with real numbers, written down |
| | Production images, health checks and restart policies for backend and workers |

Acceptance: the demo script (to be written when the "what should a viewer see" question is answered) runs end to end on real devices, the README has setup steps that a stranger can follow, and a recorded demo exists.

## How the load balances

| Stretch | Android | Backend |
|---|---|---|
| M1 to M3 | Heavy: call, foreground service, audio, reconnect | Medium: auth, meetings, tokens, webhooks, lifecycle, migrations, CI |
| M4 | Medium: group grid, active speaker, agent-aware participant list | Heavy: the hub spike |
| M5 to M7 | Heavy: picture-in-picture, offline-first transcript with search, system audio integration | Heavy: dispatch, STT, LLM, TTS, speaking floor |
| M8 to M9 | Medium to heavy: history sync, notification approvals, offline reading | Heavy: orchestration, persistence, approval enforcement |
| M10 | Medium to heavy: benchmarks, release build, device matrix | Heavy: deployment and security |

M4 is the one stretch where Android is lighter. Use it for design review of the transcript and approval screens, for performance groundwork on the call screen, and for the fake-agent script that both sides use. Both developers write the end-to-end acceptance scripts together.

## Rules for changing this plan

- Moving a feature between milestones is fine. Write one line in `docs/decisions/` saying why.
- Dropping the acceptance test of a milestone is not fine. Change the test with the other developer's agreement.
- If M4 shows the agent topology does not work, stop and update the design doc before starting M5.
