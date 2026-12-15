---
app-url: https://<name>.student.kpi.fei.tuke.sk
---

# Modular Academic Information System (MAIS) — TUKE (`tuke.sk`)

> **Technical University of Košice (TUKE) — Hardened Zero-Trust Academic & University Operations Platform**  
> Built with **Python 3.11 + Flask 3 + SQLAlchemy 2 (SQLite WAL)**, **Apache 2.4 TLS Unified Gateway**, **Redis 7 Rate-Limit Store**, **React 18 + Vite 7 + Tailwind CSS**, and **Local Edge AI via Ollama (`gemma3:4b`)**.

---

## Table of Contents
1. [Project Overview & Key Capabilities](#1-project-overview--key-capabilities)
2. [System Architecture & Tech Stack](#2-system-architecture--tech-stack)
3. [Quick Start (Single-Command Deployment)](#3-quick-start-single-command-deployment)
4. [User Roles & Feature Matrix](#4-user-roles--feature-matrix)
5. [Security & CIA Highlights](#5-security--cia-highlights)
6. [Testing & Evaluation Guide](#6-testing--evaluation-guide)
7. [Project Structure & Troubleshooting](#7-project-structure--troubleshooting)

---

## 1. Project Overview & Key Capabilities

**TUKE MAIS** is a modular, containerised university information system modeled after the Technical University of Košice (`tuke.sk`). It manages the full higher-education lifecycle across **3 faculties** (`FEI`, `EkF`, `SjF`), **5 departments** (`KPI`, `KKUI`, `KEMT`, `KF`, `KRaM`), **11 study programmes**, **50 campus rooms**, **30 lecturers**, **240 students** across 4 semesters/stages, **100 courses** (core, elective, and university-wide open electives), and **59 relational SQLite tables**.

### Institutional & Architectural Highlights
- **Five Fault-Isolated Modules:** `iam`, `academics`, `exams`, `finance`, and `ai_bot` register independently behind `ModuleRegistry`. Secondary modules can enter `MAINTENANCE` mode (HTTP `503`) without interrupting core authentication or academics.
- **Hardened Zero-Trust Access Control:** TLS 1.2/1.3 Apache gateway (`https://localhost:18443`), global default-deny `/api/*` enforcement (`403 DEFAULT_DENY_ENDPOINT`), dual-layer **RBAC + ABAC**, strict separation of duties (`ID_ADMIN` barred from grades/attendance/fees), mandatory TOTP MFA on privileged roles (`ENABLE_MFA=true`), `Secure; HttpOnly; SameSite=Strict` cookies, concurrent session caps (`3`), and CSRF double-submit tokens.
- **Collision-Free Academic Scheduling & LMS:** 4-tier scheduler conflict blockers (`ROOM_CONFLICT`, `LECTURER_CONFLICT`, `STUDENT_GROUP_CONFLICT`, `CAPACITY_INSUFFICIENT`), 3-compulsory + 2-selectable annual/semester course governance, Moodle-inspired Weeks 1–12 LMS spaces, PDF syllabi, rotating QR attendance, and RFC 5545 `.ics` calendar exports.
- **Verifiable Examinations & Finance:** Fixed exam session windows (`Jan/Feb` WT, `May/Jun` ST), draft-lock-moderate-publish marks workflow, administrative hold & attendance/fee gating on Hall Tickets and Transcripts, atomic `BEGIN IMMEDIATE` payments, ReportLab/FPDF2 PDF generation, and external employer credential verification (`/verify`).
- **Role-Scoped Ephemeral AI Assistant (`ai_bot`):** Backed by local Ollama (`gemma3:4b`), protected by regex + cross-role prompt-injection guardrails, Pydantic structured outputs, route-manifest deep-link filtering, and in-memory-only conversation storage (`_STORE`) purged on logout/revocation/timeout/session-cap eviction. Graceful deterministic fallback when Ollama is offline.
- **Bilingual UI (EN / SK):** Responsive dark-mode React SPA supporting English and Slovak (`LanguageContext`), notification polling, global search, and administrative support impersonation with an active audit banner.

---

## 2. System Architecture & Tech Stack

### Service Architecture

```text
+-------------------------------------------------------------------------+
|                        Evaluator Browser / Client                       |
+------------------------------------+------------------------------------+
                                     | HTTPS (:18443)  [HTTP :18080 -> 301]
                                     v
+-------------------------------------------------------------------------+
|  frontend  (Apache 2.4 TLS Gateway + Multi-Stage Vite 7 React 18 SPA)   |
|  * Auto-provisioned RSA-2048 SAN cert (localhost / 127.0.0.1)           |
|  * Serves /usr/local/apache2/htdocs/ + Strict CSP (no 'unsafe-inline')  |
|  * HSTS, Permissions-Policy, COOP/CORP, X-Frame-Options: DENY           |
|  * Reverse-proxies /api/* and /health/ready  --->  backend:5000         |
+------------------------------------+------------------------------------+
                                     | Docker Bridge Network (mais-net)
                                     v
+-------------------------------------------------------------------------+
|  backend   (Python 3.11 + Gunicorn [4 workers x 2 threads] + Flask 3)   |
|  * Core Guards: ProxyFix, Default-Deny, 415 Content-Type, CSRF, Limiter |
|  * Modules:  /api/iam | /api/academics | /api/exams | /api/finance      |
|              /api/ai-bot | /api/search | /api/notifications             |
|  * Persistence: SQLAlchemy 2.0 + SQLite WAL (data/mais.sqlite) + triggers|
+----------+-----------------------------+------------------------+-------+
           | Volume ./data:/app/data     | Internal (:6379)       | HTTP (:11434)
           v                             v                        v
+------------------------+   +------------------------+   +--------------------+
| Host Volume (./data)   |   | redis (redis:7-alpine) |   | ollama (gemma3:4b) |
| * mais.sqlite (0o600)  |   | * No host ports        |   | * Local LLM (~4GB) |
| * backups/ & syllabi/  |   | * Cross-worker rate    |   | * Non-blocking;    |
| * module_status.json   |   |   limit counters       |   |   fallback parser  |
+------------------------+   +------------------------+   +--------------------+
```

### Stack & Port Matrix

| Service / Layer | Technology | Container Port | Host Port (Default) | Purpose & Module Boundary |
|---|---|---|---|---|
| **`frontend`** | Apache 2.4 (`httpd:2.4-bookworm`, `mod_ssl`) + React 18 / Vite 7 / Tailwind CSS 3 | `443` / `80` | `18443` (`FRONTEND_HTTPS_PORT`) / `18080` (`FRONTEND_PORT` -> `301` HTTPS) | TLS unified gateway, static SPA assets, strict security headers, reverse proxy for `/api/*` & `/health/ready` |
| **`backend`** | Python 3.11 + Flask 3.0.3 + Gunicorn 23 + SQLAlchemy 2.0.36 + Pydantic 2.9 | `5000` | `18000` (`BACKEND_PORT`) | REST API across 5 blueprints, SQLite WAL bootstrapping, PDF generation (`reportlab`/`fpdf2`), `pytest` runner |
| **`redis`** | `redis:7-alpine` (internal only) | `6379` | — *(internal network only)* | Cross-worker Flask-Limiter storage backend (`redis://redis:6379/0`) |
| **`ollama`** | `ollama/ollama:latest` (`gemma3:4b`) | `11434` | `11435` (`OLLAMA_PORT`) | Local LLM engine for Module 5 (`ai_bot`); volume-persisted in project volume `ollama_data` |
| **Database** | SQLite 3 (`PRAGMA journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`) | — | `./data/mais.sqlite` (`0o600`) | 59 relational tables, `audit_logs` immutability triggers, Fernet (`AES-128-CBC + HMAC-SHA256`) encrypted PII & secrets |

---

## 3. Quick Start (Single-Command Deployment)

### Prerequisites
- **Docker Engine 24+** & **Docker Compose v2+** (Windows Docker Desktop, macOS, or Linux).
- **Available Host Ports:** `18443` (HTTPS Web UI), `18080` (HTTP -> HTTPS redirect), `18000` (Direct Backend API), `11435` (Ollama API) — configurable in `.env` (kept below `49152` so Windows Hyper-V/WinNAT ephemeral port exclusions do not conflict).
- **Disk & Memory:** At least **8 GB RAM** and **10 GB free disk space** recommended for Ollama's `gemma3:4b` model (~4 GB download on first boot).
  > *Note:* The `backend` and `frontend` do **not** block waiting for Ollama model download (`condition: service_started`). While `gemma3:4b` is pulling, the UI and all academic modules remain 100% functional and the AI assistant automatically uses its deterministic fallback.

### Step-by-Step Deployment

```bash
# 1. Clone the repository and enter the project directory
git clone <repository-url> mais-project
cd mais-project

# 2. Initialize environment configuration from the template
cp .env.example .env

# 3. Build and launch all 4 services (Node 22/Vite 7 + Apache TLS + Gunicorn + Redis + Ollama)
docker compose up --build -d

# 4. Check container health (all 4 services report healthy)
docker compose ps
```

> **Local TLS Certificate Notice:** `frontend/entrypoint.sh` automatically provisions a self-signed RSA-2048 certificate for `localhost` / `127.0.0.1` on first boot (if none is mounted into `/usr/local/apache2/conf/ssl/`). Accept the browser's self-signed certificate warning once when opening `https://localhost:18443`. Plain HTTP requests to `http://localhost:18080` automatically `301` redirect to `https://localhost:18443`.

### Verification URLs

| Check | URL | Expected Result |
|---|---|---|
| **Unified Web Portal (HTTPS)** | `https://localhost:18443/login` | TUKE MAIS Sign-In page over TLS |
| **HTTP -> HTTPS Redirect** | `http://localhost:18080/login` | HTTP `301 Moved Permanently` -> `https://localhost:18443/login` |
| **Public Campus Directory** | `https://localhost:18443/directory/programs` | Unauthenticated programme/course/room/timetable/calendar browser |
| **Public Degree Verification** | `https://localhost:18443/verify` | External employer credential lookup & submission portal |
| **Readiness Probe (via Apache TLS)** | `https://localhost:18443/health/ready` | HTTP `200`, `"status": "READY"`, `"database": "CONNECTED"`, all 5 modules `"ONLINE"` |
| **Direct Backend Probe** | `http://localhost:18000/health/ready` | Direct Gunicorn/Flask JSON health payload |
| **Ollama Model List** | `http://localhost:11435/api/tags` | JSON model registry (`gemma3:4b` once initial pull finishes) |

### Resetting & Reseeding the Database
To wipe dynamic changes and restore the clean institutional baseline dataset:

```bash
# Force-reseed all tables (roles, 272 users, 50 rooms, courses, collision-free timetable, genesis audit block)
docker compose exec backend python -m core.seeder --force

# Optional: Complete clean DB file rebuild (run if SQLite schema or triggers need fresh initialization)
docker compose stop backend
rm -f data/mais.sqlite data/mais.sqlite-wal data/mais.sqlite-shm
docker compose start backend
```

---

## 4. User Roles & Feature Matrix

All sidebar routes are role-filtered in `frontend/src/components/Layout.jsx` and enforced server-side via `@require_auth(roles=[...])` in `backend/modules/*`.

| Role | Portal Routes | Core Capabilities & Evaluated Workflows |
|---|---|---|
| **Public / Unauthenticated** | `/login`, `/verify`, `/directory/programs`, `/directory/courses`, `/directory/rooms`, `/directory/timetables`, `/directory/calendar` | Browse degree curricula, courses, campus rooms with facility filters, room/course/teacher timetables (`.ics` export), hierarchical campus calendar, and submit/lookup degree verification requests (`/api/exams/public/verify*`). Student personal timetables are blocked (`403`). |
| **`STUDENT`** | `/student/dashboard`, `/student/profile`, `/student/academics`, `/student/calendar`, `/student/exams`, `/student/fees`, `/courses/:allocationId` | View attendance KPI & alerts (<75%), enroll/drop elective courses within credit/semester/prerequisite limits, manage waitlists, QR attendance check-in, download syllabi & `.ics` schedule, view Week 1–12 LMS materials/assignments, check holds, download hold/fee-gated Hall Ticket & Unofficial Transcript PDFs, pay fees & submit service requests/appeals/evaluations. |
| **`LECTURER`** | `/lecturer/profile`, `/lecturer/courses`, `/lecturer/scheduler`, `/lecturer/calendar`, `/lecturer/attendance`, `/lecturer/assessments`, `/lecturer/advising`, `/courses/:allocationId` | Manage assigned course allocations, upload PDF syllabi (`%PDF` validated), manage LMS Week 1–12 materials & assignments, book conflict-free classes via Visual-Occupancy Scheduler (50 rooms), mark attendance & generate rotating QR tokens (24h edit window / AO unlock), delegate scoped TA permissions (excluding grade publishing), enter/lock internal & assessment marks, manage office hours & advisee holds/requests. |
| **`ACADEMIC_OFFICE`** | `/academic-office/profile`, `/academic-office/programs`, `/academic-office/enrollment`, `/academic-office/scheduler`, `/academic-office/exam-control`, `/academic-office/verification`, `/courses/:allocationId` | Govern schools, departments, programmes, courses, semesters & elective windows; assign lecturers & inspect student admissions/holds; override/resolve master timetables via Class Scheduler; create exam schedules (enforced `Jan/Feb` & `May/Jun` months), moderate & publish semester results (GPA/CGPA), unlock attendance/marks, award scholarships, resolve grade appeals, and process employer verifications. |
| **`ID_ADMIN`** | `/admin/profile`, `/admin/users`, `/admin/roles`, `/admin/audit`, `/admin/health` | Create/suspend users & bulk CSV student onboarding, reset passwords (revoking active sessions), edit user civil profiles, manage RBAC roles & ABAC `UserScope` grants, launch/terminate audited support impersonation sessions, inspect active sessions & force-revoke, verify SHA-256 audit hash-chain & export sanitized CSV, toggle module maintenance mode (`503`), switch AI bot mode (`FULL` / `LIGHTWEIGHT`), trigger online SQLite WAL backups, and manage `SystemSetting`. **Barred (`403`) from student grades, attendance, personal timetables, and financial mutations.** |

---

## 5. Security & CIA Highlights

A complete hands-on audit and post-hardening verification across the **Confidentiality, Integrity, and Availability (CIA) Triad**—achieving **`32 PASS` | `0 PARTIAL` | `0 RISK`**—is documented in **[SECURITY_CIA_ANALYSIS.md](SECURITY_CIA_ANALYSIS.md)**.

### Comprehensive Security Features Implemented

#### 1. Authentication & Session Security
- **Password Policy & Bcrypt Hashing:** Minimum 8-character mixed-case + digit + special-character validation (`validate_password_strength()`); all passwords hashed with `bcrypt.gensalt(rounds=12)`.
- **Brute-Force Account Lockout:** 5 consecutive failed logins trigger a 15-minute account lock (`locked_until`) with `LOGIN_FAILED` / `LOGIN_LOCKED_ATTEMPT` audit logging.
- **Mandatory TOTP MFA (`ENABLE_MFA=true`):** Enforced in `.env`, `.env.example`, and `TestingConfig` for `ID_ADMIN` and `ACADEMIC_OFFICE`; `/auth/mfa/disable` is blocked (`403 MFA_MANDATORY_ROLE`).
- **Signed, Hardened Session Cookies:** `URLSafeTimedSerializer`-signed `mais_session` (`Secure; HttpOnly; SameSite=Strict`) and `mais_csrf_token` (`Secure; SameSite=Strict`), trusting Apache's `X-Forwarded-Proto: https` via Werkzeug `ProxyFix`.
- **Idle Timeout & Server-Side Revocation:** 30-minute idle timeout (`SESSION_IDLE_TIMEOUT_MINUTES`), explicit logout revocation, password-reset/suspension bulk revocation, and ID Admin force-revocation.
- **Session Fixation Protection & Concurrent Session Cap:** Re-authenticating revokes any prior cookie session; `MAX_ACTIVE_SESSIONS_PER_USER=3` automatically evicts the oldest active session, purges its AI memory, and logs `SESSION_CONCURRENT_CAP_REVOKED`.
- **Mid-Session Context Anomaly Detection:** Changes in client IP address or `User-Agent` mid-session automatically record `SESSION_CONTEXT_ANOMALY` events in `audit_logs`.

#### 2. Zero-Trust Authorization (Default-Deny, RBAC, ABAC & SoD)
- **Global `/api/*` Default-Deny Guard:** Any `/api/*` endpoint missing `@require_auth` or `@public_endpoint` is automatically rejected (`403 DEFAULT_DENY_ENDPOINT`).
- **Dual-Layer RBAC + ABAC Predicates:** `@require_auth(roles, abac_check)` enforces server-side role checks alongside ownership/scope predicates (`require_self_student`, `require_allocated_lecturer`, `require_mentee_advisor`, `require_department_scope`).
- **Strict Separation of Duties (SoD):** `ID_ADMIN` is explicitly barred (`403 UNAUTHORIZED_ROLE_ACCESS`) from student grades, attendance, LMS spaces, personal timetables, and financial ledgers/payments; TAs are barred from final mark moderation/publication.
- **Audited Support Impersonation:** ID Admin impersonation creates dedicated audited sessions with visible frontend impersonation banners and strict termination controls.
- **Legacy Surface Removal:** Deprecated `backend/agent/` code and legacy `/api/agent/*` / `/api/chat/navigate` routes have been deleted (`404`).

#### 3. Cryptography, PII Protection & Secret Hygiene
- **Full Field-Level Fernet Encryption at Rest (`AES-128-CBC + HMAC-SHA256`):** All **15 `UserProfile` demographic/contact columns** (`chip_card_number`, `student_number`, `study_number`, `birth_date`, `place_of_birth`, `personal_id_number`, `id_card_number`, `passport_number`, `citizenship`, `marital_status`, `health_status`, `permanent_address`, `correspondence_address`, `phone`, `email`), plus `users.mfa_secret_enc`, `users.phone_enc`, `student_profiles.dob_enc`/`address_enc`, `payment_receipts.transaction_ref_enc`, and `system_settings.value_enc` are encrypted in SQLite (`gAAAAAB...`).
- **Automatic PII Migration & Key Alias Support:** `_encrypt_legacy_user_profile_pii()` auto-encrypts legacy plaintext rows on boot; supports both `PII_ENCRYPTION_KEY` and `FIELD_ENCRYPTION_KEY`.
- **Strict Startup Secret Guard (`STRICT_PRODUCTION_SECRETS`):** Refuses startup in hardened production if placeholder `SECRET_KEY` or missing encryption keys are detected, while keeping single-command local evaluation (`cp .env.example .env`) functional.
- **Data Masking & Log Redaction:** Audit log serialization recursively redacts secrets and secondary PII (`***REDACTED***`); directory/API listings mask sensitive identifiers (`mask_pii=True`); public directories expose zero student PII.
- **Repository Hygiene (`.gitignore`):** Excludes `.env`, `.env.*`, `*.pem`, `*.key`, `*.crt`, `ssl/`, runtime SQLite/WAL files, backups, syllabi, and build artifacts.

#### 4. TLS Gateway, Apache Hardening, CSRF & CORS
- **Apache 2.4 TLS 1.2/1.3 Gateway (`mod_ssl`):** Serves HTTPS on `:443` (host `:18443`) using an auto-generated RSA-2048 SAN cert (`localhost`, `127.0.0.1`), redirects plain HTTP `:18080` -> HTTPS `:18443` (`301`), and emits `Strict-Transport-Security: max-age=31536000; includeSubDomains`.
- **Strict CSP Without `'unsafe-inline'`:** Enforces `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'` (zero inline scripts/styles or `dangerouslySetInnerHTML`).
- **Apache Server & Browser Isolation Headers:** `ServerTokens Prod` (`Server: Apache`), `ServerSignature Off`, `TraceEnable Off`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `X-Permitted-Cross-Domain-Policies: none`, and `X-XSS-Protection: 1; mode=block`.
- **CSRF Double-Submit Protection:** Every state-changing request (`POST`, `PUT`, `PATCH`, `DELETE`) verifies `X-CSRF-Token` against `mais_csrf_token` using constant-time `hmac.compare_digest()`.
- **Strict CORS Allowlist:** Explicit `CORS_ORIGINS` list (`https://localhost:18443`, `https://127.0.0.1:18443`, local dev origins) with `supports_credentials=True` (zero wildcard `*`).

#### 5. Input, File, Export & Transactional Integrity
- **Parameterized SQL & Strict `Content-Type` (`415`):** All database queries use SQLAlchemy 2.0 ORM or named bound parameters; JSON mutation endpoints reject non-JSON payloads with `415 UNSUPPORTED_MEDIA_TYPE` (explicitly permitting multipart CSV/PDF uploads).
- **Schema Validation & Upload Limits:** Pydantic v2 payload validation and global `15 MB` `MAX_CONTENT_LENGTH` request cap.
- **CSV Formula-Injection Neutralization:** `sanitize_csv_cell()` / `sanitize_csv_rows()` neutralize leading `=`, `+`, `-`, `@`, `TAB`, and `CR` characters (`'`) across IAM audit and Exams CSV exports.
- **Canonical Path Containment & Safe Downloads:** `resolve_safe_download_path()` (`realpath` + `commonpath`) prevents directory traversal on syllabi and backups; syllabus uploads validate `%PDF` magic bytes; all PDF/CSV downloads set `Content-Disposition: attachment` (`as_attachment=True`).
- **Database & Business-Logic Locks:** SQLite `PRAGMA foreign_keys=ON`, `BEGIN IMMEDIATE` payment/waitlist locking, 4-tier timetable conflict blockers (`409`), fixed `Jan/Feb` & `May/Jun` exam windows, 24h attendance edit windows, and immutable mark locks.

#### 6. Tamper-Evident Audit Trail
- **Cryptographic SHA-256 Hash Chain:** `audit_logs` chains every entry (`prev_hash|ts|actor|action|entity|id|before|after`), verifiable on demand via `GET /api/iam/audit-logs/verify`.
- **Database-Level Immutability Triggers:** SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers (`prevent_audit_update`, `prevent_audit_delete`) abort any tampering attempt (`RAISE(ABORT, ...)`).

#### 7. AI Assistant (`ai_bot`) Isolation & Guardrails
- **Zero Persistent PII / Ephemeral RAM Store:** Conversation history resides strictly in `session_store` (`_STORE`, max 10 turns) and purges immediately on logout, idle timeout, admin revocation, fixation, or concurrent session eviction.
- **Prompt-Injection & Cross-Role Guardrails:** Regex + cross-roll filters (`AI_PROMPT_INJECTION_BLOCKED`), Pydantic structured output validation, read-only user-scoped tools, and route-manifest deep-link filtering.
- **SSRF Protection & Graceful Fallback:** Outbound calls restricted solely to internal `OLLAMA_HOST` (`http://ollama:11434`), falling back cleanly to a deterministic local parser if Ollama is unavailable.

#### 8. Availability, Rate Limiting & Container/Filesystem Hardening
- **Cross-Worker Shared Rate Limiting (`redis:7-alpine`):** Internal-only Redis store (`redis://redis:6379/0`, no exposed host ports) enforces uniform limits across all 4 Gunicorn workers (`10/min` login/MFA, `20/min` AI chat, `5/min` payment & public verification, `200/min` global default).
- **Fault Isolation & WAL Resilience:** Try/except blueprint isolation, per-module `MAINTENANCE` mode (`503`), Gunicorn (`4` workers × `2` threads), SQLite WAL (`busy_timeout=5000`), `/health/ready` readiness probe, and WAL-safe `sqlite3.backup()` snapshots.
- **Container & Filesystem Least Privilege:** All 4 containers enforce `security_opt: [no-new-privileges:true]`, `cap_drop: [ALL]` (minimal required caps only), and CPU/memory caps; `0o700`/`0o600` permissions protect `data/`, `syllabi/`, `backups/`, `mais.sqlite*`, and TLS `server.key`.
- **Zero Build-Time npm Vulnerabilities:** Multi-stage `node:22-alpine` + Vite 7.3.8 frontend build verified clean via `npm audit --audit-level=moderate` (`0` advisories).
---

## 6. Testing & Evaluation Guide

### Automated Test Suite (`pytest`) & Frontend Production Build

Tests execute inside isolated temporary SQLite WAL databases with `01_schema.sql` triggers, seeded institutional data, `ENABLE_MFA=True`, and automatic CSRF handling (`backend/tests/conftest.py`):

```bash
# Run the complete automated test suite (64 tests across 11 files)
docker compose exec -T backend pytest -v

# Run defense-in-depth security regression tests
docker compose exec -T backend pytest tests/test_10_defense_in_depth.py -v

# Verify frontend Vite 7 build + npm audit cleanly via Docker multi-stage build
docker compose build frontend
```

| Test File | Tests | Verification Scope |
|---|---:|---|
| `backend/tests/test_01_rbac_abac_security.py` | 7 | Login lockout (5 failures), mandatory MFA & disable block, CSRF + default-deny, cross-role segregation matrix, ABAC ownership isolation, idle timeout & session revocation |
| `backend/tests/test_02_e2e_academic_flow.py` | 1 | Full academic lifecycle: bulk CSV onboarding, course/schedule/exam setup, attendance & marks entry, moderation/publication, hold/fee Hall Ticket gating, payment & PDF transcript/verification |
| `backend/tests/test_03_fault_isolation.py` | 3 | Module maintenance (`503`) isolation for Finance & AI Bot while core academics stay `200`; Ollama outage resilience fallback |
| `backend/tests/test_04_audit_and_crypto.py` | 4 | Audit log completeness, SHA-256 hash-chain verification, SQLite `BEFORE UPDATE`/`DELETE` immutability triggers, Fernet ciphertext verification |
| `backend/tests/test_05_ai_bot_signoff.py` | 6 | Verified deep links, cross-role route blocking, scoped read-only tool execution, prompt-injection defense, logout session memory purge, AI `FULL`/`LIGHTWEIGHT` mode toggle |
| `backend/tests/test_06_extended_university_features.py` | 9 | Catalog & degree audit, waitlist lifecycle, `.ics` export, rotating QR attendance, TA delegation & grade-lock isolation, grade appeals, administrative holds, anonymous evaluations, ID Admin impersonation |
| `backend/tests/test_06_scheduler_and_lms.py` | 7 | Scaled campus entities, 200-credit / annual 5-course cap & semester lock, fixed WT/ST exam months, scheduler conflicts, portal 4-mode timetables, directory endpoints, Moodle LMS Weeks 1–12 |
| `backend/tests/test_07_scheduler_and_calendar.py` | 11 | 50-room occupancy matrix, free-options recommendations, 409 conflict prevention, hierarchical calendar (semester/month/week), `.ics` export, zero-PII public endpoints, auth-scoped personal calendars |
| `backend/tests/test_08_syllabus_management.py` | 4 | Seeded PDF syllabus download, `404 SYLLABUS_NOT_FOUND`, lecturer `%PDF` upload & student download, invalid/fake non-PDF upload rejection (`400`) |
| `backend/tests/test_09_curriculum_and_tuke_calendar.py` | 5 | All 11 programmes attached to courses/rooms, room metadata on courses, 3-compulsory lock & 2-selectable cap, zero student timetable overlaps, calendar drilldown & export |
| `backend/tests/test_10_defense_in_depth.py` | 7 | All 15 `UserProfile` columns encrypted in raw SQLite, legacy `/api/agent/*` `404`, concurrent session cap (`3`) & AI memory purge, fixation & UA anomaly audit, CSV formula neutralization, strict `415` Content-Type, path containment & `STRICT_PRODUCTION_SECRETS` |
| **Total** | **64** | **64 passed, 0 failed (`npm audit`: 0 vulnerabilities)** |

### Multi-Factor Authentication (TOTP MFA) — How It Works & Generating Live Codes

MAIS enforces **RFC 6238 Time-Based One-Time Passwords (TOTP)** (6-digit codes rotating every 30 seconds via `pyotp`, with `±1` step / 30s clock-skew tolerance):

1. **Role Policy (`ENABLE_MFA=true`):**
   - **Mandatory roles (`ID_ADMIN`, `ACADEMIC_OFFICE`):** Always prompted for TOTP on login when `ENABLE_MFA=true` (active in `.env`, `.env.example`, and `TestingConfig`). Attempting to disable MFA via `POST /api/iam/auth/mfa/disable` is blocked with `403 MFA_MANDATORY_ROLE`.
   - **Optional roles (`STUDENT`, `LECTURER`):** Log in with password only by default, and can opt in via `POST /api/iam/auth/mfa/setup` → `POST /api/iam/auth/mfa/confirm` (or disable later).
2. **2-Step Authentication Flow (`backend/modules/iam/services.py` & `routes.py`):**
   - **Step 1 (`POST /api/iam/auth/login`):** Validates institutional ID/email + Bcrypt password. When MFA is required, **no session cookie is issued yet**—instead the server returns `{"mfa_required": true, "mfa_challenge_token": "...", "role": "..."}` (an HMAC-signed `URLSafeTimedSerializer` token valid for **5 minutes**) and logs `MFA_CHALLENGE_ISSUED`.
   - **Step 2 (`POST /api/iam/auth/mfa/verify`, rate-limited `10/min`):** The backend verifies the 5-minute `mfa_challenge_token`, decrypts the user's Fernet-encrypted Base32 secret (`users.mfa_secret_enc`), and validates the 6-digit `totp_code` (`valid_window=1`). Only upon success does it create a server-side session, set the `Secure; HttpOnly; SameSite=Strict` `mais_session` and `mais_csrf_token` cookies, and log `MFA_LOGIN_SUCCESS`.
3. **Seeded Sandbox TOTP Secrets & Live Code Generation (`ADM001` & `AO001`):**
   - **Option A — Authenticator App:** Add the Base32 secret directly to Google Authenticator, Bitwarden, or 1Password:
     - `ADM001` (`admin@tuke.sk`): `JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP`
     - `AO001` (`office@tuke.sk`): `KRSXG5CTMVRXEZLUKRSXG5CTMVRXEZLU`
   - **Option B — Generate a Live Code via CLI (`pyotp`):**

```bash
# ID_ADMIN (ADM001 / admin@tuke.sk)
docker compose exec -T backend python -c "import pyotp; print(pyotp.TOTP('JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP').now())"

# ACADEMIC_OFFICE (AO001 / office@tuke.sk)
docker compose exec -T backend python -c "import pyotp; print(pyotp.TOTP('KRSXG5CTMVRXEZLUKRSXG5CTMVRXEZLU').now())"
```

### Manual Evaluation Walkthrough (Refer to `TEST_CREDENTIALS.txt`)
All **272 seeded sandbox accounts** (uniform sandbox password: `Mais@2026`) are catalogued in **[TEST_CREDENTIALS.txt](TEST_CREDENTIALS.txt)**. Quick smoke-test sequence:
1. **Unauthenticated Guest Checks:** Visit `https://localhost:18443/directory/programs`, `/directory/timetables`, `/directory/calendar`, and `/verify`. Confirm zero student PII appears and `http://localhost:18080` redirects to HTTPS.
2. **Student Happy Path (`23INF001` — Martin Horváth, KPI, 90% attendance, CGPA 8.60):** Sign in at `https://localhost:18443/login`. Review Dashboard, Academics (elective & waitlist controls + LMS Week 1–12 spaces), Exams (download Hall Ticket PDF), and Fees. Ask the AI Assistant about fees or attendance, then log out.
3. **Student Edge-Case Blocking (`23INF002` — Elena Tóthová, 60% attendance, active `LIBRARY` hold, `100 EUR` unpaid fee):** Verify Exam Hall Ticket / Transcript eligibility is blocked with explicit reasons (`ATTENDANCE_BELOW_75`, active hold, unpaid fee).
4. **Lecturer ABAC & Scheduler (`FAC101` vs. `FAC109`/`FAC111`):** As `FAC101` (`KPI`), view allocated courses, open Class Scheduler to inspect free vs. occupied slots across 50 rooms, mark attendance, upload a PDF syllabus, or open a Course Space. Verify `FAC109` (`KKUI`) cannot mutate `FAC101`'s allocations.
5. **Academic Office (`AO001` / `office@tuke.sk` + TOTP):** Review Programmes, Schedules, Exam Control (moderation/publication), and Verification Requests. Confirm `Jan/Feb` / `May/Jun` exam month enforcement.
6. **ID Admin (`ADM001` / `admin@tuke.sk` + TOTP):** Inspect User Directory, Role & ABAC Scopes, Session & Audit Logs (click **Verify Hash Chain** to verify `VALID`), and System Health (run online SQLite WAL backup or test Finance `MAINTENANCE` toggle). Confirm ID Admin cannot navigate to grade/fee/personal timetable endpoints.

---

## 7. Project Structure & Troubleshooting

### Repository Layout

```text
.
├── .env.example                 # Sanitized environment template (copy to .env)
├── .gitignore                   # Excludes .env, *.key/*.crt, runtime SQLite/WAL, backups, syllabi, dist
├── docker-compose.yml           # 4-service hardened orchestration (ollama, redis, backend, frontend)
├── README.md                    # Evaluator deployment & testing guide (this file)
├── SECURITY_CIA_ANALYSIS.md     # Hands-on CIA Triad audit & post-hardening verification (32/32 PASS)
├── TEST_CREDENTIALS.txt         # Complete directory of all 272 seeded sandbox accounts
├── backend/
│   ├── app.py                   # Flask app factory, ProxyFix, fault-isolated blueprints, core routes
│   ├── config.py                # Env-driven Dev/Test/Prod config, secret validation, Redis limiter, CORS
│   ├── entrypoint.sh            # 0o700/0o600 permissions, SQLite WAL bootstrap, migrations, seeder, Gunicorn
│   ├── core/                    # security.py, audit.py, crypto.py, database.py, seeder.py, limiter.py, etc.
│   ├── modules/
│   │   ├── iam/                 # Auth, MFA, sessions (cap/fixation), users, scopes, impersonation, profiles, backups
│   │   ├── academics/           # Hierarchy, enrollment, 50-room scheduler, calendar, LMS, QR attendance, syllabi
│   │   ├── exams/               # Exam slots/schedules, moderation, transcripts, hall tickets, appeals, public verify
│   │   ├── finance/             # Ledgers, atomic payments, receipts, holds, scholarships, office hours, evaluations
│   │   └── ai_bot/              # Guardrails, role manifest, read-only tools, Ollama orchestrator, RAM session store
│   └── tests/                   # 11 pytest modules (64 tests) + conftest.py
├── data/
│   ├── 01_schema.sql            # 59-table DDL + audit immutability triggers
│   └── 02_seed.sql              # Minimal institutional reference SQL seed
├── frontend/
│   ├── Dockerfile               # 2-stage build (node:22-alpine Vite 7 + npm audit -> httpd:2.4-bookworm TLS)
│   ├── entrypoint.sh            # Auto-generates RSA-2048 self-signed localhost TLS cert on first boot
│   ├── apache/mais-vhost.conf   # HTTP->HTTPS 301, TLS v1.2/1.3, strict CSP (no 'unsafe-inline'), reverse proxy
│   └── src/                     # React 18 SPA (pages/, components/, context/, api/)
└── ollama/
    └── entrypoint.sh            # Auto-pulls gemma3:4b into project-scoped volume ollama_data
```

### Troubleshooting

| Issue | Resolution |
|---|---|
| **Browser warns about self-signed certificate on `https://localhost:18443`** | Expected in local evaluation: Apache auto-generates a self-signed SAN cert (`localhost`, `127.0.0.1`). Click *Advanced -> Proceed* once, or mount trusted certs into `/usr/local/apache2/conf/ssl/server.{crt,key}`. |
| **Port `18443`, `18080`, `18000`, or `11435` already in use** | Edit `FRONTEND_HTTPS_PORT`, `FRONTEND_PORT`, `BACKEND_PORT`, or `OLLAMA_PORT` in `.env` and run `docker compose up -d`. Update `CORS_ORIGINS` in `.env` if changing frontend ports. |
| **Boot fails with `STRICT_PRODUCTION_SECRETS=true refuses startup`** | Expected fail-safe when `STRICT_PRODUCTION_SECRETS=true` with placeholder keys. Set unique `SECRET_KEY` and Fernet `PII_ENCRYPTION_KEY`, or keep `STRICT_PRODUCTION_SECRETS=false` (default in `.env.example`) for local evaluation. |
| **Stale frontend bundle or UI changes not visible in browser** | The multi-stage `frontend/Dockerfile` compiles the Vite production bundle inside Docker. Run `docker compose up --build -d frontend` and hard-refresh (`Ctrl+Shift+R`). |
| **AI Assistant replies with deterministic fallback (`degraded: true`)** | Ollama is still downloading `gemma3:4b` (~4 GB) on first boot, or the `ollama` container is stopped. Monitor via `docker compose logs -f ollama`. Core features remain unaffected. |
| **Account locked or rate-limited (`429`) during testing** | Wait 1 minute (`429`) or 15 minutes (5-failure lockout), or reset rate-limit keys (`docker compose exec -T redis redis-cli FLUSHDB`) / reseed (`docker compose exec backend python -m core.seeder --force`). |

---

## TUKE KPI Student PaaS (Coolify) Deployment

A self-contained, single-file Docker Compose deployment bundle prepared for **TUKE KPI Student PaaS (Coolify)** without a Git repository is available in **[uni-paas-deploy/](uni-paas-deploy/README.md)** and packaged as `tuke-mais-unipaas.tar.gz`. See **[uni-paas-deploy/README.md](uni-paas-deploy/README.md)** for secret generation, Coolify setup (`MAIS` → `production` → **New Resource → Docker Compose**), domain routing (`https://<name>.student.kpi.fei.tuke.sk` → `frontend:80`), and verification of `/openapi.json` and `/health/ready`. Once live, replace `<name>` in **Line 2** of both README files.
