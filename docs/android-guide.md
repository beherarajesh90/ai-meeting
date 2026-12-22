# Android guide

For the Android developer. It covers the structure of the app, the screens, how to run the call, how to work before the backend exists, and what to test. Product intent is in the [design doc](superpowers/specs/2026-12-22-ai-meeting-platform-design.md). API and message shapes are in [contracts](contracts.md) and are not repeated here.

Labels: Proposed means drafted here and open to change. Verify means check the current official docs before building on it. Do not write LiveKit SDK calls from memory.

## 1. Stack

| Area | Choice | Status |
|---|---|---|
| Language and UI | Kotlin, Jetpack Compose | Agreed |
| Architecture | Clean Architecture with MVVM, unidirectional state | Agreed |
| DI | Hilt | Agreed |
| Local database | Room | Agreed |
| Networking | Retrofit, OkHttp, kotlinx.serialization, client generated from `contracts/openapi.yaml` | Proposed |
| Async | Kotlin coroutines and Flow, structured concurrency | Agreed in handoff |
| Media | LiveKit Android SDK and its Compose components. The quickstart lists the core artifact and a Compose components artifact and needs JitPack. | Verify current versions |
| Minimum SDK | 26 | Proposed |
| Build | Gradle with a version catalog | Proposed |

The OpenAPI client generator is a choice for you to make in week one. Pick one that supports Retrofit and kotlinx.serialization, run it in a Gradle task, and check generated code is not committed. If the generator causes more pain than it saves, fall back to hand-written DTOs plus a test that decodes every file in `contracts/examples/`. Record the decision in a short note under `docs/decisions/`.

## 2. Module structure

The handoff listed `core`, `feature`, `domain` and `data` side by side. Layers shared across features tend to pull features together, so this guide puts the layers inside each feature (Proposed).

```text
android/
  app/                    application class, navigation host, Hilt setup
  core/
    common/               result types, dispatchers, time, small utilities
    network/              OkHttp, auth interceptor, token refresh, generated API client
    database/             Room database, DAOs shared by features
    designsystem/         theme, typography, shared composables
    livekit/              CallSession wrapper around the LiveKit Room (see section 4)
  feature/
    auth/                 sign in, sign up, session storage
    meetings/             home, create, join, history
    call/                 call screen, controls, participants, foreground service
    agents/               catalog, add and remove, agent tiles
    transcript/           live transcript, artifacts screen
    approvals/            approval cards
```

Each feature module has `ui/` (composables and ViewModels), `domain/` (models, repository interfaces, use cases) and `data/` (repository implementations, mappers, Room entities). Only `domain` models cross module boundaries. Start with fewer Gradle modules and split more later: `app`, `core:network`, `core:livekit`, `core:designsystem` and `feature:*` is enough on day one, and `core:common` and `core:database` can start as packages.

Dependency rule: `ui` depends on `domain`, `data` depends on `domain`, and nothing in `domain` imports Android or networking classes.

## 3. Screens and states

| Screen | State it must handle | Notes |
|---|---|---|
| Sign in and sign up | idle, loading, field errors, wrong password, offline | Tokens go in encrypted storage. |
| Home | loading, empty, list, error | Recent meetings from Room first, then refresh from the API. |
| Create and join | idle, loading, invalid code, meeting ended, meeting full | Join accepts a typed code or a deep link carrying it. |
| AI notice | shown before connecting when `ai_notice.transcription_active` is true | Remember the user's acknowledgement per meeting. |
| Pre-join | camera and microphone preview, permission denied, permission granted | Ask for permissions here, at the point of use. |
| Call | connecting, connected, reconnecting, poor network, disconnected, ended by host | The main screen. Details in section 4. |
| Participant grid and list | humans and agents, speaking, muted, video off | Agents get an AI badge and a state label from `app.agent_state`. |
| Agent catalog and add sheet | loading, list, adding, failed with retry | Host only. Members see agents but not the add button. |
| Agent tile | requested, starting, active, thinking, speaking, failed | A short activity line from `agent.activity`. |
| Transcript | empty, live partial text, final lines, gap fetching | Newest line pinned. Speaker names and agent badges. |
| Approval card | pending, deciding, approved, rejected, expired | Show the backend `summary` text only. |
| Artifacts | none, generating, ready | Summary, decisions and action items for a meeting. Cached in Room. |

Every screen has a ViewModel that exposes one immutable UI state and one event stream for one-off effects. Keep composables free of logic and previewable with fake state.

## 4. The call

### CallSession

Wrap the LiveKit `Room` in a `CallSession` in `core:livekit`. The call UI and ViewModels talk to `CallSession`, never to the SDK directly. This gives one place to adapt to SDK changes, and lets tests and the fake mode (section 7) swap in a fake.

`CallSession` exposes, as Flows: connection state, the list of participants (identity, display name, role, muted, video on, speaking, agent state), the local mic and camera state, and incoming real-time messages already decoded and filtered by sender (see the sender rule in [contracts](contracts.md)). It exposes functions to connect, disconnect, and toggle microphone and camera.

Decode and validate in one place: only messages from identities starting with `agent_` or `hub_`, matching the current meeting id, with a known `type`. Everything else is dropped silently.

### Foreground service and background rules

A call that continues when the user leaves the app needs a foreground service. The Android docs say:

