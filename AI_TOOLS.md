# AI Tools Disclosure

Per AWS Winter Hacks rules (§03), this file tracks every AI assistant used during development of **Pangat** (`pangat-aws-winterhacks`).

| Date (IST) | Teammate / Branch | AI Tool Used | Purpose / Scope |
|---|---|---|---|
| 2026-12-20 | Teammate 3 (`feat/3d-courtyard`) | Antigravity (Gemini Helium) | Scaffolded `web/` Vite + React 19 + R3F project, procedural 3D Jaipur courtyard scene, GLSL thermal heater shader, `InstancedMesh` crowd, parabolic delta/naive/conflict arcs, Framer Motion HUD, 409 Conflict modal, 2D SVG fallback, and Hour-1 mock contract files. |
| 2026-12-20 | Teammate 1 (`feat/cloud-infra`) | Antigravity (Gemini Helium) | Implemented AWS SAM template (`infra/template.yaml`), Step Functions 6-parallel `Map` ASL (`infra/state_machine.asl.json`), `backend/common.py`, `backend/api.py`, `backend/worker.py`, `backend/selector.py`, local mock-AWS verification suite (`tests/test_cloud_backend.py`), and live API `PUT` wiring for `addLateRsvp` / `addRivalConflict`. |
