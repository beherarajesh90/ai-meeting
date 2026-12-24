# Repo and workflow

How the repository is laid out, how the two of you work in it, and how to run everything locally. Product and architecture are in the [design doc](superpowers/specs/2026-12-22-ai-meeting-platform-design.md). The repo, the CI workflow and the compose file exist.

Labels: Proposed means drafted here and open to change. Verify means check current docs before relying on it.

## 1. Layout

One monorepo (Agreed).

```text
quorum/
  android/              Gradle project (see android guide)
  backend/              FastAPI app and migrations
  agents/               LiveKit agent workers and the orchestrator
  contracts/
    openapi.yaml        exported by the backend, committed
    realtime/           JSON Schema for real-time messages
    examples/           one example per response and message type
  infra/
    compose/            docker-compose, LiveKit config, env templates
    scripts/            helper scripts for local setup
  docs/
    contracts.md
    android-guide.md
    backend-guide.md
    repo-and-workflow.md
    roadmap.md
    decisions/          short notes for choices made along the way
    superpowers/specs/  the design doc
  .github/
    workflows/
    CODEOWNERS
    pull_request_template.md
  .gitattributes
  .editorconfig
  README.md
```

The two original files, `claude_handoff_ai_meeting_platform.md` and anything else at the top level now, move into `docs/` or stay as archive when the repo is created.

### Who owns what

| Path | Owner | Notes |
|---|---|---|
| `android/` | Android dev | |
| `backend/`, `agents/` | Backend dev | |
| `contracts/`, `docs/contracts.md` | Both | Every change is approved by the other person. |
| `infra/` | Both | Backend dev leads, Android dev reviews the local run steps because they use them too. |
| `docs/` | Whoever changes the thing the doc describes | Each fact lives in one file and other files link to it. |

## 2. Step zero: create the repository

None of this has been done. It is the first task of milestone M0 and is done by hand:

1. Create the Git repository and the GitHub remote.
2. Add `.gitattributes` and `.editorconfig` first, because both developers use Windows and line endings will otherwise cause noisy diffs.
3. Add a README that links to the docs.
4. Add the `.gitignore` entries for Android, Python, IDE files and `.env`.
5. Turn on branch protection for `main` as described in section 3.
6. Commit the docs.

## 3. Branches, commits and pull requests

| Rule | Detail |
|---|---|
| Model | Trunk-based. `main` is always working. Branches are short-lived, a few days at most. |
| Branch names | `<area>/<short-topic>`, for example `android/call-controls`, `backend/meeting-tokens`, `contracts/approval-decision`. |
| Commit messages | `area: summary` in the imperative, where area is `android`, `backend`, `agents`, `contracts`, `infra` or `docs`. |
| Merge method | Squash merge, so `main` reads as one line per change. |
| Pull request size | Small. If a pull request needs more than 20 minutes to review, split it. |
| Review | One approval from the other developer. Because the author cannot approve their own pull request, the other person always reviews. |
| Pull request template | What changed, how it was tested, which contract files changed, screenshots for Android UI. |
| Definition of done | Tests pass, docs updated if behavior or contract changed, no secrets, and the milestone's acceptance step still works. |

### CODEOWNERS and branch protection

A first idea is to make each person the sole owner of their folder and require code owner review. That deadlocks on a two-person team, because the owner cannot approve their own pull request and nobody else is an owner. Also, listing two owners on one line only requires one of them, not both.

Use this instead (Proposed):

```text
# .github/CODEOWNERS (handles are placeholders)
*            @android-dev @backend-dev
/contracts/  @android-dev @backend-dev
```

Branch protection on `main`:

- Require a pull request with one approval, and dismiss stale approvals on new commits.
- Require code owner review. With both people listed on every path, the author's partner is always eligible.
- Require the `ci-gate` status check from section 4 and nothing else.
- Require branches to be up to date before merging.
- No direct pushes, no force pushes.

