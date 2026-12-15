---
app-url: https://<name>.student.kpi.fei.tuke.sk
---

# TUKE MAIS — KPI Student PaaS (Coolify) Deployment Guide

Self-contained, single-file Docker Compose deployment bundle for **Modular Academic Information System (TUKE MAIS)** on **TUKE KPI Student PaaS (Coolify)** without requiring a Git repository.

> **After deployment:** Replace `<name>` in **Line 2** (`app-url`) above and in `CORS_ORIGINS` with your live Coolify subdomain.

---

## 1. Bundle Architecture

All 4 services run on the isolated internal Docker bridge network `mais-net` with **no fixed host port bindings**, `security_opt: [no-new-privileges:true]`, `cap_drop: [ALL]`, and conservative resource limits sized for shared student PaaS hosts (~3.9 GB RAM max with `gemma3:1b`; ~1.4 GB if `OLLAMA_PULL_ON_START=false`).

| Service | Image / Build | Internal Port | Volume | Role |
|---|---|---|---|---|
| **`frontend`** | `./frontend` (`node:22-alpine` → `httpd:2.4-bookworm`) | `80` (exposed to Coolify Traefik) | — | Compiled React/Vite SPA, strict CSP/HSTS/security headers, reverse proxy for `/api/`, `/health/ready`, and `/openapi.json` |
| **`backend`** | `./backend` (`python:3.11-slim-bookworm`, non-root `maisuser`) | `5000` | `mais_data:/app/data` | Gunicorn WSGI (`2` workers × `2` threads), Flask 3 API, baked `init_sql/*.sql`, SQLite WAL (`0700`/`0600`), `/health/ready`, `/openapi.json` |
| **`redis`** | `redis:7-alpine` | `6379` | — | Internal cross-worker Flask-Limiter store (`96mb` LRU cap, no host port) |
| **`ollama`** | `ollama/ollama:latest` | `11434` | `ollama_data:/root/.ollama` | Fault-isolated local LLM for `ai_bot` (`gemma3:1b` default, deterministic fallback if disabled/offline) |

### Key PaaS Adaptations vs. Local Evaluation Stack
- **Single-file Coolify Compose:** Combines base services, production hardening, resource limits, Redis rate limiting, and reverse proxy routing in one `docker-compose.yml`.
- **Traefik TLS termination (no redirect loop):** Apache listens on HTTP `:80` behind Coolify's Let's Encrypt Traefik proxy (no self-signed cert generation, no `301` redirect to `:18443`), forwards `X-Forwarded-Proto: https` (`setifempty`), and Flask applies `ProxyFix` with `PROXY_HOPS=2`.
- **OpenAPI & Readiness routing:** `GET /openapi.json` is generated dynamically from Flask routes (OpenAPI 3.0.3) and explicitly proxied by Apache ahead of the SPA rewrite rule (`!^/openapi\.json$`) so it is never swallowed by `index.html`.
- **Zero host bind mounts:** `01_schema.sql` and `02_seed.sql` are baked into `/app/init_sql/` inside the `backend` image, and Ollama's startup script is embedded directly in `docker-compose.yml`. Fresh `mais_data` volumes self-initialize SQLite WAL, enforce `chmod 700` on dirs and `chmod 600` on DB/WAL/backup files, apply migrations, and run the idempotent seeder automatically.

---

## 2. Generate Fresh Secrets (Before Deploying)

Never reuse development placeholders. Generate two unique values locally:

