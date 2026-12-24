# 0003: Android OpenAPI client generation

Status: accepted for M0. Owner: Android.

## Context

The backend commits `contracts/openapi.yaml` (OpenAPI 3.1.0, see [0001-openapi-export.md](0001-openapi-export.md)) and sample payloads under `contracts/examples/`. The Android app uses Gradle 9.6, AGP 9.5, Retrofit 3.0, and `kotlinx.serialization`.

## Decision

Generate Retrofit API interfaces and `@Serializable` DTOs from `contracts/openapi.yaml` using the `org.openapi.generator` Gradle plugin (`7.28.0`) in `:core:network`:

- Generator: `kotlin` with `library = "jvm-retrofit2"`, `serializationLibrary = "kotlinx_serialization"`, `useCoroutines = "true"`, and `dateLibrary = "string"`.
- Output directory: `android/core/network/build/generated/openapi/` (never committed; excluded from `ktlint` via `**/generated/**`).
- Task wiring: `preBuild` and `:core:network` main `ktlint` tasks depend on `openApiGenerate`, so local builds and CI regenerate automatically whenever `contracts/openapi.yaml` changes.
- Type mappings:
  - `AnyType` -> `kotlinx.serialization.json.JsonElement` so FastAPI `additionalProperties: true` fields (like `ErrorBody.details`) compile with `kotlinx.serialization`.
  - `UUID` -> `kotlin.String` to match the contract rule (UUIDs as strings) and avoid unnecessary adapter overhead.
- Runtime dependency: `com.squareup.retrofit2:converter-scalars` is required by the generated `ApiClient.kt`.

## Consequences

- Android DTOs and Retrofit interfaces (`AuthApi`, `MeetingsApi`, `HealthApi`) stay in sync with `contracts/openapi.yaml` on every build and CI run without committing generated files.
- OpenAPI 3.1.0 support in OpenAPI Generator is still marked beta; `ContractExamplesTest` in `:core:network` decodes every JSON file in `contracts/examples/` against the generated models so generator regressions fail unit tests immediately.
- Generated API paths include `api/v1/...`, so Retrofit's base URL must point to the host root (e.g. `http://10.0.2.2:8000/`) rather than ending in `/api/v1/`.
- `minSdk` is raised from `24` to `26` across Android modules (matching the proposed minimum SDK in `docs/android-guide.md`) because the generated `Serializer.kt` and date adapters reference `java.time`.