For a contract change, the author already agrees by writing it and the other developer approves, so both sides have signed off. If you want a stricter check later, add a label requirement for the `contracts` label.

## 4. CI

Plan: GitHub Actions. Required status checks from a workflow that is skipped by path filters stay "pending" forever and block the merge. So avoid per-folder required workflows.

Use one workflow, `ci.yml`, that always runs on every pull request, with this shape (Proposed):

| Job | Runs when | What it does |
|---|---|---|
| `changes` | always | Detects which folders changed and outputs flags. Verify the path-filter action choice and pin it. |
| `android` | `android/` or `contracts/` changed | Lint, unit tests, build debug APK, regenerate client from the contract and compile. |
| `backend` | `backend/`, `agents/` or `contracts/` changed | Ruff, type check, tests with a Postgres service, migrations from clean, OpenAPI export. |
| `contracts` | `contracts/` or `backend/` changed | Export OpenAPI from the backend and fail if it differs from the committed file. Validate every example against its schema. |
| `ci-gate` | always, after the others, using `if: always()` | Fails if any needed job failed or was cancelled, and passes if jobs were skipped. This is the one required check. |

Slow LiveKit integration tests run on a schedule or on demand, not on every pull request.

## 5. Contract workflow

1. Stub first. For every new or changed route, the backend developer writes the Pydantic models and a stub route that returns the example data with no logic, and opens a contract pull request with the exported `openapi.yaml` and the examples before building the real route. Android generates its client from that, so it never waits for the real implementation. The exported file comes from code, so it cannot disagree with the backend. The backend CI job exports it again and fails if the committed file is out of date.
2. The author commits the exported file and updates the examples in the same pull request.
3. The Android CI job regenerates the client from the committed file and compiles. A breaking change fails there.
4. Real-time messages are changed by editing the JSON Schema under `contracts/realtime/` and the examples, with the same two checks.
5. Android works against `contracts/examples/` through fake repositories until the real route exists (see the [Android guide](android-guide.md)).

Details of the shapes are in [contracts](contracts.md).

## 6. Local setup

### Tools

| Tool | Notes |
|---|---|
| Git | Set `core.autocrlf` as the `.gitattributes` expects. |
| Android Studio (current stable), JDK 17 | Android dev. |
| Python 3.12 and `uv` | Backend dev. |
| Docker Desktop | Runs LiveKit and PostgreSQL. |
| LiveKit command-line tool | For test tokens and room inspection. |
| Two Android phones | Strongly preferred. |

### What `docker compose up` runs

| Service | Purpose | Notes |
|---|---|---|
| `livekit` | SFU | Keys come from `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` in `.env` through `LIVEKIT_KEYS`, so the server and the backend always match. Config file mounted from `infra/compose/`. |
| `postgres` | Database | Named volume. Published on host port 5433 (`POSTGRES_HOST_PORT`) so it does not clash with a PostgreSQL already on 5432. |
| `backend` (compose profile) | FastAPI | Built from `backend/Dockerfile`. Reads the same `.env`, applies migrations when it starts, and listens on port 8000 on every interface so phones can reach it. Start with `docker compose --profile backend up -d --build`. |

Redis is not included. Nothing in the first release needs it (design doc, section 14).

The Android developer runs the backend from the compose profile, so no Python install is needed. The backend developer usually runs it on the host as a normal Python process instead, so breakpoints and reload work, and stops the profile first to free the port. Agent workers get an `agents` compose profile and a Dockerfile in M5, when the first agent appears, so the Android developer can run them with no Python. Setting `AGENT_PROVIDERS=fake` makes the hub use scripted fake STT, LLM and TTS with no keys, no GPU and no model downloads, which is enough to test the agent UI. Real providers use hosted free tiers through keys in `.env`. Local speech models are optional, and no acceptance test requires them.

### Environment files

