# infra

Docker Compose, LiveKit config and helper scripts for running the stack locally. Both developers own this folder.

`compose/` runs LiveKit and PostgreSQL for local work: copy `compose/.env.example` to `compose/.env`, set `LIVEKIT_NODE_IP` to your laptop's LAN address, and run `docker compose up -d` from that folder. What was checked on Windows is in [docs/decisions/0002-compose-smoke-test-windows.md](../docs/decisions/0002-compose-smoke-test-windows.md). Local setup, ports and the Windows networking checklist are in [docs/repo-and-workflow.md](../docs/repo-and-workflow.md), section 6.
