# Public read-only deployment (v0)

```
browser ── Vercel (static web)
   └────── HTTPS ── Caddy :443 on EC2 (DuckDNS name) ── FastAPI 127.0.0.1:8000 ── Supabase Postgres
                    the NEO collector runs on the same instance and has priority
```

The API runs with `PUBLIC_READONLY=true`: no writes, no Ops routes, per-IP limits
(`docs/PUBLIC_API_AUDIT.md`). The owner performs every step. Never put the instance IP,
the hostname, a password or a connection string into this repository.

## Read before you start

1. **With empty `ops` tables the public site is not complete.** The dump never copies
   `ops.*`. The restore creates the four tables the API queries, empty. In a one-session
   rehearsal, compared with the full database:

   | Screen / field | Effect of empty `ops` |
   |---|---|
   | Session list (Overview, session menu, command palette) | **empty**: it is built from `ops.stage_run` |
   | `/health`, landing proof strip | no latest session; 0 sessions; no ingest time; 24 of 30 lock rows "unknown" |
   | Foreign flow and book pages | quality `STALE` instead of `DEGRADED`; DQ reasons gone |
   | Context bar | no ingest freshness |
   | Pre-trade | same numbers; integrity `UNAVAILABLE`, so the module B "visible depth unreliable" flag is **lost** |
   | Risk overview | no rejected pre-trade list (it comes from `ops.audit_log`) |
   | Unchanged | market strip, pre-trade numbers, portfolio, order lifecycle, daily DQ summary (from `reports/dq`) |

   Decide how to handle this before publishing the URL. Showing the site as it is means
   showing wrong quality labels and a weaker pre-trade warning.

2. **Database size.** Measured locally on 2026-11-29: 9,600 MB in total.

   | Table | Size | In the public dump |
   |---|---|---|
   | flow.foreign_snapshot | 3,516 MB | schema only |
   | deriv.future_snapshot | 3,049 MB | by session |
   | analytics.metric | 1,529 MB | by session |
   | mkt.quote_snapshot | 1,027 MB (84 MB is the new day index) | by session |
   | analytics.bar | 354 MB | by session |
   | analytics.book_event | 49 MB | by session |
   | mkt.index_snapshot | 27 MB | by session |
   | analytics.alert, ref.daily_bar | 7 MB, 6 MB | by session, full |
   | risk.*, exec.*, other ref.* | under 2 MB together | full |
   | ops.* | about 10 MB | **never** |

   `infra/db/measure_size.sh` prints the current figures. Its upper estimates are about
   0.73 GB for 1 session, 1.5 GB for 2, 2.2 GB for 3, 3.6 GB for 5 and 6.0 GB for all 9.
   A real 1-session restore into plain PostgreSQL measured **493 MB** (78 MB compressed dump).
   That leaves no room on a 500 MB plan, so check Supabase's current disk limits and plan
   for a paid tier.

3. **Which sessions to include.** The landing page and Method examples use order 42 and
   alerts from 2026-11-16 to 2026-11-23. A shorter window keeps the order itself (`exec` is
   dumped in full) but loses examples and market data of sessions outside the window.

4. **The DuckDNS name exposes the instance address.** Anyone who knows the name can
   resolve it, the web bundle contains it, and certificate transparency logs publish it.
   That address is the one on the NEO whitelist. It stays out of the repository but is no
   longer private. Only the move to Cloudflare Tunnel (last section) hides it.

5. **Data redistribution.** The site republishes data derived from NEO and SSI feeds.
   Check both providers' terms first.

## 1. Reboot and check the collector

Do this **outside trading hours** (after 15:15 on a weekday, or at the weekend).

```bash
systemctl is-enabled undercurrent-collector   # must print: enabled
sudo reboot
# reconnect, then:
systemctl status undercurrent-collector --no-pager
journalctl -u undercurrent-collector -b --no-pager | tail -50
chronyc tracking | grep -E 'Leap status|System time'
cd /home/ubuntu/Undercurrent && uv run python -m undercurrent.collector.health_cli
free -h
```

