# Project Handoff --- AI-Native Meeting Platform (Android)

**Purpose:** This document captures the product vision, architecture
decisions, technology choices, and implementation direction agreed so
far. Use it as the source of truth when continuing the project with
Claude.

------------------------------------------------------------------------

## 1. Product vision

Build an Android-first, AI-native video conferencing application
inspired by Zoom and Google Meet.

The application should support normal human meetings and allow users to
invite multiple specialized AI agents into an active meeting. AI agents
should be able to:

-   Join a meeting as distinct participants.
-   Listen to participant audio.
-   Transcribe and understand the conversation.
-   Respond aloud when addressed or when permitted by meeting rules.
-   Communicate and delegate work to other agents through an
    orchestrator.
-   Use tools and take actions, subject to permissions.
-   Produce meeting summaries, decisions, and action items.

Example participants in a meeting:

-   Alice --- human
-   Bob --- human
-   Meeting Assistant --- transcription, summaries, decisions
-   Research Agent --- research and answer questions
-   Task Agent --- identify and create tasks

Agents should appear in the participant list like other meeting
participants, with clear AI identity and status.

## 2. Confirmed product and platform decisions

  Area                         Decision
  ---------------------------- -----------------------------------------------------
  Initial client platform      Android only
  Mobile language              Kotlin
  UI                           Jetpack Compose
  Architecture                 Clean Architecture + MVVM
  Video/media infrastructure   LiveKit SFU
  Calling topology             Use SFU for all calls, including 1-to-1
  Application backend          Python + FastAPI
  Real-time AI participants    LiveKit Agents
  Multi-agent orchestration    LangGraph
  Database                     PostgreSQL
  Cache/presence               Redis when needed
  Local database               Room
  Networking                   Ktor or Retrofit (choose one during implementation)
  Dependency injection         Hilt
  Deployment                   Docker; begin locally, later move to a VPS

**Important:** iOS and Kotlin Multiplatform / Compose Multiplatform are
out of scope. This is an Android-only application for the initial
product.

## 3. High-level system architecture

``` text
                 ANDROID APPLICATION
                 Kotlin + Jetpack Compose
                           |
             +-------------+-------------+
             |             |             |
             v             v             v
          Meetings       Agents         Chat
             |             |             |
             +-------------+-------------+
                           |
                    Application APIs
                           |
                +----------+----------+
                |                     |
                v                     v
           FASTAPI BACKEND        LIVEKIT SDK
                |                     |
          Auth / Meeting              |
          Participant / Agent         |
          Management                  |
                |                     |
                v                     v
          AGENT ORCHESTRATOR       LIVEKIT SFU
             LangGraph                 |
                |                     |
         +------+-------+             |
         |      |       |             |
         v      v       v             |
       Meeting Research Task          |
       Agent   Agent   Agent          |
         |      |       |             |
         +------+-------+-------------+
                    |
              AI services
           STT / LLM / TTS
```

Responsibilities:

### Android application

-   Authentication and user profile.
-   Create, join, and leave meetings.
-   Video/audio call UI and controls.
-   Participant list for humans and agents.
-   Invite and remove AI agents.
-   Chat and meeting artifacts.
-   Request camera/microphone permissions.
-   Handle Android audio routing, lifecycle, and call notifications.

### LiveKit SFU

-   Real-time audio/video transport.
-   Participant connections.
-   Publishing and subscribing to media tracks.
-   Screen sharing.
-   AI agent media participation.
-   Room and track events.

### FastAPI backend

-   Authentication and authorization.
-   Meeting creation and lifecycle.
-   Participant and invitation management.
-   Agent catalog and agent invocation.
-   LiveKit access-token generation.
-   Meeting metadata and history.
-   Permission checks and tool authorization.
-   APIs for transcripts, summaries, and action items.

### Python AI workers

-   Join LiveKit rooms as AI participants.
-   Subscribe to selected audio/video tracks.
-   Perform speech-to-text and relevant perception.
-   Invoke LLMs and tools.
-   Publish generated speech/audio into the room.
-   Report agent state and task results.

### LangGraph orchestrator

-   Route requests to specialist agents.
-   Coordinate agent-to-agent tasks.
-   Maintain shared meeting/task state.
-   Prevent duplicate or conflicting actions.
-   Apply approval and permission rules.
-   Decide which agent is allowed to speak.

## 4. Why LiveKit SFU for every call

The product may start with a 1-to-1 call, but a user can invite another
person or an AI agent at any time.

Using P2P initially would require a transition from P2P to SFU when
additional participants join. That introduces migration complexity and
the risk of interrupting an active call.

The agreed initial approach is therefore:

-   All calls use LiveKit SFU, including 1-to-1 calls.
-   A human or AI participant joins the same LiveKit room.
-   No P2P-to-SFU migration is needed.
-   Optimize infrastructure cost later based on measured usage.

