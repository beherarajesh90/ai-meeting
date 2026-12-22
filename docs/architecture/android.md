# Android architecture

How the Android app is put together: modules, layers, how state flows to the screen, and how the call is kept alive. Screens and their states, polling rules, the device checklist and working-before-the-backend are in the [Android guide](../android-guide.md). The system around the app is in [system architecture](system.md). API and message shapes are in [contracts](../contracts.md).

Labels: Agreed means decided in the handoff. Proposed means a call made while drafting. Verify means check against official docs before building on it. Do not write LiveKit SDK calls from memory.

## 1. Stack choices

Kotlin, Jetpack Compose, Clean Architecture with MVVM and one-way data flow, Hilt, Room, coroutines and Flow (all Agreed). Proposed: Retrofit with OkHttp and kotlinx.serialization, with the client generated from `contracts/openapi.yaml`, minimum SDK 26, Gradle with a version catalog.

## 2. Module structure (Proposed)

The handoff listed `core`, `feature`, `domain` and `data` side by side. Layers shared across all features pull features together, so each feature module here holds its own layers.

```text
android/
  app/                    application class, navigation host, Hilt setup
  core/
    common/               result types, dispatchers, time, small utilities
    network/              OkHttp, auth interceptor, token refresh, generated API client
    database/             Room database, DAOs shared by features
    designsystem/         theme, typography, shared composables
    livekit/              CallSession wrapper around the LiveKit Room
  feature/
    auth/                 sign in, sign up, session storage
    meetings/             home, create, join, history
    call/                 call screen, controls, participants, foreground service
    agents/               catalog, add and remove, agent tiles
    transcript/           live transcript, artifacts screen
    approvals/            approval cards
```

Each feature module holds `ui/` (composables and ViewModels), `domain/` (models, repository interfaces, use cases) and `data/` (repository implementations, mappers, Room entities). Start with fewer Gradle modules and split later. On day one `app`, `core:network`, `core:livekit`, `core:designsystem` and `feature:*` is enough, and `core:common` and `core:database` can begin as packages.

```mermaid
flowchart TD
    app --> fauth[feature:auth]
    app --> fmeetings[feature:meetings]
    app --> fcall[feature:call]
    app --> fagents[feature:agents]
    app --> ftranscript[feature:transcript]
    app --> fapprovals[feature:approvals]

    fauth --> network[core:network]
    fmeetings --> network
    fmeetings --> database[core:database]
    fcall --> livekit[core:livekit]
    fcall --> design[core:designsystem]
    fagents --> network
    fagents --> livekit
    ftranscript --> network
    ftranscript --> database
    ftranscript --> livekit
    fapprovals --> network
    fapprovals --> livekit

    network --> common[core:common]
    database --> common
    livekit --> common
    design --> common
```

Features do not depend on each other. If two features need the same thing, it moves down into a `core` module. Navigation between features goes through `app`.

## 3. Layers inside a feature

```mermaid
flowchart LR
    subgraph UI["ui"]
        SCREEN[Composable screen]
        VM[ViewModel<br/>one immutable UiState,<br/>one effect stream]
    end
    subgraph DOMAIN["domain (pure Kotlin)"]
        UC[Use cases]
        REPO[Repository interfaces]
        MODEL[Domain models]
    end
    subgraph DATA["data"]
        IMPL[Repository implementations]
        API[Retrofit API]
        ROOM[Room DAOs]
        CS[CallSession]
    end
    SCREEN --> VM --> UC --> REPO
    IMPL -. implements .-> REPO
    IMPL --> API
    IMPL --> ROOM
    IMPL --> CS
```

Dependency rule: `ui` depends on `domain`, `data` depends on `domain`, and nothing in `domain` imports Android or networking classes. Only domain models cross a module boundary. Mappers turn generated API models and Room entities into domain models inside `data`.

## 4. Where the screen's state comes from

Several sources feed one screen, and the ViewModel turns them into a single `UiState`.

```mermaid
flowchart LR
    REST[REST responses] --> REPOS[Repositories]
    ROOMDB[(Room cache)] <--> REPOS
    LKEV[LiveKit room events and participant attributes] --> CALLSESSION[CallSession]
    MSG[Real-time messages<br/>validated and filtered] --> CALLSESSION
    POLL[Polling and catch-up<br/>agents, approvals, artifacts] --> REPOS
    REPOS --> UC[Use cases]
    CALLSESSION --> UC
    UC --> VM[ViewModel combines flows]
    VM -- "StateFlow of UiState" --> UI[Compose screen]
    UI -- "user intents" --> VM
```

