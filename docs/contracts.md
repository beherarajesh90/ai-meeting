# Contracts

This is the one place that defines how the Android app, the backend and the agent workers talk to each other. Everything here is a plan for the files that will live in `contracts/`. It is documentation until those files exist. When the two disagree after that, the files win and this page gets fixed in the same pull request.

Any change to this page or to `contracts/` needs a pull request that the other developer approves (see [repo and workflow](repo-and-workflow.md)). Design background is in the [design doc](superpowers/specs/2026-12-22-ai-meeting-platform-design.md).

Labels: Proposed means drafted here and open to change. Verify means check against official docs before building on it.

## 1. Conventions

| Topic | Rule |
|---|---|
| Base path | `/api/v1` |
| Format | JSON, UTF-8, `snake_case` field names |
| Ids | UUID strings |
| Times | ISO 8601 in UTC with a `Z` suffix |
| Auth | `Authorization: Bearer <access_token>` on every route except register, login, refresh and health |
| Idempotency | `POST /meetings/{id}/agents` is idempotent per active agent in a meeting: a repeat returns the existing row with `200`, not an error. Other creates are not. |
| Pagination | Transcript uses `after_seq` and `limit`. Lists of meetings use `cursor` and `limit` (default 20, max 100). |
| Contract source | The backend exports `openapi.yaml`, which is committed in `contracts/`. The Android client is generated from it. |

### Error shape

Every non-2xx response has this body:

```json
{
  "error": {
    "code": "meeting_not_found",
    "message": "Meeting not found.",
    "details": {},
    "request_id": "b1f0..."
  }
}
```

`code` is a stable machine string. `message` is for developers and logs, so the app maps `code` to its own user text. `request_id` is also sent as the `X-Request-ID` response header. A client may send its own `X-Request-ID` (letters, digits, `.`, `_`, `-`, up to 64 characters) and gets it back. Anything else is replaced. Quote it when reporting a problem.

A `429` also carries a `Retry-After` header and `details.retry_after_seconds`.