This is a deliberate simplicity and product-capability trade-off.
Self-host LiveKit during development and evaluate VPS costs before
production.

## 5. Example: adding an AI agent to an active call

Scenario: Alice and Bob are already in a LiveKit meeting. Alice selects
**Add AI Agent** and chooses Meeting Assistant.

Expected flow:

1.  Android app calls the FastAPI endpoint to add the selected agent.
2.  Backend authenticates Alice and checks meeting permissions.
3.  Backend creates an agent job or assigns an available worker.
4.  Backend supplies the worker with the room identity, scoped
    credentials, and agent configuration.
5.  The Python agent joins the existing LiveKit room as a distinct
    participant.
6.  The agent subscribes to the permitted participant audio tracks.
7.  It transcribes and processes the conversation.
8.  When appropriate, it publishes generated audio into the room.
9.  Android receives the participant-connected event and displays the
    agent.
10. The agent can hand off research or action-item work to other agents
    through the orchestrator.

Do not expose LiveKit API secrets in the Android application. The
backend should generate short-lived, room-scoped participant tokens.

## 6. Agent communication model

Do not let every agent independently run a full transcription and LLM
pipeline for the same meeting by default.

Preferred initial model:

``` text
Human audio tracks
       |
       v
Shared transcription / meeting context
       |
       v
Agent orchestrator (LangGraph)
       |
       +------> Meeting Assistant
       |
       +------> Research Agent
       |
       +------> Task Agent
       |
       v
Shared meeting state / approved actions
```

Use a shared transcript/context stream for ordinary meeting
understanding. Allow specialist agents to subscribe to raw audio or
video only when their task requires it.

The orchestrator should control: - Which agent receives a task. -
Whether an agent can speak. - Whether an action requires human
approval. - How agent results are shared. - How duplicate responses and
agent interruptions are prevented.

## 7. Proposed Android project structure

Start with a modular, feature-oriented structure. Avoid creating too
many Gradle modules before there is a real need; the following is a
logical organization that can be split into modules incrementally.

``` text
ai-meeting-android/
|
+-- app/
|
+-- core/
|   +-- common/
|   +-- network/
|   +-- database/
|   +-- designsystem/
|   +-- navigation/
|
+-- feature/
|   +-- authentication/
|   +-- home/
|   +-- meetings/
|   +-- participants/
|   +-- agents/
|   +-- chat/
|   +-- meeting-summary/
|
+-- domain/
|   +-- models/
|   +-- repositories/
|   +-- usecases/
|
+-- data/
|   +-- remote/
|   +-- local/
|   +-- repositories/
|
+-- backend/
    +-- app/
    |   +-- api/
    |   +-- auth/
    |   +-- meetings/
    |   +-- participants/
    |   +-- agents/
    |   +-- orchestration/
    |
    +-- workers/
        +-- meeting_assistant/
        +-- research_agent/
        +-- task_agent/
```

Suggested Android features/screens: - Sign in / sign up. - Home and
recent meetings. - Create meeting / join meeting. - Video call screen. -
Participant grid and participant list. - Call controls: mute, camera,
speaker, leave. - Agent catalog and agent selection. - Agent details and
permissions. - Meeting chat. - Transcript, summary, decisions, and
action items.

## 8. Local development and deployment strategy

The user wants to minimize infrastructure costs. Start with local
development and do not require LiveKit Cloud.

### Local development

``` text
Developer laptop
|
+-- Android Studio
|   +-- Android app / emulator
|
+-- Docker Compose
|   +-- LiveKit server
|   +-- FastAPI
|   +-- PostgreSQL
|   +-- Redis (only if needed)
|
+-- Python processes
    +-- LiveKit agent worker(s)
```

Use two physical Android devices where possible for realistic call
testing. An emulator and a physical device can also be used, but verify
camera, microphone, and network behavior.

**Networking note:** `localhost` on a physical Android device refers to
the device, not the developer laptop. Use the laptop's LAN IP address
for device testing, and configure firewall and LiveKit advertised
addresses/ports correctly. Localhost-only tests do not validate public
NAT traversal.

### Later VPS deployment

Move the same services to a VPS using Docker and environment-specific
configuration. Production requires: - A domain and TLS. - Public IP and
correct LiveKit advertised IP configuration. - Required UDP/TCP firewall
ports. - TURN configuration for restrictive networks where needed. -
Secure token generation and secret management. - Monitoring, logs,
backups, and resource/bandwidth monitoring.

Do not assume a single small VPS will support a particular number of
concurrent video participants. Load-test and measure CPU, egress
bandwidth, packet loss, and room usage before sizing production
infrastructure.

## 9. Implementation roadmap