```bash
# SECRET_KEY (Flask session & CSRF signing)
python3 -c "import secrets; print(secrets.token_urlsafe(48))"

# PII_ENCRYPTION_KEY (Fernet AES-128-CBC + HMAC-SHA256 for PII & MFA secrets)
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Store `PII_ENCRYPTION_KEY` safely—changing it later without migrating data makes existing encrypted database fields unreadable.

---

## 3. Step-by-Step Deployment in TUKE KPI Student Coolify

1. **Transfer the archive to the target Docker host** (if building from the uploaded tarball):
   ```bash
   scp tuke-mais-unipaas.tar.gz <user>@<paas-host>:~/
   ssh <user>@<paas-host> "tar -xzf tuke-mais-unipaas.tar.gz && ls -la uni-paas-deploy"
   ```
   *(If Coolify deploys directly via its UI Docker Compose editor without Git, ensure the build contexts `./backend` and `./frontend` are available in the extracted `uni-paas-deploy/` directory on the build server, or upload the directory contents into the Compose workspace.)*

2. **Create the resource in Coolify:**
   - Open your **KPI Student Coolify** dashboard.
   - Select the **`MAIS`** project → **`production`** environment.
   - Click **New Resource → Docker Compose** (no-Git / raw Compose mode).
   - Paste or load `uni-paas-deploy/docker-compose.yml`.

3. **Configure Environment Variables (from `.env.example`):**
   - `FLASK_ENV=production`
   - `STRICT_PRODUCTION_SECRETS=true`
   - `SECRET_KEY=<generated value from Step 2>`
   - `PII_ENCRYPTION_KEY=<generated Fernet key from Step 2>`
   - `COOKIE_SECURE=true`
   - `ENABLE_MFA=true`
   - `PROXY_HOPS=2`
   - `CORS_ORIGINS=https://<name>.student.kpi.fei.tuke.sk`
   - `RATELIMIT_STORAGE_URI=redis://redis:6379/0`
   - `GUNICORN_WORKERS=2`
   - `OLLAMA_MODEL=gemma3:1b` *(or `qwen2.5:0.5b` / `OLLAMA_PULL_ON_START=false` if RAM is constrained; `gemma3:4b` + `OLLAMA_MEM_LIMIT=6g` if >= 6 GB free)*

4. **Configure the Public Domain:**
   - Attach **`https://<name>.student.kpi.fei.tuke.sk`** to the **`frontend`** service on internal port **`80`**.
   - Do **not** attach public domains to `backend`, `redis`, or `ollama`.
   - Enable Coolify automatic HTTPS / Let's Encrypt certificate provisioning.

5. **Deploy:**
   - Click **Deploy** and wait for `redis`, `backend`, and `frontend` to report **healthy**.
   - On first boot, `backend` automatically initializes `mais.sqlite` (WAL mode + audit triggers), runs migrations, seeds institutional data, and generates course syllabus PDFs into `mais_data:/app/data`.

---

## 4. Post-Deployment Verification

Replace `<name>` with your assigned subdomain:

```bash
# 1. Health & readiness probe (expect HTTP 200, "status": "READY", "database": "CONNECTED", all 5 modules "ONLINE")
curl -fsS https://<name>.student.kpi.fei.tuke.sk/health/ready

# 2. OpenAPI schema (expect HTTP 200, Content-Type: application/json, "openapi": "3.0.3")
curl -fsSI https://<name>.student.kpi.fei.tuke.sk/openapi.json | head -n 10
curl -fsS https://<name>.student.kpi.fei.tuke.sk/openapi.json | head -c 400

# 3. Verify SPA shell & hardened headers (CSP, HSTS, X-Frame-Options: DENY, nosniff)
curl -fsSI https://<name>.student.kpi.fei.tuke.sk/login

# 4. Run full automated test suite inside backend (uses isolated temp SQLite WAL DB)
docker compose exec -T backend pytest -v
```

Once verified live, update `<name>` in **Line 2** of this `README.md` (and the repository root `README.md` frontmatter if submitting alongside it).

---

## 5. Memory & Troubleshooting Notes

| Symptom | Fix |
|---|---|
| `ollama` OOM-killed or slow first boot | Set `OLLAMA_MODEL=qwen2.5:0.5b` + `OLLAMA_MEM_LIMIT=1536m`, or set `OLLAMA_PULL_ON_START=false` + `OLLAMA_MEM_LIMIT=512m` (core portal stays 100% online with deterministic AI fallback). |
| `backend` exits with `STRICT_PRODUCTION_SECRETS=true refuses startup` | Set valid non-placeholder `SECRET_KEY` (≥16 chars, recommended 48-byte urlsafe) and Fernet `PII_ENCRYPTION_KEY` in Coolify environment variables. |
| `/openapi.json` returns HTML instead of JSON | Confirm Coolify routes to `frontend:80` using this bundle's `frontend/apache/mais-vhost.conf` (which proxies `/openapi.json` before SPA fallback). |
| Cookies not persisting after login | Verify `COOKIE_SECURE=true`, HTTPS is active on `https://<name>.student.kpi.fei.tuke.sk`, `CORS_ORIGINS` matches exactly (no trailing slash), and `PROXY_HOPS=2`. |
