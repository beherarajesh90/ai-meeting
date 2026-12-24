# Docs index

Start here. Each fact lives in one file, and the others link to it.

| Read this | When |
|---|---|
| [Design doc](superpowers/specs/2026-12-22-ai-meeting-platform-design.md) | First, both of you. Intent, architecture, flows, data model, open decisions. |
| [Contracts](contracts.md) | Before writing any call between the app and the backend. |
| [Roadmap](roadmap.md) | To pick your next task. Each milestone has tick-box lists for Android, backend and both of you, plus an acceptance test. |
| [System architecture](architecture/system.md) | The whole system: parts, ports, deployment, secrets. |
| [UI design](design/README.md) | Android developer. Mockups for every screen, colors, type and the Compose mapping. |
| [Android architecture](architecture/android.md) | Android developer. Modules, layers, state flow, the call. |
| [Backend architecture](architecture/backend.md) | Backend developer. Processes, LiveKit integration, hub, orchestrator, data relationships. |
| [Repo and workflow](repo-and-workflow.md) | Before creating the repository, and for local setup. |
| [Android guide](android-guide.md) | Android developer. |
| [Backend guide](backend-guide.md) | Backend developer. |

The original vision is in [claude_handoff_ai_meeting_platform.md](claude_handoff_ai_meeting_platform.md). The design doc lists every place it differs from the handoff.

Status: the docs are a draft. The repository, its folder layout, the CI workflow and the local compose stack exist. Application code so far is the health routes and contract stubs from milestone M0. Items marked Proposed are open to change in review, and items marked Verify need checking against official docs before building.