Build and validate one capability at a time.

  -----------------------------------------------------------------------
  Phase                   Deliverable             Acceptance criteria
  ----------------------- ----------------------- -----------------------
  1                       Android project         App builds; Compose
                          foundation              navigation and basic
                                                  theme work

  2                       Backend foundation      FastAPI starts; health
                                                  endpoint and
                                                  configuration work

  3                       Local LiveKit           Self-hosted LiveKit
                                                  runs locally; backend
                                                  can issue room tokens

  4                       1-to-1 call             Two Android clients can
                                                  join the same room and
                                                  exchange audio/video

  5                       Call lifecycle          Mute, camera toggle,
                                                  leave, reconnect, and
                                                  participant events work

  6                       Group calling           Three or more human
                                                  participants can join
                                                  and see/hear each other

  7                       First AI participant    Python Meeting
                                                  Assistant joins the
                                                  same room

  8                       Listen and transcribe   Agent receives
                                                  permitted audio and
                                                  produces a transcript

  9                       AI voice response       Agent can publish
                                                  speech into the meeting
                                                  when addressed

  10                      Multi-agent workflow    Orchestrator delegates
                                                  work to Research and
                                                  Task agents

  11                      Meeting artifacts       Transcript, summary,
                                                  decisions, and action
                                                  items are stored and
                                                  displayed

  12                      Production readiness    Test mobile network
                                                  changes, background
                                                  behavior, permissions,
                                                  security, and VPS
                                                  deployment
  -----------------------------------------------------------------------

### First milestone to prioritize

Two Android devices join a locally hosted LiveKit room, can see and hear
each other, and can leave cleanly.

Do not start with multiple AI agents. First prove the media architecture
and Android call lifecycle.

## 10. Important engineering considerations

### Android lifecycle and permissions

-   Request camera and microphone permissions at the point of use.
-   Handle permission denial and revocation.
-   Implement the appropriate foreground service behavior for ongoing
    calls.
-   Test audio focus, Bluetooth headsets, wired headsets, speakerphone,
    and device rotation.
-   Verify current Android foreground-service and background execution
    requirements.

### Mobile network reliability

-   Test Wi-Fi to cellular transitions.
-   Handle temporary disconnections and reconnection.
-   Provide clear reconnecting/poor-network UI.
-   Test on physical devices and different networks.
-   Configure TURN for production connectivity where required.

### Media and privacy

-   Make it visible when an AI agent is listening or recording.
-   Obtain appropriate participant consent before transcription or
    recording.
-   Apply room-level and participant-level access control.
-   Limit agent subscriptions to tracks they need.
-   Define retention and deletion policies for transcripts and
    recordings.

### AI behavior

-   Prevent agents from speaking over humans.
-   Use turn detection and interruption handling.
-   Add rate limits and tool permissions.
-   Require human confirmation for consequential external actions.
-   Keep agent execution asynchronous so slow tools do not block the
    media path.

## 11. Open decisions --- do not assume these are finalized

These need to be decided during product discovery or implementation:

1.  Minimum Android version and supported device range.
2.  Whether meetings are invite-only, link-joinable, or both.
3.  Maximum participants per room for the MVP.
4.  Whether screen sharing is part of the first release.
5.  Which STT, LLM, and TTS providers to use.
6.  Whether calls are recorded, and how long transcripts are retained.
7.  Whether AI agents can speak proactively or only when invoked.
8.  Which external tools (calendar, task tracker, web search, etc.) are
    supported first.
9.  Authentication provider and account model.
10. Expected concurrent rooms and participants for initial deployment.

## 12. Instructions for Claude

Act as a senior Android, real-time communications, and AI systems
engineer.

When helping implement this project:

-   Treat this handoff as the current set of agreed decisions.
-   Keep the product Android-only: Kotlin and Jetpack Compose. Do not
    introduce iOS, KMP, Compose Multiplatform, or React Native unless
    explicitly requested.
-   Use LiveKit SFU for all calls, including 1-to-1 calls. Do not
    introduce P2P-to-SFU migration in the initial architecture.
-   Keep the LiveKit media plane, FastAPI application backend, and
    Python AI workers logically separate.
-   Prefer official LiveKit Android and Agents SDKs and verify current
    APIs against official documentation before coding. Do not invent SDK
    method names.
-   Keep secrets on the backend. The Android app must never contain
    LiveKit API secrets or privileged agent credentials.
-   Use clean boundaries, testable interfaces, structured concurrency,
    and lifecycle-aware Android components.
-   Avoid premature microservices and unnecessary infrastructure. Begin
    with a local Docker Compose setup and a modular backend.
-   Do not over-engineer multi-agent orchestration before a single AI
    participant works end to end.
-   Explain architectural trade-offs and identify deployment or
    bandwidth costs before recommending paid infrastructure.
-   Implement incrementally, with runnable code and tests for each
    milestone.
-   Before changing an agreed architectural decision, explain the reason
    and trade-offs.

**Immediate next task:** Propose a concrete repository setup and Phase 1
implementation plan for the Android app, FastAPI backend, and locally
hosted LiveKit server. Include current official setup documentation and
exact commands, but do not begin implementing unrelated product
features.