- From Android 14, a foreground service must declare a type in the manifest, and camera and microphone types each need their own permission and the matching runtime permission.
- A service that uses the camera or microphone cannot be started while the app is in the background, with a few narrow exceptions.

So: start the call service from the visible call screen, after permissions are granted, and before the user can leave. Declare the types you actually use (microphone and camera). Test what happens when the user turns the camera off and backgrounds the app. Verify the current rules for Android 14 and 15 before writing the service, and test on at least one device per major version.

Show an ongoing-call notification with the meeting name, a return action and a leave action.

### Audio routing

Handle speaker, earpiece, wired headset and Bluetooth headset, including a headset connecting or disconnecting mid-call, and audio focus loss from phone calls or other apps. The LiveKit SDK has audio handling support. Verify what it provides and what you must write. Provide a simple route picker in the call controls.

### Reconnection

Show distinct states for reconnecting and for poor network. After a reconnect, run the catch-up steps listed in [contracts](contracts.md), section 4. If the app process was killed, the user returns to the home screen and rejoins through the normal flow.

### Polling and hints

Real-time messages are hints. Poll as well, so the app is right even if the hub is dead (see [contracts](contracts.md), section 4):

| What | When | Interval |
|---|---|---|
| `GET /meetings/{id}/agents` | while any agent is `requested` or `starting`, and on any agent participant disconnect | 3 seconds |
| `GET /meetings/{id}/approvals?status=pending` | while a meeting is live | 5 seconds |
| `GET /meetings/{id}/artifacts` | while its status is `generating` | 3 seconds |
| `GET /meetings/{id}` | on any LiveKit disconnect, to see if the meeting ended | once |

Treat an approval whose `expires_at` has passed as expired without waiting for the server.

### Permissions

Ask for camera and microphone at the pre-join screen. Handle denial, permanent denial (link to settings), and revocation while in a call (end video or audio cleanly and say why). A user can join with both off.

## 5. Data and caching

Room holds: the signed-in user, the list of recent meetings, and per meeting the artifacts and the last transcript the user saw. The API is still the record. Transcript caching exists so that the history screen opens instantly and the live view can ask only for `after_seq`.

When a meeting shows `data_deleted_at`, delete its local transcript and artifacts. Use `updated_since` on the meetings list to sync cheaply.

Tokens (access and refresh) live in encrypted storage, not Room. The OkHttp authenticator refreshes the access token on a `401` once, then signs the user out if refresh fails.

## 6. Security

- No LiveKit secret or API key in the app, ever. The app only holds a short-lived room token from `join-token`.
- Use cleartext (`ws://`, `http://`) only in the debug build type, with a network security config limited to LAN addresses. Release builds use TLS only.
- Do not log tokens or transcript text in release builds.

## 7. Working before the backend exists

You should never wait on the backend. Three layers of fakes, used in order:

1. Fake repositories. Provide in-memory implementations of every repository interface, selectable by a build flavor or a debug setting. They return the example JSON from `contracts/examples/`. Screens and ViewModels can be fully built against these.
2. Real LiveKit with CLI tokens. Run the local LiveKit server from `infra/` and mint test tokens with LiveKit's command-line tool. This is enough to build and test the whole call experience (milestones M2 and M3) with two phones. Verify the CLI flags in the LiveKit docs.
3. Fake agents. To build the participant list and agent tiles before the hub exists, connect a second client (another phone, or a small script that is allowed to be throwaway) under an identity starting with `agent_` that sets `app.agent_state`. A scripted sender of real-time messages from the same identity can feed the transcript and approval UI.

When the backend milestone lands, switch the flavor from fake to real. Contract tests (section 8) catch drift.

## 8. Testing

| Level | What | Tools (Proposed) |
|---|---|---|
| Unit | ViewModels, use cases, mappers, `CallSession` message filtering and reducers | JUnit, Turbine, MockK, coroutine test |
| Contract | Decode every file in `contracts/examples/` into the generated models, and encode back | JUnit |
| UI | Screen composables with fake state: loading, error, agent tiles, approval card | Compose UI test |
| Integration | Retrofit against a mock server for refresh-token behavior | MockWebServer |
| Device | Two real phones against the local server: the manual checklist in section 9 | Manual, written down |

Compose previews are required for every screen state in the table in section 3. They double as a design review tool.

## 9. Device test checklist (run each milestone)

- Two phones join, see and hear each other, and leave cleanly with no leftover notification.
- Toggle mic and camera on both sides. The remote tile updates within a second.
- Kill the app mid-call, reopen, rejoin.
- Switch Wi-Fi to cellular and back. The reconnect banner appears and clears. The call recovers.
- Lock the screen and background the app for two minutes. The call continues and the notification works.
- Connect and disconnect a Bluetooth headset mid-call.
- Rotate the device on the call screen.
- Deny camera, then microphone, then both. Each case is understandable.
- With agents present: AI banner visible, AI notice shown on first join, agent states update, transcript catches up after a reconnect.

## 10. Android-owned deliverables by milestone

The full table is in the [roadmap](roadmap.md). This is a short reminder of what makes the Android side strong for a portfolio: a clean modular Compose app with real state handling, a correct call service across Android versions, thoughtful audio routing, a transcript and approval UI that survives reconnects, and tests that run without a backend.