Expected: the unit is active, the clock is synchronised, and the health snapshot is fresh.
Outside a session `msg_per_min` can be 0.

Then protect the collector. Copy `infra/ec2/undercurrent-collector.service.d-priority.conf`:

```bash
sudo install -D -m 644 undercurrent-collector.service.d-priority.conf \
  /etc/systemd/system/undercurrent-collector.service.d/10-priority.conf
sudo systemctl daemon-reload
sudo systemctl restart undercurrent-collector     # outside trading hours only
cat /proc/$(systemctl show -p MainPID --value undercurrent-collector)/oom_score_adj   # -800
chmod 600 /home/ubuntu/Undercurrent/.env
chmod 750 /home/ubuntu
```

## 2. Swap (2 GB, persistent)

The instance has 1.9 GB RAM and no swap.

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
echo 'vm.swappiness=10' | sudo tee /etc/sysctl.d/99-undercurrent.conf
sudo sysctl --system | grep swappiness
swapon --show && free -h && sudo findmnt --verify | tail -3
```

Check the disk first (`df -h /`): the swapfile and the API checkout need free space, and
bronze files must keep growing.

## 3. Supabase

### Region

The database region must match the instance region.

- The EC2 runbook (`infra/ec2/README.md`) **does not record a region**.
- The only record in the repository is the architecture diagram in `docs/PLAN.md` (line 53):
  **`ap-southeast-1`** (Singapore).

Confirm it on the instance before creating the project. This prints the region only:

```bash
TOKEN=$(curl -s -X PUT http://169.254.169.254/latest/api/token \
  -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
  http://169.254.169.254/latest/meta-data/placement/region; echo
```

### Create, dump, restore (from the machine that holds the full database)

1. In Supabase, create a project in that region with PostgreSQL 15 or newer. Do not enable
   TimescaleDB: the dump is plain PostgreSQL. In the Data API settings, do **not** add any
   of `ref, mkt, flow, deriv, analytics, exec, risk, ops` to the exposed schemas.
2. The local database must be at the current migration (this adds the day-query index):
   `uv run alembic upgrade head`.
3. With no ingest or cycle running:

   ```bash
   infra/db/measure_size.sh 1 3 5
   infra/db/dump_public.sh --sessions N          # omit --sessions for everything
   ```

4. Restore with the **owner** connection string. Use the session pooler or direct
   connection on port 5432, with `?sslmode=require`. `read -s` keeps it out of the shell
   history; the client does see it in the local container's process list while it runs.

   ```bash
   read -rs TARGET_DATABASE_URL && export TARGET_DATABASE_URL
   infra/db/restore_public.sh var/public_dump/<stamp>
   ```

   It must end with `ops rows in target: 0` and `restore verified`. It refuses a target
   that already has these tables and never drops anything. To load newer data, restore
   into a new project or database, then switch `DATABASE_URL`.

5. Create the SELECT-only role. Generate the password into your password manager, then in
   an owner `psql` session (in the same container:
   `docker exec -it undercurrent-db-1 psql "<owner url>"`):

   ```
   \prompt 'role password: ' role_password
   ```

   followed by the contents of `infra/db/readonly_role.sql`. The final query must return no
   rows. Use a long hexadecimal password (`openssl rand -hex 24`) so it needs no URL encoding.
6. The API's connection string uses the role through the **session pooler** (port 5432, not
   the transaction pooler on 6543):
   `postgresql+psycopg://uc_public_ro.<project-ref>:<password>@<pooler-host>:5432/postgres?sslmode=require`.
   The API opens at most 8 connections; make sure the pooler's pool size is at least that.

## 4. DuckDNS

1. In DuckDNS, create a name and set its address to the instance's Elastic IP. The address
   is static, so no update client or token is needed on the server.
2. `dig +short <name>.duckdns.org` must return the Elastic IP.
3. Read point 4 of "Read before you start" again.

### Security group checklist

| Port | Source | Why |
|---|---|---|
| 443/tcp | 0.0.0.0/0 (and ::/0 only if used) | HTTPS |
| 80/tcp | 0.0.0.0/0 (and ::/0 only if used) | ACME challenge and redirect to HTTPS |
| 22/tcp | **owner IP/32 only** | SSH |

- [ ] No other inbound rule. In particular **no 8000** (API), **no 5432/6543** (database),
      and no collector port.
- [ ] No "all traffic" rule from anywhere, in any security group attached to the instance.
- [ ] UFW agrees: `sudo ufw allow 80,443/tcp`; SSH stays limited to the owner IP;
      `sudo ufw status verbose`.
- [ ] From another network, `nc -vz <name> 8000` fails.

## 5. Caddy

Install Caddy from its official apt repository
(<https://caddyserver.com/docs/install#debian-ubuntu-raspbian>). Then copy
`infra/ec2/Caddyfile` to `/etc/caddy/Caddyfile` and give the service the hostname:

```bash
sudo systemctl edit caddy
#   [Service]
#   Environment=UC_PUBLIC_HOST=<name>.duckdns.org
sudo UC_PUBLIC_HOST=<name>.duckdns.org caddy validate --config /etc/caddy/Caddyfile
sudo systemctl restart caddy
journalctl -u caddy --no-pager | grep -i certificate | tail -5
```

Until step 6 is done, `https://<name>/v1/mode` returns 502 and `https://<name>/` returns 404.

## 6. API unit

### User and files

```bash
sudo adduser --disabled-password --gecos '' ucapi
sudo -u ucapi sh -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
sudo -u ucapi mkdir -p /home/ucapi/Undercurrent-api
```

Copy only these paths from your machine. An include list means `.env`, tokens and bronze
files cannot be copied by mistake:

```bash
rsync -aR --exclude '__pycache__' \
  ./src ./configs ./docs/locks ./pyproject.toml ./uv.lock ./AGENTS.md ./alembic.ini \
  ./reports/dq ./reports/tca ./infra/ec2 \
  ubuntu@<host>:/tmp/uc-api/
# on the instance:
sudo rsync -a /tmp/uc-api/ /home/ucapi/Undercurrent-api/
sudo chown -R ucapi:ucapi /home/ucapi/Undercurrent-api && rm -rf /tmp/uc-api
```

- `reports/dq` and `reports/tca` are git-ignored, but the API reads them.
- `AGENTS.md` is needed because `pyproject.toml` names it as the package readme.

Install, outside trading hours (it uses CPU, disk and memory):

```bash
sudo -u ucapi sh -c 'cd ~/Undercurrent-api && nice -n 10 ~/.local/bin/uv sync --frozen --no-dev'
```

### Environment and service

```bash
cd /home/ucapi/Undercurrent-api
sudo install -o ucapi -g ucapi -m 600 infra/ec2/api.env.example .env
sudo -u ucapi nano .env        # DATABASE_URL (read-only role), UC_CORS_ORIGIN
sudo install -m 644 infra/ec2/undercurrent-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now undercurrent-api
systemctl status undercurrent-api --no-pager
curl -s http://127.0.0.1:8000/v1/mode        # "public_readonly": true
sudo ss -ltnp | grep -E ':8000'              # 127.0.0.1 only
```

Never add `NEO_*` or `SSI_*` to this `.env`; the public API refuses to start with them.

The unit runs one uvicorn worker, caps memory at 700 MB, restarts on failure, hides
`/home/ubuntu` from the process, and ranks below the collector for CPU and OOM. Inside the
API, one compute request runs at a time (four more may wait up to 15 s, then 503 with a
Vietnamese and English message), reads are limited to 600/min and computes to 30/min per
IP, and the database pool has 8 connections.

## 7. Vercel

1. Import the repository. Set **Root Directory** to `web` and keep **"Include files outside
   of the Root Directory"** enabled: the build imports `content/` inside `web/` and
   `configs/analytics.yaml` above it. `web/vercel.json` sets the build and the `/app/*`
   rewrites.
2. Environment variables:

   | Name | Value |
   |---|---|
   | `VITE_API_BASE` | `https://<name>.duckdns.org/v1` |
   | `VITE_SENTRY_DSN_WEB` | the web project DSN, or leave unset to disable |
   | `VITE_SENTRY_ENVIRONMENT` | for example `public` |

   **Do not set `VITE_UC_API_KEY`.** Every `VITE_*` value is published in the bundle. The
   build fails on Vercel if the key is set or if `VITE_API_BASE` is not `https://`.
3. Deploy. Put the production origin (`https://<project>.vercel.app`, no path) into
   `UC_CORS_ORIGIN` on the instance and run `sudo systemctl restart undercurrent-api`.
   Preview deployments have other origins and are refused unless you list them.

## 8. Smoke tests

### From any machine

```bash
H=https://<name>.duckdns.org
curl -s $H/v1/mode
curl -s -o /dev/null -w '%{http_code}\n' -X POST $H/v1/sim/orders           # 403
curl -s -o /dev/null -w '%{http_code}\n' $H/v1/pipeline                     # 404
curl -s -D - -o /dev/null -H 'Origin: https://evil.example' $H/v1/mode | grep -ci access-control  # 0
curl -s -D - -o /dev/null -H 'Origin: https://<project>.vercel.app' $H/v1/mode | grep -i access-control
```

In a browser, in Vietnamese and in English: open the landing page; reload a deep link
`/app/front/pretrade`; check there is no Vận hành workspace and no simulated-order button;
open `/app/ops/pipeline` and see "page not found"; check the console shows no CORS error.

### Memory and collector priority (during a trading session, on the instance)

The collector's message rate follows the market, so run this in continuous trading
(for example 09:30–11:00) and compare with the baseline taken just before the load.

```bash
sudo python3 /home/ucapi/Undercurrent-api/infra/ec2/smoke_public.py \
  --base-url https://<name>.duckdns.org --date <session in the public database> \
  --unit undercurrent-api \
  --collector-health /home/ubuntu/Undercurrent/var/collector_health.json
free -h; swapon --show
journalctl -u undercurrent-collector --since '-10 min' --no-pager | grep -ciE 'disconnect|error'
```

It runs three rounds of 20 parallel reads and 5 pre-trade calls. It fails if any request
fails, if API resident memory reaches 700 MB, or if the median `msg_per_min` during or
after the load is below 80 % of the 90-second baseline. If the collector rate drops, stop
the API (`sudo systemctl stop undercurrent-api`) and investigate: the collector comes first.
Run it at most once per few minutes, or the per-IP compute limit answers 429.

**Record the numbers:**

| Date, time | Session phase | RSS idle / peak (MB) | Reads median / max (ms) | Pre-trade median / max (ms) | msg/min baseline / during / after | Swap used | Result |
|---|---|---|---|---|---|---|---|
| 2026-11-29, local rehearsal (not EC2) | no collector | 73 / 278–290 | 410–567 / 3372 | 689–1193 / 2446 | not measured | not measured | pass after the pool fix |
| | | | | | | | |

The rehearsal ran on a developer machine against a local one-session restore. Expect
slower times on 2 vCPU with a remote database, and measure memory again there.

### Rollback

`sudo systemctl disable --now undercurrent-api caddy`, then remove the 80/443 rules. The
collector is not affected. To remove the web app, delete the Vercel deployment.

## Later

**Cloudflare Tunnel and an own domain.** For the application this changes environment only:
`VITE_API_BASE` on Vercel (redeploy) and `UC_CORS_ORIGIN` on the API (restart). On the
instance, install `cloudflared`, point the tunnel at `http://127.0.0.1:8000`, then stop
Caddy and close 80 and 443. `cloudflared` connects from loopback, so the existing
`--forwarded-allow-ips=127.0.0.1` applies; after the switch, confirm that two different
client networks get separate rate limits. Move to a new Elastic IP only if you also update
the NEO whitelist: the old address has already been published through DNS.

**v1, the daily cycle on EC2.** It does not fit next to the collector and the API on this
instance: the project's per-process budget for the cycle is 1.5 GB. It needs a 4 GB
instance, or scheduling at night outside trading hours with the API stopped, measured first.
