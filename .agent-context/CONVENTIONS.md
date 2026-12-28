# CONVENTIONS

## General Principles

- Follow established project patterns and keep modules focused (single responsibility).
- Write readable, maintainable code with explicit edge-case guards (e.g. contrast floor, Nyquist limit, `delta` clamping).
- Avoid unnecessary abstractions and unapproved dependencies.
- Keep scientific rigor explicit: never silence missing data or substitute synthetic "OK" states when telemetry drops.

## Naming Conventions

- **Python (`backend/`, `tests/`):**
  - Variables & functions: `snake_case`
  - Classes: `PascalCase` (e.g. `RackVisionPipeline`, `TelemetrySimulator`)
  - Files & modules: `snake_case.py`
  - Constants: `UPPER_SNAKE_CASE` (e.g. `DEFAULT_UNIT_ROIS`, `NYQUIST_HZ`)
- **JavaScript / JSX (`frontend/src/`):**
  - Variables, hooks & functions: `camelCase` (hooks prefixed `use`, e.g. `useTelemetry`)
  - React components: `PascalCase.jsx` (e.g. `RackScene.jsx`, `ChartsPanel.jsx`)
  - CSS classes: semantic `kebab-case`
  - Constants: `UPPER_SNAKE_CASE` (e.g. `STALE_TIMEOUT_MS`, `STATUS_COLORS`)
- **Domain Identifiers:** Unit IDs use zero-padded uppercase `U01`–`U08`; statuses use uppercase `NORMAL`, `WARNING`, `FAULT`, `STALE`; LED colors use `GREEN`, `AMBER`, `RED`, `DARK`.

## Code Formatting

- **Python:**
  - Formatter / Linter: PEP 8 conventions (`ruff` / `black` optional, not yet installed; `TBD` if added)
  - Indentation: 4 spaces
  - Maximum Line Length: 100 characters
- **JavaScript / JSX / CSS:**
  - Formatter / Linter: Vite defaults (ESLint `TBD` if scaffolded by Vite template)
  - Indentation: 2 spaces
  - Maximum Line Length: 100 characters

## Type Safety

- **Python:** Use type annotations (`from __future__ import annotations`, `dataclasses`, `pydantic` models) for public functions, API payloads, and pipeline outputs.
- **JavaScript:** Use plain ESM JSX (per guide) with clear JSDoc/prop contracts; migrate to TypeScript only if explicitly approved.

## Error Handling

- Validate all external/API inputs (`unit_id`, `fault_type`, `source`) and return clear HTTP error codes (`400`/`404`/`422`).
- Log structured context using Python `logging` (no silent `except: pass` blocks).
- Guard optional imports (`pyserial`) cleanly with actionable error messages.
- Guard `useFrame` delta (`Math.min(delta, 0.1)`) and WebSocket JSON parsing (`try/catch`).
- Never swallow stale/drop conditions — propagate explicit `stale: true` and `droppedCount`.

## Testing

- **Unit & Integration Testing (Python):** `pytest` (`tests/test_vision.py`, `tests/test_ws_schema.py`) using `httpx` / FastAPI `TestClient`.
- **Evaluation Benchmark:** `backend/eval_detector.py` comparing proposed pipeline against naive RGB, frame-diff FFT, and unwindowed centroid FFT baselines on 50 labeled clips.
- **Frontend Verification:** `npm run build` + live browser smoke checks against running backend (`TBD`: automated Playwright/Vitest tests if later added).
- **Coverage Expectations:** `TBD` (no formal percentage gate yet; prioritize critical DSP, classification, schema, and stale-timeout paths).
- **Test Naming:** `test_<module>.py` and `test_<behavior>_<condition>()`.

## Git Practices

- Repository Status: Initialized (`main` tracking `https://github.com/rajveerrawachat/TwinSight-3D`; branch/PR policies `TBD`).
- Suggested Branch Naming (when Git is initialized): `feat/<topic>`, `fix/<topic>`, `docs/<topic>`.
- Suggested Commit Format: Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- Pull Request & Review Rules: `TBD` (solo research prototype currently).

## Dependency Management

- **Python:** Local `.venv` using `pip`; pin resolved versions in `backend/requirements.txt`. Keep optional hardware dependencies (`pyserial`, `paho-mqtt`) out of the default environment unless explicitly needed.
- **Frontend:** `npm` (or `pnpm` if selected upon plan approval); commit the lockfile (`package-lock.json` or `pnpm-lock.yaml`). Strictly enforce `"@react-three/fiber": "^9.0.0"` and `"@react-three/drei": "^10.0.0"` alongside React 19.
- Do not add major libraries without user approval and updating `ARCHITECTURE.md` / `DECISIONS.md`.
