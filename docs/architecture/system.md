# System architecture

The whole system on one page: what runs where, how the parts connect, who holds which secret, and how it is deployed. The reasons behind these choices, the flows and the data model are in the [design doc](../superpowers/specs/2026-12-22-ai-meeting-platform-design.md). The two halves are drawn in more detail in [Android architecture](android.md) and [backend architecture](backend.md). Message and endpoint shapes are in [contracts](../contracts.md).

Labels: Agreed means decided in the handoff or in conversation. Proposed means a call made while drafting. Verify means check against official docs before building on it.

## 1. System context

```mermaid
flowchart LR
    subgraph Phones
        A1[Android app<br/>Kotlin, Compose]
        A2[Android app<br/>second user]
    end

    subgraph Server["Server side (Docker Compose locally, a VPS later)"]
        API[FastAPI backend<br/>auth, meetings, agents,<br/>approvals, artifacts]
        DB[(PostgreSQL)]
        LK[LiveKit server<br/>SFU]
        HUB[Agent hub worker<br/>Python, LiveKit Agents,<br/>LangGraph]
    end

    subgraph Providers["External AI services"]
        STT[Speech to text]
        LLM[LLM]
        TTS[Text to speech]
        SEARCH[Web search]
    end

    A1 -- "REST (HTTPS)" --> API
    A2 -- "REST (HTTPS)" --> API
    A1 -- "WebRTC media and data" --> LK
    A2 -- "WebRTC media and data" --> LK
    API --> DB
    API -- "tokens, dispatch,<br/>room and send-data calls" --> LK
    LK -- "webhooks" --> API
    HUB -- "joins rooms as participants" --> LK
    HUB -- "internal HTTP" --> API
    HUB --> STT
    HUB --> LLM
    HUB --> TTS
    HUB --> SEARCH
    API -- "artifact job" --> LLM
```

Three planes keep the pieces apart (design doc, section 5): the media plane (LiveKit server, the LiveKit SDK on the phones, the hub's room connections), the application plane (FastAPI and PostgreSQL), and the AI plane (the hub and the providers). The call keeps working when the application plane is down, because media does not depend on it.

## 2. Parts and where they run

| Part | Runs as | Talks to | Owner |
|---|---|---|---|
| Android app | App on the phone | Backend over REST, LiveKit over WebRTC | Android developer |
| FastAPI backend | One Uvicorn process, with in-process background jobs | PostgreSQL, LiveKit server APIs, AI providers for artifacts | Backend developer |
| PostgreSQL | One container, one named volume | Backend, and the hub's LangGraph checkpointer | Backend developer |
| LiveKit server | One container, or a native process on Windows if Docker UDP fails | Phones, hub, backend | Both, backend developer leads |
| Agent hub | One Python worker process, one job per live meeting that has an active agent | LiveKit, backend internal API, AI providers | Backend developer |

Ports on a development machine (Proposed, check the LiveKit docs for your version):

| Port | Protocol | Used by |
|---|---|---|
| 8000 | TCP | Backend API |
| 7880 | TCP | LiveKit signaling and the webhook target's source |
| 7881 | TCP | LiveKit media over TCP |
| One fixed UDP port, 7882 by convention | UDP | LiveKit media |
| 5432 | TCP | PostgreSQL, from the host only |

## 3. Deployment views

Local development is the default. A VPS comes in milestone M12.

```mermaid
flowchart TB
    subgraph Laptop["Developer laptop (Windows)"]
        subgraph Docker["Docker Desktop, docker compose"]
            LKc[livekit]
            PGc[(postgres)]
            BEc["backend (compose profile)"]
            AGc["agents (compose profile, from M5)"]
        end
        HOSTBE["backend on the host<br/>(backend dev, for breakpoints)"]
        AS[Android Studio and emulator]
    end
    PH[Physical phone on the same Wi-Fi]
    PH -- "http://LAN-IP:8000<br/>ws://LAN-IP:7880" --> Laptop
    AS -- "10.0.2.2" --> Laptop
```

Two LiveKit addresses are always kept apart (design doc and [repo and workflow](../repo-and-workflow.md), section 6): the public one that phones use (the laptop's LAN IP), and the internal one that the backend and hub use (`localhost` on the host, or the service name inside compose). `join-token` returns the public one.

```mermaid
flowchart TB
    subgraph VPS["VPS (M12)"]
        PROXY[Reverse proxy<br/>TLS for the API]
        BE[backend]
        PG[(postgres)]
        LKs[LiveKit server<br/>public IP, TLS, TURN]
        AG[agents]
    end
    P[Phones on any network] -- "HTTPS" --> PROXY --> BE
    P -- "WebRTC, TURN where needed" --> LKs
```

The VPS needs a domain, TLS, a public IP with the right advertised address, firewall rules for the TCP and UDP ports above, TURN for restrictive networks, secret management, backups and monitoring. Do not assume how many video participants it can hold. Measure CPU, outbound bandwidth and packet loss first.

## 4. Trust boundaries and secrets

```mermaid
flowchart LR
    subgraph Untrusted["Not trusted"]
        APP[Android app]
        HUMAN[Human participant data messages]
    end
    subgraph Trusted["Trusted"]
        API[Backend]
        HUB[Hub]
        PG[(PostgreSQL)]
    end
    APP -- "access token, 10 minute room token" --> API
    HUMAN -. "ignored unless sender is agent_ or hub_" .-> APP
    HUB -- "service token" --> API
    API --> PG
```

| Secret | Held by | Never held by |
|---|---|---|
| User password hash, JWT signing secret | Backend | App, hub |
| User access and refresh tokens | App (encrypted storage) | Hub |
| 10 minute LiveKit room token | App, only to connect | Anything long-term |
| LiveKit API key and secret | Backend and the hub's worker registration | App |
| Internal service token | Backend and hub | App |
| AI provider keys | Whichever process calls the provider: the hub, and the backend for artifact jobs | App |

Rules that follow from this (all Agreed in the handoff or the design doc): no LiveKit secret in the app, short token lifetimes because self-hosted LiveKit cannot revoke a token, approval decisions only through authenticated REST, and clients trust a real-time message only if its sender identity belongs to an agent. PostgreSQL stays the record, and LiveKit messages are only notifications.

## 5. What this document does not cover

The flows (join, add agent, spoken question, approval, reconnect, end of meeting) are in design doc section 7. The data model is in design doc section 8, and a picture of its relationships is in [backend architecture](backend.md). State machines and message shapes are in [contracts](../contracts.md).
