# 0002: First-day smoke test on Windows

Status: backend part done. Phone-to-phone media is not tested yet. Owner: backend.

Run on Windows 11 with Docker Desktop 29.10 and LiveKit server v1.14.1 (pinned in `infra/compose/docker-compose.yml`).

## What was run

1. `docker compose up -d` in `infra/compose/` with the values from `.env.example`.
2. LiveKit answers `200` on `http://localhost:7880/` and on `http://<laptop LAN IP>:7880/`, so it binds to all interfaces from inside the container with no extra flag.
3. PostgreSQL reports healthy.
4. The backend, started on the host with `uv run uvicorn app.main:create_app --factory`, returns `200` from `/ready` with the database and LiveKit both `ok`. The failure path was tried against a stopped container: with LiveKit stopped, `/ready` returned `503` with `dependency_unavailable` and `details.checks` showing `livekit: down`.

## Findings

- The LiveKit log line `using explicit node IP for NAT1To1Ips` shows the `--node-ip` value from `LIVEKIT_NODE_IP` is used, with `use_external_ip: false` in the config. Set it to the laptop's Wi-Fi address before testing with phones.
- The log line `rtc.portUDP {"Start":7882,"End":0}` shows the single UDP port is accepted, so the large port range is not needed.
- Port 5432 on this machine was already used by another project's PostgreSQL, and port 8000 by another project's API. Compose publishes PostgreSQL on host port 5433 (`POSTGRES_HOST_PORT`). Run the backend on any free port. LiveKit's own ports (7880 to 7882) were free.
- Redis is not configured and LiveKit starts in single-node routing, which confirms Redis is not needed for local work.

- LiveKit takes its key pair from `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` in `.env` through `LIVEKIT_KEYS`. A token signed with the pair in `.env` is accepted, a wrong secret gets `401`, and after changing the pair in `.env` and restarting, only the new pair works.
- PostgreSQL is published on `127.0.0.1` only. On Windows, `localhost` then tries IPv6 first and waits about two seconds for the refusal, which is longer than the `/ready` database timeout, so the default database URL uses `127.0.0.1`.

## Not tested

Two phones joining a room, audio and video both ways, and the Windows firewall rules. That needs the Android app and is the M2 acceptance step. If media fails from the container, the fallback in `docs/repo-and-workflow.md` (run LiveKit natively, keep PostgreSQL in Docker) still applies.