`infra/compose/.env.example` lists every variable with a harmless value, and sets `APP_ENV=dev`. The backend refuses the placeholder secrets unless `APP_ENV=dev`, so a copy of the example cannot run anywhere else by accident. PostgreSQL is published on `127.0.0.1` only. Each developer copies it to `.env`, which is git-ignored. Variables include the LiveKit URL and keys, the database URL, the JWT secret, the internal service token, and provider API keys. A pull request that adds a variable also updates the example file.

### Networking checklist

This is where most first-day problems come from.

1. `localhost` on a phone is the phone. The app must use the laptop's LAN address, for example `http://192.168.1.20:8000` for the API and `ws://192.168.1.20:7880` for LiveKit. The Android emulator reaches the host at `10.0.2.2`.
2. Keep phone and laptop on the same Wi-Fi network. Guest networks and some office networks isolate devices from each other.
3. The LiveKit server binds to all interfaces so phones can reach it. Verify the right config key in the current docs.
4. LiveKit advertises an address to clients for media. In Docker on Windows this address is often the container's internal one, which phones cannot reach. Set the advertised address to the laptop's LAN IP in the LiveKit config. A reported pitfall: a node IP flag can be ignored when `use_external_ip` is also enabled in the config file. Verify against your server version's logs.
5. Prefer a single UDP port for media in development instead of mapping the default range, which is large and awkward in Docker Desktop. One fixed UDP port is a documented option. If a UDP port range is set at the same time, the single port wins.
6. Windows firewall: allow inbound TCP 7880 (signal), TCP 7881 (media over TCP) and the chosen UDP port, plus TCP 8000 for the API, for the private network profile.
7. If media will not flow from containers on Windows even with the above, run the LiveKit server as a native Windows or WSL process during development and keep only PostgreSQL in Docker. Document whichever works in `infra/`.
8. LAN tests do not prove NAT traversal. TURN and a public address are a deployment task (M12).
9. LiveKit has two addresses. Phones use `ws://<laptop LAN IP>:7880`. The backend and workers use `ws://localhost:7880` when running on the host, or `ws://livekit:7880` inside compose. Keep them as two settings (for example `LIVEKIT_URL_PUBLIC` and `LIVEKIT_URL_INTERNAL`). The `join-token` response always returns the public one.
10. LiveKit sends webhooks to the backend. From inside the LiveKit container, a backend running on the host is reachable at `host.docker.internal` on Docker Desktop, and a backend in compose is reachable by its service name. Set the webhook URL in the LiveKit config to match. Verify the host name on your setup.

Android debug builds need cleartext traffic allowed for LAN addresses only, through a debug network security config. Release builds must not allow it.

### First-day smoke test

1. `docker compose up`, check LiveKit and PostgreSQL are healthy.
2. Create a token with the LiveKit CLI for two identities in one room.
3. Join from the Android app on two phones using those tokens.
4. Confirm video and audio both ways and a clean leave.

If this passes, milestone M2 is mostly unblocked on the Android side before the backend issues real tokens.

## 7. Working agreement (Proposed)

- A 15-minute sync twice a week and a written note after each, in `docs/decisions/` when a choice was made.
- Each milestone in the [roadmap](roadmap.md) has an Android list and a backend list of tick boxes. Take the next open item from your list, tick it in the pull request that finishes it, and use the acceptance test as the integration test.
- If you are blocked on the other side, use a fake (see both guides) instead of waiting, and raise the contract question the same day.
- Do not change an agreed decision without a short note saying why, as the handoff already asks.
- Review the other person's pull requests within one working day.

## 8. Deployment later (outside the first release)

Move the same compose services to a VPS with a domain, TLS, a public IP and correct advertised address, firewall rules for the required TCP and UDP ports, TURN for restrictive networks, secret management, backups, monitoring and bandwidth limits. Do not assume a particular number of simultaneous video participants. Measure CPU, outbound bandwidth and packet loss first. This is milestone M12.