| HTTP | Codes (Proposed) |
|---|---|
| 400 | `validation_error` (FastAPI's default 422 is remapped to 400), `invalid_join_code` |
| 401 | `unauthenticated`, `token_expired`, `invalid_credentials` |
| 403 | `forbidden`, `not_meeting_host`, `not_meeting_member` |
| 404 | `not_found` (no such route), `meeting_not_found`, `agent_not_found`, `approval_not_found` |
| 405 | `method_not_allowed` |
| 409 | `email_taken`, `meeting_ended`, `meeting_full`, `approval_already_decided` |
| 429 | `rate_limited` |
| 500 | `internal_error`. The body never says what failed. The server log has it under the same `request_id`. |
| 503 | `dependency_unavailable` (from `/ready`), `livekit_unavailable`, `agent_unavailable` |

## 2. REST endpoints

### Auth

| Method and path | Request | Response |
|---|---|---|
| `POST /auth/register` | `email`, `password`, `display_name` | `201` with `user` and `tokens` |
| `POST /auth/login` | `email`, `password` | `200` with `user` and `tokens` |
| `POST /auth/refresh` | `refresh_token` | `200` with new `tokens` (the old refresh token is invalidated) |
| `POST /auth/logout` | `refresh_token` | `204` |
| `GET /me` | none | `user` |

`tokens` is `{access_token, refresh_token, access_expires_at}`. Access tokens live 15 minutes and refresh tokens 30 days (Proposed). Passwords need at least 8 characters. Emails are trimmed and lowercased, so `Priya@Example.com` and `priya@example.com` are one account.

A refresh token works once. `POST /auth/refresh` returns `{"tokens": {...}}` with a new pair, and the old refresh token stops working. If a token that was already used comes back, the backend ends that whole sign-in (every token from that login on that device) and answers `401 unauthenticated`, so the app must send the user to the sign-in screen. Send one refresh at a time, and keep the new token before using it. An expired refresh token gets `401 token_expired`. `POST /auth/logout` needs a valid access token, ends the sign-in the given refresh token belongs to, and answers `204` even when the token is unknown. The access token keeps working until it expires, because it is not stored.

Login and register are rate limited: `429 rate_limited` with `Retry-After`. Five wrong passwords for one email lock that email for 15 minutes, and the right password waits too.

### Meetings

| Method and path | Request | Response |
|---|---|---|
| `POST /meetings` | `title` | `201` with `meeting` (caller is host) |
| `GET /meetings` | `cursor`, `limit`, `updated_since` (optional) | `{items: [meeting], next_cursor}` for meetings the caller belongs to. With `updated_since`, only meetings changed after that time, including ones whose data was deleted. |
| `GET /meetings/{id}` | none | `meeting` |
| `POST /meetings/join` | `join_code` | `meeting` (caller becomes a member) |
| `POST /meetings/{id}/join-token` | none | `{livekit_url, token, expires_at, identity, ai_notice}` |
| `POST /meetings/{id}/end` | none | `204`, host only |
| `DELETE /meetings/{id}/data` | none | `204`, host only. Deletes transcript and artifacts and sets `data_deleted_at`. The meeting stays in lists, and its transcript and artifacts now return empty. |

`meeting`: `id`, `title`, `join_code`, `status`, `host`, `artifact_status`, `data_deleted_at`, `created_at`, `updated_at`, `started_at`, `ended_at`.

Other phones learn about deleted data from `data_deleted_at`, seen when they open the meeting or refresh the list (`updated_since` keeps that cheap). The app then purges its local transcript and artifacts for that meeting. Retention cleanup sets the same field. There are no tombstones or deletion messages.

`ai_notice`: `{transcription_active: bool, agents: [{meeting_agent_id, name, uses_memory}]}`. The app shows its consent screen when `transcription_active` is true.

Rules for `join-token`: caller must be a member, the meeting must not be `ended`, and the room must be under its participant limit. The token is for room `m_<meeting_id>` and identity `u_<user_id>`. It expires after 10 minutes and is only used to connect, because expiry does not affect a connection that is already open. Grants: `roomJoin` for that room, publish, subscribe and publish data, and `canUpdateOwnMetadata` left false so a human cannot set attributes. Self-hosted LiveKit cannot revoke a token, so the short expiry is the control.

### Agents

| Method and path | Request | Response |
|---|---|---|
| `GET /agents` | none | `{items: [agent_definition]}`. Built-in agents plus the caller's own. |
| `POST /agents` | `name`, `aliases`, `description`, `instructions`, `voice_id`, `tool_keys`, `memory_enabled` | `201` with `agent_definition`. `409 agent_name_conflict` if a built-in name or alias is reused. `422` over the limits in the design doc, section 4.4. |
| `GET /agents/{id}` | none | `agent_definition`, owner only for custom agents |
| `PATCH /agents/{id}` | any of the create fields | `agent_definition`. Applies the next time the agent is added to a meeting. |
| `DELETE /agents/{id}` | none | `204` (soft delete). `409 agent_in_use` while the agent is in a meeting. |
| `GET /tools` | none | `{items: [tool]}`: `key`, `name`, `description`, `source` (`builtin` or `mcp`), `server_id`, `risk` (`read` or `write`), `available`. A `write` tool always asks the host first. |
| `GET /mcp-servers` | none | `{items: [mcp_server]}`: `id`, `name`, `available`, `tool_keys`. Only servers on the deployment allowlist. There is no route to add one. |
| `GET /voices` | none | `{items: [voice]}`: `id`, `name`, `description`, `preview_url` |
| `GET /agents/{id}/settings` | none | `{tool_keys}`: the caller's extra tools for a built-in agent. `404` for a custom agent, whose tools are on the agent itself. |
| `PUT /agents/{id}/settings` | `tool_keys` | `{tool_keys}`. Core tools cannot be removed, and the limit of 8 tools applies. Applies the next time the caller, as host, adds the agent. |
| `GET /agents/{id}/memories` | none | `{items: [memory]}`, owner only: `id`, `kind`, `text`, `source_meeting_id`, `source_meeting_title`, `edited_at`, `created_at` |
| `PATCH /agents/{id}/memories/{memory_id}` | `text` | `memory` |
| `DELETE /agents/{id}/memories/{memory_id}` | none | `204` |
| `DELETE /agents/{id}/memories` | none | `204`, forgets everything |
| `GET /meetings/{id}/agents` | none | `{items: [meeting_agent]}` |
| `POST /meetings/{id}/agents` | `agent_id`, `use_memory` (optional, default true) | `202` with `meeting_agent` in status `requested`, or `200` with the existing row if that agent is already active. Host only. A custom agent can be added only by its owner. |
| `DELETE /meetings/{id}/agents/{meeting_agent_id}` | none | `202`, host only, moves to `stopping` |

`agent_definition`: `id`, `key` (null for custom agents), `name`, `aliases` (extra names the agent answers to), `description`, `instructions` (owner only), `voice_id`, `capabilities` (list of `listen` and `speak`), `tool_keys` (for a built-in agent, its core tools), `my_tool_keys` (the caller's extra tools, built-in agents only), `requires_approval_for` (tool names, derived from the tools granted and their risk), `memory_enabled`, `owned_by_me`, `memory_count`.

`meeting_agent`: `id`, `agent_id`, `name`, `status`, `identity`, `can_listen`, `can_speak`, `uses_memory`, `error`, `added_by`, `created_at`.

Custom agents, tools, MCP and memory are Proposed and are built in M10 and M11. Until then only `GET /agents` (the built-in catalog) and the meeting routes exist. The design is in the [design doc, section 4.4](superpowers/specs/2026-12-22-ai-meeting-platform-design.md). Instructions are never sent to other participants. Memory text is private to the owner, but the join notice tells everyone that an agent keeps notes.

### Transcript and artifacts

| Method and path | Request | Response |
|---|---|---|
| `GET /meetings/{id}/transcript` | `after_seq` (default 0), `limit` (default 200, max 500) | `{items: [segment], last_seq}` |
| `GET /meetings/{id}/artifacts` | `kind` (optional) | `{items: [artifact], status}` where `status` is `none`, `generating`, `ready` or `failed` |
| `POST /meetings/{id}/artifacts/generate` | none | `202`, host only. Builds artifacts from the transcript so far, on a live or ended meeting. It is also how a `failed` run is retried. |

`segment`: `seq`, `segment_key`, `speaker_kind` (`human` or `agent`), `speaker_id` (the user id for a human, the meeting agent id for an agent; strip the `u_` or `agent_` prefix from a LiveKit identity to compare), `speaker_name`, `text`, `links` (optional list of `{title, url}`, at most 5, used for research sources), `interrupted` (true when an agent's speech was cut off), `started_at`, `ended_at`.

`artifact`: `id`, `kind` (`summary`, `decision`, `action_item`), `content`, `created_by`, `created_at`. `content` by kind: a `summary` is `{markdown}`, a `decision` is `{text}`, and an `action_item` is `{title, assignee_name, due_date}`, where `assignee_name` is free text as spoken (or null) and `due_date` may be null. Action items carry no status. Only a `task` does.

### Approvals

| Method and path | Request | Response |
|---|---|---|
| `GET /meetings/{id}/approvals` | `status` (optional, for example `pending`) | `{items: [approval]}` |
| `POST /approvals/{id}/decision` | `decision` (`approve` or `reject`), `note` (optional) | `approval`, host only |

`approval`: `id`, `meeting_id`, `requested_by` (agent name), `action_type`, `tool_key`, `summary` (text the human reads), `params`, `status`, `result_code` (set when execution fails, for example `outcome_unknown`), `expires_at`, `decided_by`, `decided_at`.

Android must show `summary` and never build its own wording from `params`, so the agent cannot hide what it is about to do. The backend writes `summary` itself from a fixed template for each `action_type`, filled with validated `params`. A worker proposes only `action_type` and `params`, so the agent's model cannot write the text the human reads. A tool from an MCP server follows the same rule: it cannot be granted to an agent unless the backend has a summary template for it, and the template shows parameter values quoted and in full. When `result_code` is `outcome_unknown`, the card tells the host to check the outside system before retrying.

### Tasks

| Method and path | Request | Response |
|---|---|---|
| `GET /meetings/{id}/tasks` | none | `{items: [task]}` |
| `PATCH /tasks/{id}` | `task_status` (`open` or `done`) | `task`, host or assignee |

`task`: `id`, `meeting_id`, `title`, `assignee` (`{user_id, display_name}` or null), `due_date`, `task_status`, `source_approval_id`. The Task agent maps a spoken name to a member by matching display names and leaves the assignee null if it is not sure.

A `task` exists only after an approved `create_task` approval has been executed. An `action_item` artifact is the text the end-of-meeting summary proposes. The two are separate, and the app shows them in different places.

### Health

`GET /health` returns `{status: "ok"}`. `GET /ready` returns `200` with `{status: "ok", checks}` only when the database and LiveKit server are reachable. Otherwise it returns `503` in the standard error shape, with code `dependency_unavailable` and `details.checks` naming each dependency as `ok` or `down`.

### Webhooks (backend only)

`POST /webhooks/livekit` receives LiveKit events (participant joined and left, room finished) and updates presence and meeting status. It checks LiveKit's webhook signature. The app never calls it. Events handled: `participant_joined`, `participant_left`, `room_finished` and `agent_job_ended`. The request carries a signed JWT in the `Authorization` header that includes a hash of the raw body, so verify it with the LiveKit SDK receiver and the raw body, not parsed JSON. Delivery is retried but not guaranteed, so the backend also reconciles meeting status against the room list on a schedule.

## 3. Identity naming

The backend chooses all identities, so a client cannot invent one.

| Thing | Format | Example |
|---|---|---|
| Room name | `m_<meeting_uuid>` | `m_0b6f...` |
| Human identity | `u_<user_uuid>` | `u_3c21...` |
| Agent identity | `agent_<meeting_agent_uuid>` | `agent_9a4d...` |
| Hub identity | `hub_<meeting_uuid>` | `hub_0b6f...` |
| Agent name for dispatch | `meeting-hub` | `meeting-hub` |

The display name of a participant is the user's display name or the agent's catalog name. A client treats any participant whose identity starts with `agent_` as an AI. The hub identity does not appear in the participant list.

Participant attributes the backend puts in the token or the hub sets (Verify that tokens can carry attributes in the SDK version used):

| Attribute | Set by | Values |
|---|---|---|
| `app.role` | token | `human` or `agent` |
| `app.agent_key` | token | catalog key, for example `meeting_assistant`, or `custom` for a user-made agent |
| `app.agent_state` | the hub, for each persona | `idle`, `listening`, `thinking`, `speaking`, `failed` |
| `app.listening` | token | `true` for an agent with `can_listen` |

LiveKit publishes its own `lk.agent.state` attribute for sessions it manages. Android reads `app.agent_state` only, so it works for personas the hub connects by hand. Attributes carry coarse state and should change rarely, not many times a second. Persona tokens allow the persona to update its own attributes (`canUpdateOwnMetadata`). Human tokens do not.

## 4. Real-time messages

Real-time messages are notifications. They are never the only copy of anything (see source of truth rule 1 in the [design doc](superpowers/specs/2026-12-22-ai-meeting-platform-design.md)).

Transport (Proposed): reliable LiveKit data messages with a `topic`, sent by the hub or by the backend through the server API. Text streams are another option. Choose one in M5 after trying both, and record the choice here. Reliable data messages carry at most 15 KiB, so one message holds one transcript segment. Verify the Android and Python APIs for the chosen transport.

### Envelope

```json
{
  "v": 1,
  "type": "transcript.final",
  "id": "uuid",
  "ts": "2026-12-22T16:40:12.120Z",
  "meeting_id": "uuid",
  "payload": {}
}
```

Rules:

- Unknown `type` values are ignored, never an error.
- Adding optional fields is not a breaking change. Removing or renaming a field, or changing its meaning, is breaking and needs a new `type` name or `v` bump in a pull request both developers approve.
- The app drops a message if the sender's identity does not start with `agent_` or `hub_`, or if `meeting_id` does not match the current meeting.
- Messages are small. A transcript message carries one segment.
- Real-time messages come only from the hub and the personas, and they stop if the hub dies, so they are never the only way to learn that something failed. The app learns about failures from REST and from LiveKit itself. It polls `GET /meetings/{id}/agents` every 3 seconds while any agent is `requested` or `starting`, and refetches it whenever an agent participant disconnects. It learns that a meeting ended the same way: on any disconnect it calls `GET /meetings/{id}` and shows the ended screen if the status is `ended`. This works from M3, before any hub exists. There is no artifact message. The app polls `GET /meetings/{id}/artifacts` every 3 seconds while the status is `generating`.

### Topics and types

| Topic | `type` | Sender | Payload | After the message |
|---|---|---|---|---|
| `app.transcript` | `transcript.partial` | hub | `segment_key`, `speaker_kind`, `speaker_id`, `speaker_name`, `text` | Show as live text. Replace it when the next partial or final with the same `segment_key` arrives. |
| `app.transcript` | `transcript.final` | hub | `segment_key`, `seq`, `speaker_kind`, `speaker_id`, `speaker_name`, `text`, `started_at`, `ended_at`, `interrupted`, `links` | Append by `seq`. If `seq` leaves a gap, fetch `GET /transcript?after_seq=<last>`. |
| `app.approval` | `approval.requested` | hub | `approval_id`, `summary`, `expires_at` | Fetch `GET /meetings/{id}/approvals?status=pending` and show a card. |
| `app.approval` | `approval.resolved` | hub | `approval_id`, `status` | Update or remove the card. |
| `app.agent` | `agent.status` | hub | `meeting_agent_id`, `status`, `error` | Update the participant list. REST is the record. |
| `app.agent` | `agent.activity` | hub | `meeting_agent_id`, `text` (one line, for example "Searching the web") | Show on the agent tile for a few seconds. Not stored. |
| `app.notice` | `meeting.notice` | hub | `code` (`transcription_paused`, `transcription_resumed`), `text` | Show a small banner. Not stored. |

Messages from the backend to the hub (control messages) are not part of the contract with Android. They are in the [backend guide](backend-guide.md).

Approval messages are hints. The app also polls `GET /meetings/{id}/approvals?status=pending` every 5 seconds while a meeting is live, treats a card whose `expires_at` has passed as expired, and refreshes the task list when an approval it was showing leaves `pending`. The hub sends `approval.resolved` only when it sees a change, and its `status` can be any non-pending approval status. The backend never sends messages that the app has to trust, because the sender of server-sent data is not documented.

### What the app does when it joins or reconnects

1. Start buffering live messages, without showing them yet.
2. `GET /meetings/{id}/agents`.
3. `GET /meetings/{id}/transcript?after_seq=<last seq it has>`.
4. `GET /meetings/{id}/approvals?status=pending`.
5. Read current participant attributes from the room.
6. Apply the buffered messages in order, dropping any whose `seq` it already has, then keep processing live messages normally.

Buffering closes the gap where an approval request arrives after its REST fetch but before the app starts listening.

## 5. State machines

### Meeting

```text
created --first participant joins--> live --host ends or room empty 10 min--> ended
created --host ends--------------------------------------------------------> ended
```

`ended` is final. Joining an ended meeting returns `meeting_ended`. A `room_finished` webhook for a meeting that is not ended does not change its status. Only the host or the 10 minute rule without human participants ends a meeting.

### Meeting agent

```text
requested -> starting -> active -> stopping -> removed
    |           |          |
    +-----------+----------+--> failed
```

| Transition | Cause |
|---|---|
| `requested` to `starting` | Backend dispatches the hub or sends the start-persona control message. |
| `starting` to `active` | Hub reports the persona connected. |
| `starting` to `failed` | The backend's 20 second timer runs out, or the hub reports an error. |
| `active` to `starting` | The backend sees a persona or the hub leave unexpectedly through webhooks while the meeting is live, and fewer than 3 recovery attempts were made in the last 5 minutes. It re-dispatches the hub and restarts the persona. A leave is unexpected unless the agent is `stopping` or `removed`, or the meeting is `ended`. |
| `active` to `failed` | The third recovery attempt in 5 minutes has failed. |
| `active` to `stopping` | Host calls `DELETE`. |
| `stopping` to `removed` | Hub reports the persona disconnected, or a 10 second backend timer runs out and the backend removes the participant through the room service. |
| any state to `removed` | The meeting ends, or LiveKit closes the room early. The backend sets this itself before it deletes the room, so those exits are not read as crashes. |

A failed agent can be re-added. That creates a new row.

### Approval

```text
pending --approve--> approved --> executed
   |                     |
   |                     +-----> execution_failed
   +--reject--> rejected
   +--timeout or meeting ends--> expired
```

Only the backend moves an approval. `approve` and `reject` come from `POST /approvals/{id}/decision`. `executed` and `execution_failed` are set by the backend itself when a worker calls the internal execute route (see the [backend guide](backend-guide.md)). A second decision on a decided approval returns `approval_already_decided`.

## 6. Examples and tests

`contracts/examples/` will hold one valid JSON example per response and per real-time message type. Both sides run tests against those files: the backend checks that its responses match the schema, and the app decodes every example. This keeps the two halves honest without needing both running at once.

## 7. Change checklist for a contract pull request

1. Update `openapi.yaml` or the schema and add or update an example.
2. Regenerate the Android client and make sure it compiles.
3. Update this page if the meaning changed.
4. The other developer reviews and approves.