Rules that keep this predictable:

- Real-time messages are hints. The record comes from REST, and the app polls where the [contracts](../contracts.md) say so, so the screen is right even if the hub is dead.
- Room is the single source for lists that must work offline (meeting history, transcript, artifacts). The UI reads from Room, and repositories refresh Room from REST.
- A message is accepted only if its sender is an `agent_` or `hub_` identity, its meeting id matches the current meeting, and its type is known. This check lives in `CallSession`, in one place.
- Composables hold no logic. Every screen state in the [Android guide](../android-guide.md), section 3, has a preview.

## 5. The call

```mermaid
flowchart TB
    subgraph Process["App process"]
        UI[Call screen<br/>feature:call]
        VM[CallViewModel]
        SVC["CallService<br/>(foreground service,<br/>camera and microphone types)"]
        CS["CallSession<br/>(core:livekit)"]
        AUDIO[Audio routing<br/>speaker, earpiece, headset, Bluetooth]
        NOTIF[Ongoing call notification<br/>return and leave actions]
        ROOM[LiveKit Room]
    end
    UI --> VM --> CS
    SVC --> CS
    SVC --> NOTIF
    CS --> ROOM
    CS --> AUDIO
```

`CallSession` is the only class that touches the LiveKit `Room`. It exposes Flows for connection state, participants (identity, display name, role, muted, video on, speaking, agent state), local mic and camera state, and decoded incoming messages. It exposes functions to connect, disconnect, and toggle microphone and camera. This is the seam for tests and for the fake mode.

Ownership (Proposed): `CallSession` is a Hilt singleton whose lifetime is started and stopped by `CallService`, not by an Activity. The screen can then be rotated or destroyed without dropping the call. Verify the exact SDK calls and the audio handling it provides, then write what is missing.

Call connection states the UI must render:

```mermaid
stateDiagram-v2
    [*] --> Connecting
    Connecting --> Connected
    Connecting --> Disconnected: failed
    Connected --> Reconnecting: transport lost
    Reconnecting --> Connected: recovered, run catch-up
    Reconnecting --> Disconnected: gave up
    Connected --> Disconnected: user leaves
    Connected --> Ended: LiveKit disconnect and GET meeting says ended
    Disconnected --> [*]
    Ended --> [*]
```

A poor-network indicator is a separate flag on `Connected`, not a state. After any reconnect the app runs the catch-up routine from [contracts](../contracts.md), section 4: buffer messages, fetch agents, transcript and pending approvals, read attributes, then apply the buffer.

Foreground service rules to verify before writing the service (Android 14 and 15): the service must declare its types, camera and microphone each need their own permission plus the matching runtime permission, and a camera or microphone service cannot be started from the background. So the service starts from the visible call screen, after permissions are granted.

## 6. Authentication and networking

```mermaid
sequenceDiagram
    participant UI
    participant Repo
    participant OkHttp
    participant Auth as Authenticator
    participant API
    UI->>Repo: request
    Repo->>OkHttp: call with access token
    OkHttp->>API: HTTP
    API-->>OkHttp: 401
    OkHttp->>Auth: authenticate
    Auth->>API: POST /auth/refresh (once, serialized)
    API-->>Auth: new tokens
    Auth->>OkHttp: retry with new token
    OkHttp-->>Repo: response
    Note over Auth: if refresh fails, clear tokens and sign out
```

Tokens live in encrypted storage, not Room. Refresh is serialized so parallel `401` responses trigger one refresh. Error bodies follow the shape in [contracts](../contracts.md), and the app maps the `code` to its own user text.

## 7. Concurrency

- `viewModelScope` for screen work, collected in Compose with lifecycle awareness.
- Dispatchers come from an injected provider, so tests can replace them.
- `CallSession` runs on its own scope tied to `CallService`. It exposes cold Flows to ViewModels and never exposes mutable state.
- Polling jobs start and stop with the screen state that needs them (for example, agents are polled only while one is `requested` or `starting`).
- No `GlobalScope`. Every coroutine has an owner.

## 8. Testing seams

| Seam | Real | Fake |
|---|---|---|
| Repositories | Retrofit and Room | In-memory, backed by `contracts/examples/` |
| `CallSession` | LiveKit `Room` | Scripted participants and messages |
| Clock and dispatchers | System | Test dispatcher and clock |
| Agents before the hub exists | Real hub | A script that connects as an `agent_` identity and sends messages |

The levels of testing and the device checklist are in the [Android guide](../android-guide.md), sections 8 and 9.
