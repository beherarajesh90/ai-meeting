# AI meeting platform

An Android video meeting app where people can invite AI agents into a live call. The agents join as visible participants, listen, answer when addressed, hand work to each other, and ask a human for approval before they act. It is a portfolio project for two developers, one on Android and one on the backend and agents.

Status: early. Milestones M0 and M1 are in progress. Read the docs before changing anything.

## Where to start

Start with [docs/README.md](docs/README.md). The design is in [docs/superpowers/specs/2026-12-22-ai-meeting-platform-design.md](docs/superpowers/specs/2026-12-22-ai-meeting-platform-design.md), the work order is in [docs/roadmap.md](docs/roadmap.md), and the way you work in this repo is in [docs/repo-and-workflow.md](docs/repo-and-workflow.md).

## Layout

| Folder | What it holds | Owner |
|---|---|---|
| `android/` | The Android app | Android developer |
| `backend/` | FastAPI backend | Backend developer |
| `agents/` | LiveKit agent workers and the orchestrator | Backend developer |
| `common/` | Python code shared by `backend/` and `agents/` | Backend developer |
| `contracts/` | OpenAPI file, real-time message schemas, examples | Both |
| `infra/` | Docker Compose, LiveKit config, helper scripts | Both |
| `docs/` | Design, guides, roadmap, decision notes | Both |

## Run the local stack

Copy `infra/compose/.env.example` to `infra/compose/.env`, then see [infra/README.md](infra/README.md).
