# Pangat — 3D Winter Wedding Seating Optimizer & Minimal-Churn Delta Re-Solver

**AWS Winter Hacks 2026** · Built on AWS Serverless (`ap-south-1`) + React 19 + Three.js (`@react-three/fiber`).

![Pangat Architecture](docs/architecture.svg)

## Problem
North Indian winter wedding receptions (8°C night lawns) require balancing scarce indoor pavilion warmth, wheelchair ramp accessibility, rival relative separation, and last-minute RSVPs or patio heater failures. Re-running a naive solver scrambles 150–200+ seated guests, invalidating printed table cards.

## Solution
Pangat pairs a **procedural 3D Three.js courtyard** with a **6-worker parallel simulated annealing optimizer** in AWS Step Functions:
- **Zero-dependency Pure Python 3.12 Solver (`backend/solver.py`):** Incremental $O(k)$ `delta_cost` evaluation solves 400-guest chaos scenarios in under 2 seconds with `0` hard conflicts.
- **Minimal-Churn Delta vs. Naive Baseline:** Workers `W0–W3, W5` minimize guest churn (`delta_churn < 15%` of `W4` naive baseline).
- **Optimistic Concurrency Control:** DynamoDB `ConditionExpression` prevents silent co-planner overwrites (`HTTP 409 Conflict`).

## Local Verification (Solver & Presets)
```bash
python -m unittest discover -s tests -v
```
Tests verified:
- `test_180_guest_initial_solve`: `0` hard conflicts in `< 1.5s`.
- `test_400_guest_chaos_solve`: 400 guests, 12 rival pairs, 14 wheelchairs → `0` violations in `< 2.0s`.
- `test_kill_heater_h2_delta_churn_ratio`: Heater #2 off + 4 late wheelchair RSVPs → `0` hard conflicts and `delta_churn < 0.15 * naive_churn`.
- `test_same_seed_determinism`: Deterministic output hash per seed.

## Team — C3-CODECOFFEECHAOS (`VKMDVT`)
| Member | Role | Responsibilities | Owned Paths |
| :--- | :--- | :--- | :--- |
| **Viswa Sri Harshith Yalamarthi** (`@yvsharshith01`) | **Teammate 1 · Cloud & Integration Lead** | AWS SAM stack, API Gateway, DynamoDB OCC (`409`), Step Functions 6-worker Map, S3 export, CloudWatch, Amplify | `infra/`, `backend/api.py`, `backend/selector.py`, `backend/worker.py`, `tests/test_api_and_selector.py` |
| **Purna Suvan Reddy Konde** (`@purnasuvanreddy`) | **Teammate 2 · Algo, Data & QA Lead** | Jaipur 180/400 presets, pure Python SA + $O(k)$ delta solver, mock JSON contract, `tests/test_solver.py`, docs & video | `backend/solver.py`, `backend/seed_data.py`, `tests/test_solver.py`, `web/src/mock/`, `docs/`, `README.md`, `AI_TOOLS.md` |
| **Hasini Thatipamula** (`@hasinithatipamula958`) | **Teammate 3 · 3D & Motion Lead** | Procedural 3D courtyard, GLSL thermal shader, `InstancedMesh` 400-guest crowd, delta arcs, Framer Motion HUD, 2D fallback | `web/` (except `web/src/mock/`) |

## Open-Source Libraries & Licenses
- **Frontend:** `three`, `@react-three/fiber`, `@react-three/drei`, `@react-three/postprocessing`, `postprocessing`, `framer-motion`, `zustand`, `tailwindcss`, `lucide-react` (MIT / permissive).
- **Backend & Testing:** Python 3.12 Standard Library (`math`, `random`, `json`, `hashlib`, `unittest`), `pytest` (MIT).
