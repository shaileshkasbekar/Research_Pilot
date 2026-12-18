# Deploying ResearchPilot

This guide puts ResearchPilot on one Linux server with HTTPS, using the `docker-compose.yml` in this repository
(MySQL + Redis + API + Celery worker + nginx). It takes about 30 minutes.

## What you need
- A Linux server (Ubuntu 22.04 or 24.04) with **2 vCPU and 4 GB RAM** or more: for example AWS EC2 t3.medium,
  DigitalOcean 4 GB droplet, or Hetzner CX22. Open ports **22, 80 and 443** in its firewall.
- A domain name (for example `research.example.com`) with an **A record** pointing to the server's IP address.
- Your **Groq API key** (and optionally a Tavily key).
- Optional: an SMTP account for emails (password reset, verification). Gmail works with an *app password*.

## 1. Install Docker on the server
```bash
ssh ubuntu@YOUR_SERVER_IP
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker
docker compose version     # should print v2.x
```

## 2. Get the code
```bash
git clone https://github.com/shaileshkasbekar/Research_Pilot.git researchpilot
cd researchpilot
```

## 3. Create the `.env` file (never commit it)
```bash
cp .env.example .env
nano .env
```
Set at least:
```ini
GROQ_API_KEY=your-groq-key
TAVILY_API_KEY=your-tavily-key            # optional, makes search more reliable
JWT_SECRET=<output of: python3 -c "import secrets; print(secrets.token_urlsafe(48))">
MYSQL_PASSWORD=<a long random password>
MYSQL_ROOT_PASSWORD=<another long random password>
APP_BASE_URL=https://research.example.com
CORS_ORIGINS=https://research.example.com

# Emails (optional; without them the links are written to the backend log)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=you@gmail.com
SMTP_PASSWORD=your-16-character-app-password
SMTP_FROM=ResearchPilot <you@gmail.com>
```

## 4. Start the stack
```bash
docker compose up -d --build
docker compose ps                         # all services "running" / "healthy"
curl -s http://localhost:8080/api/health  # "status": "ok", "schema_revision": "0003"
```
The database tables are created by the migrations when the API starts.

## 5. Add HTTPS with Caddy
Caddy gets and renews a free Let's Encrypt certificate automatically.
```bash
sudo apt install -y caddy
sudo tee /etc/caddy/Caddyfile >/dev/null <<'CADDY'
research.example.com {
    encode gzip
    reverse_proxy localhost:8080 {
        flush_interval -1          # keep live progress (Server-Sent Events) streaming
    }
    request_body {
        max_size 12MB              # document uploads
    }
}
CADDY
sudo systemctl reload caddy
```
Open `https://research.example.com`, create an account and run a **Quick** research.

To make sure the site is only reachable through HTTPS, block port 8080 from outside (Caddy reaches it on localhost):
```bash
sudo ufw allow OpenSSH && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw enable
```

## 6. Everyday operations
| Task | Command |
|---|---|
| See logs | `docker compose logs -f backend worker` |
| Update to the latest code | `git pull && docker compose up -d --build` (migrations run automatically) |
| Restart | `docker compose restart` |
| Stop | `docker compose down` (data stays in Docker volumes) |
| Back up the database | `docker compose exec mysql sh -c 'mysqldump -u root -p"$MYSQL_ROOT_PASSWORD" researchpilot' > backup-$(date +%F).sql` |
| Restore a backup | `docker compose exec -T mysql sh -c 'mysql -u root -p"$MYSQL_ROOT_PASSWORD" researchpilot' < backup.sql` |

Back up regularly: copy the `.sql` file off the server (for example with `scp`). The vector store (`chroma` volume)
can be rebuilt by re-running research, so the database is what matters.

## 7. Checklist before sharing the site
- [ ] `JWT_SECRET` is long and random (the API refuses to start in production with the default).
- [ ] `.env` is not in git (`git status` must not list it).
- [ ] HTTPS works and port 8080 is not open to the internet.
- [ ] `APP_BASE_URL` is your https address, so emailed links point to the right site.
- [ ] A test email arrives (Settings → Send verification email).
- [ ] `MAX_RESEARCH_PER_DAY` and the rate limits suit your Groq plan.
- [ ] Database backups are scheduled (for example a daily `cron` job running the backup command).

## Scaling notes
- Research runs go through Redis to the **worker** service. For more parallel runs, raise `--concurrency` in
  `docker-compose.yml` or run more workers: `docker compose up -d --scale worker=3`.
- The scheduled-refresh checker runs in the **backend** service. If you run several backend containers, set
  `REFRESH_SCHEDULER_ENABLED=false` on all but one.
- Managed alternative on AWS: ECS Fargate (backend, worker, frontend), RDS MySQL, ElastiCache Redis, and EFS for the
  vector store volume.
