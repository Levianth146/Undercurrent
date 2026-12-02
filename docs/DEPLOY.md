# Public read-only deployment (v0)

**🇬🇧 At a glance.** The runbook for publishing the read-only public site: one EC2 instance (collector + read-only API + database), Cloudflare Tunnel in front, a static web app on Vercel. The **owner performs every step**; never put the instance's public IP, hostname, passwords, tunnel ID or connection strings into the repository, DNS, a screenshot or any published file. Run steps that restart the collector or load the instance **outside trading hours** (after 15:15 on a weekday, or at the weekend). Steps: 0 what the public database holds · 1 disk and RAM budgets · 2 reboot and check the collector · 3 swap · 4 Elastic IP and security group · 5 database · 6 dump, copy, restore · 7 API unit · 8 domain · 9 Cloudflare Tunnel · 10 Vercel · 11 smoke tests and caching · 12 refresh after each re-lock · 13 bronze retention · rollback. Design background: [`ARCHITECTURE.en.md`](ARCHITECTURE.en.md#13-deployment); endpoint audit: [`PUBLIC_API_AUDIT.md`](PUBLIC_API_AUDIT.md). Readers who only want to try the product do **not** need this page; see [`README.en.md`](../README.en.md#8-quick-start).

**🇻🇳 Tóm tắt.** Sổ tay công bố bản công khai chỉ đọc: một máy EC2 (collector + API chỉ đọc + CSDL), Cloudflare Tunnel phía trước, web tĩnh trên Vercel. **Chủ dự án tự thực hiện mọi bước**; không đưa IP công khai của máy, tên miền, mật khẩu, ID tunnel hay chuỗi kết nối vào repo, DNS, ảnh chụp hay bất kỳ tệp công bố nào. Các bước khởi động lại collector hoặc làm nặng máy phải chạy **ngoài giờ giao dịch** (sau 15:15 ngày thường, hoặc cuối tuần). Các bước: 0 CSDL công khai chứa gì · 1 ngân sách đĩa và RAM · 2 khởi động lại và kiểm tra collector · 3 swap · 4 Elastic IP và nhóm bảo mật · 5 CSDL · 6 dump, chép, khôi phục · 7 unit API · 8 tên miền · 9 Cloudflare Tunnel · 10 Vercel · 11 kiểm tra nhanh và cache · 12 làm mới sau mỗi lần khoá lại · 13 lưu giữ bronze · hoàn tác. Nền tảng thiết kế: [`ARCHITECTURE.md`](ARCHITECTURE.md#13-triển-khai); kiểm toán endpoint: [`PUBLIC_API_AUDIT.md`](PUBLIC_API_AUDIT.md). Người chỉ muốn dùng thử sản phẩm **không cần** trang này; xem [`README.md`](../README.md#8-bắt-đầu-nhanh).

> The detailed runbook below is in English. / Phần sổ tay chi tiết bên dưới bằng tiếng Anh.


```
browser ── Vercel (static web)
   └────── HTTPS ── Cloudflare ══ tunnel (outbound from EC2) ══ cloudflared
                                                                   │ 127.0.0.1:8000
                                          NEO collector            FastAPI (PUBLIC_READONLY)
                                          (has priority)           │ 127.0.0.1:5432
                                                                   Postgres + TimescaleDB
                                                                   (docker compose, 512 MB)
```

One EC2 instance: `ap-southeast-1`, t3.small (2 vCPU, 1.9 GB), 58 GB root disk (9.7 GB used
when this was written), Elastic IP attached. The API runs with `PUBLIC_READONLY=true`: no
writes, no Ops routes, per-IP limits, 16 KB request bodies (`docs/PUBLIC_API_AUDIT.md`).

The owner performs every step. **Never put the instance's public IP into DNS, this
repository, a screenshot or any published file.** Also keep the hostname, passwords, the
tunnel ID and connection strings out of the repository.

Run every step that restarts the collector or loads the instance **outside trading hours**
(after 15:15 on a weekday, or at the weekend).

## 0. Read before you start

### What the public database holds

Market data and analytics for **the locked days** of `docs/locks/hashes_lock.json` (8 days,
2026-11-16 to 2026-11-26, when this was written; a day that is ingested but not locked is not
published), the simulated orders and portfolios, and a **limited ops export**
(`infra/db/ops_export.py`). `ref.*`, `risk.*` and `exec.*` are copied in full. The ops
export is an allowlist; adding a column or an audit action needs a new owner approval.

| Table | Exported columns | Rows |
|---|---|---|
| `ops.stage_run` | session_date, stage, status, finished_at, input_fingerprint (**only** the stale-data marker `DIRTY:` or empty), output_hashes (**only** run_id, config_hash and the three content hashes) | all stages |
| `ops.dq_issue` | session_date, issue_type, severity, symbol, source, details (**scrubbed**) | all issues |
| `ops.audit_log` | action, entity, entity_id, after_state (**only** run_id, config_hash) | `ENGINE_RUN`, the latest per day and config |
| `ops.conn_event` | nothing (empty table) | none |

In `details`, a key naming a file, path, host, address or credential is dropped, and a value
holding a path, URL, host name, IP address or token becomes `[redacted]`. An identifier or
hash with an unexpected format stops the export. The restore fails if any column outside
the allowlist holds a value.

### What differs from the full database

Two rehearsals on 2026-11-30 restored into the capped container and ran the same API
requests against the full and the restored database:

- **8 locked days (what ships):** 119 requests, the same status code everywhere. All 80
  per-day requests were identical, including 48 pre-trade calls, and so were all 8
  data-quality days. Session list, calendar, context, health and landing differ only because
  the source also held an unlocked day.
- **All 9 ingested days (to isolate the effect of the export):** 130 requests. Those five
  screens were identical too. Only the points below differed.

- **Risk overview: the list of rejected pre-trade checks is empty.** It comes from
  `PRETRADE` audit rows, which are not on the allowlist. In public mode the screen says
  "Bản công khai chỉ đọc nên không lưu lệnh của người xem; mục này chỉ có ở bản chạy nội
  bộ." ("The public version is read-only and does not store viewers' orders; this section is
  only available on the internal deployment.") instead of showing an empty table.
- Book timeline: in the rehearsals, markers sharing a timestamp could come in another
  order. The query now also sorts by `event_id`, which the dump copies. The rehearsals were
  not repeated after that change.
- `data_as_of` values taken from the current clock differ, as they would between two calls.
- `ops.conn_event` is not exported. It was empty in the source too; if the source starts
  filling it, connection counts on the public site will stay at zero.
- A future `WS_DISCONNECT` issue is exported without its time, so the public pre-trade
  would treat the whole day as disconnected.

`flow.foreign_snapshot` is restored **without rows** (3.5 GB in the full database). Its only
public use is a fallback on the data-quality page, which the exported
`FOREIGN_SEED_LATE` issues make unnecessary. To include it, change its line in
`infra/db/public_tables.txt` to `by_date` and redo the disk budget.

### Data redistribution

The site republishes data derived from NEO and SSI feeds. Check both providers' terms before
publishing the URL.

## 1. Budgets

### Disk (58 GB root)

| Item | GB | Basis |
|---|---|---|
| Used before this deployment | 9.7 | instance |
| Swapfile | 2.0 | step 3 |
| Docker engine and TimescaleDB image | 3.0 | image is 2.6 GB uncompressed (measured) |
| API checkout and virtualenv | 1.0 | estimate |
| Public database, 8 sessions, with WAL | 4.4 | measured (database 3.5, the rest mostly WAL) |
| Logs and spare | 1.0 | estimate |
| **Free after the first restore** | **about 37** | |

| Growth per trading day | GB/day |
|---|---|
| Bronze written by the collector | about 0.8 |
| Public database, when a refresh adds the day | about 0.5 |
| Dump copied for a refresh (delete after it) | 0.55 for 8 sessions, about 0.07 per session |

**Restore rule: free space ≥ the data plus 2× that again** (indexes, WAL, sorting), counted
on the dump's uncompressed data. `restore_public.sh` checks it and stops early. For 8
sessions it needs **7.6 GB**, about 0.95 GB per session. During a refresh the old database
stays until the new one is verified, so both are on disk at once.

With no bronze cleanup and every new day locked and added to the public database:

| Trading days from now | Free before refresh (GB) | Restore needs (GB) |
|---|---|---|
| 0 (8 sessions) | 37 | 8 |
| 5 | 31 | 13 |
| 10 | 24 | 17 |
| 15 | 18 | 22: **does not fit** |

Start the bronze retention of step 13 before day 10, or publish a window
(`dump_public.sh --sessions N`).

```bash
df -h /                                   # free space
sudo du -sh /home/ubuntu/Undercurrent/bronze /var/lib/docker 2>/dev/null
```

### RAM (1.9 GB, about 1,900 MB usable, plus 2,048 MB swap)

| Process | Limit (MB) | Expected (MB) | Basis | OOM score adjust |
|---|---|---|---|---|
| NEO collector | 1,024, no swap | 300 | **not measured on EC2**; measure in step 2 | **-900** (chosen last) |
| OS, sshd, chrony, journald | none | 200 | estimate | system default |
| Docker engine and containerd | none | 150 | estimate | Docker default (negative) |
| cloudflared | 150 | 50 | estimate | 200 |
| Postgres container | 512 (+ 1,024 swap) | 340 | measured under the smoke load | 300 |
| API | 700 | 400–420 peak, 70–90 idle | measured under the smoke load | 500 (killed first) |
| **Sum** | about 2,700 at the limits | **about 1,460** | | |

At every limit at once the sum is about 800 MB over physical memory. Swap (2 GB) covers
that for the other processes (the collector is never swapped), and the OOM order is API,
then Postgres, then cloudflared, with the collector far behind them. The collector's limit
is a bound against a leak, not memory set aside for it; see step 2 for what happens at it. The API restarts without database
crash recovery, so it goes first. If the collector measures well above 300 MB, stop and
redo this table before continuing.

Postgres settings (`infra/ec2/docker-compose.public.yml`): `shared_buffers` 96 MB,
`work_mem` 4 MB, `maintenance_work_mem` 64 MB, no parallel workers, `max_connections` 20
(API pool 8; read-only role at most 16; 3 reserved for the superuser). The container's
cgroup peak reaches 512 MB because it includes reclaimable file cache.

## 2. Reboot and check the collector

```bash
systemctl is-enabled undercurrent-collector   # must print: enabled
sudo reboot                                   # a reboot keeps the Elastic IP
# reconnect, then:
systemctl status undercurrent-collector --no-pager
journalctl -u undercurrent-collector -b --no-pager | tail -50
chronyc tracking | grep -E 'Leap status|System time'
cd /home/ubuntu/Undercurrent && uv run python -m undercurrent.collector.health_cli
free -h
ps -o rss=,cmd= -p "$(systemctl show -p MainPID --value undercurrent-collector)"  # KB
```

Expected: the unit is active, the clock is synchronised, and the health snapshot is fresh.
Outside a session `msg_per_min` can be 0. Check the collector's memory again during
continuous trading and write it into the RAM table.

Protect the collector. Copy `infra/ec2/undercurrent-collector.service.d-priority.conf`:

```bash
sudo install -D -m 644 undercurrent-collector.service.d-priority.conf \
  /etc/systemd/system/undercurrent-collector.service.d/10-priority.conf
sudo systemctl daemon-reload
sudo systemctl restart undercurrent-collector     # outside trading hours only
cat /proc/$(systemctl show -p MainPID --value undercurrent-collector)/oom_score_adj   # -900
systemctl show -p MemoryMax -p MemorySwapMax -p Restart -p RestartUSec \
  undercurrent-collector     # 1073741824, 0, always, 5s
chmod 600 /home/ubuntu/Undercurrent/.env
chmod 750 /home/ubuntu
```

What the settings do, and why:

| Setting | Why |
|---|---|
| `OOMScoreAdjust=-900` | When the instance runs out of memory, the API (500), Postgres (300) and cloudflared (200) are killed long before the collector. Not -1000: that would also stop the kernel from killing it at its own cap. |
| `MemoryMax=1G` | A leak in the collector cannot take the whole instance from the API, the database and `sshd`. About 3× the expected 300 MB. |
| `MemorySwapMax=0` | The collector is never swapped. At 1 GB it is killed at once, instead of slowing down or stalling in swap while still "active". Needs cgroup v2 (`stat -fc %T /sys/fs/cgroup` prints `cgroup2fs`). |
| `Restart=always` | It comes back after any exit, an OOM kill included (`systemctl stop` excepted). The base unit already says so; the drop-in keeps it true whatever unit is installed. |
| `RestartSec=5` | 5 s between attempts: a few seconds of data are lost, a start that fails at once cannot spin, and it stays under systemd's default start limit (5 in 10 s), so it keeps retrying. |

Checked on 2026-11-30 with a temporary unit on a developer machine (not EC2), same settings
with the cap scaled to 100 MB: the process ran at score -900, was OOM-killed at the cap
(`Failed with result 'oom-kill'`) and was started again.

A restart hides a leak: it shows only as lost seconds. Check the count, especially after a
trading day:

```bash
systemctl show -p NRestarts -p MemoryCurrent undercurrent-collector
journalctl -u undercurrent-collector --since today --no-pager | grep -i 'oom'
```

## 3. Swap (2 GB, persistent)

Skip this if `swapon --show` already lists a 2 GB swapfile.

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

## 4. Elastic IP and security group

### Before any stop/start

The NEO whitelist holds the Elastic IP. A stop/start keeps it **only while it is
associated**. Before every stop, and again after the start:

- [ ] EC2 console → **Elastic IPs**: the address shows this instance under "Associated
      instance ID". An address that only appears on the instance page as "Public IPv4"
      without an entry here is temporary and **will change**: do not stop.
- [ ] Do not disassociate or release it.
- [ ] After the start, the same list shows the same association, and the collector connects.

Compare in the console; do not paste the address into notes or files.

### Inbound rules

| Port | Source | Why |
|---|---|---|
| 22/tcp | **owner IP/32 only** | SSH |

- [ ] **No other inbound rule**: no 80, no 443, no 8000, no 5432, nothing from
      `0.0.0.0/0` or `::/0`, in any security group attached to the instance. The tunnel
      connects outbound, so it needs none.
- [ ] Outbound stays allowed (cloudflared uses 443 and 7844).
- [ ] UFW agrees: `sudo ufw status verbose` shows only SSH from the owner IP. Remove any
      older 80/443 rule. Docker bypasses UFW for published ports, so the database's
      `127.0.0.1` binding is what keeps it private: check it in step 5.

## 5. Database on EC2

### Install and start (outside trading hours)

Install Docker Engine and the compose plugin from Docker's apt repository
(<https://docs.docker.com/engine/install/ubuntu/>). Run the disk check of step 1, then copy
from your machine. These are the only files the database needs:

```bash
rsync -a docker-compose.yml infra/ec2/docker-compose.public.yml ubuntu@<host>:uc-db/
rsync -aR ./infra/db ./docs/locks/hashes_lock.json ubuntu@<host>:uc-db/   # the lock: step 11
```

`<host>` is your SSH alias for the instance. On the instance:

```bash
cd ~/uc-db
(umask 077; echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" > db.env)
sudo docker compose -p undercurrent -f docker-compose.yml -f docker-compose.public.yml \
  --env-file db.env up -d db
sudo docker compose -p undercurrent ps                 # healthy
sudo docker port undercurrent-db-1                     # 5432/tcp -> 127.0.0.1:5432 only
sudo ss -ltn | grep ':5432'                            # 127.0.0.1 only
sudo docker inspect -f '{{.HostConfig.Memory}} {{.HostConfig.OomScoreAdj}}' undercurrent-db-1
#   536870912 300
```

Always pass both `-f` files and `--env-file db.env`, and start only `db`. Never copy the
repository's `.env` here. The data is in the Docker volume `undercurrent_undercurrent_pg`
on the root disk. **Never run `down -v`**: it deletes that volume.

Save the password in your password manager. Postgres reads it only when the volume is first
created.

If your user is not in the `docker` group, run the scripts below with `sudo -E`.

## 6. Dump, copy, restore

### Dump (on the machine that holds the full database)

With no ingest or cycle running, the database at the current migration
(`uv run alembic upgrade head`) and `uv run python scripts/verify_locks.py` passing:

```bash
infra/db/dump_public.sh                    # all locked days; --sessions N: the newest N of them
rsync -a --info=progress2 var/public_dump/<stamp> ubuntu@<host>:uc-db/dumps/
```

pg_dump never reads `ops.*`; the ops rows come only from `ops_export.py`, and the output
lists each ops table with its row count.

### Restore (on the instance, outside trading hours)

Each restore goes into a **new** database. The script refuses a non-empty target and never
drops anything.

```bash
cd ~/uc-db
DB=uc_public_$(date +%Y%m%d)
df -h /
sudo docker exec undercurrent-db-1 createdb -U undercurrent $DB
export TARGET_DATABASE_URL="postgresql://undercurrent:$(sed -n 's/^POSTGRES_PASSWORD=//p' db.env)@127.0.0.1:5432/$DB"
sudo -E nice -n 10 infra/db/restore_public.sh dumps/<stamp>
unset TARGET_DATABASE_URL
```

The address in the URL is as seen from inside the container. The run must show the disk
check, `ops rows outside the allowlist: 0` and `restore verified`. The rehearsal took
3 minutes on a developer machine; expect longer on a t3.small, and watch CPU credits.

### Read-only API role

Generate a password into your password manager (`openssl rand -hex 24`, so it needs no URL
encoding). For each new database:

```bash
read -rs RO_PASSWORD                 # paste it; nothing is echoed or saved in history
{ printf "\\\\set role_password '%s'\n" "$RO_PASSWORD"; cat infra/db/readonly_role.sql; } |
  sudo docker exec -i undercurrent-db-1 psql -X -q -U undercurrent -d $DB
unset RO_PASSWORD
```

The final query must return no rows. The role has SELECT only, read-only transactions by
default and a 15 s statement timeout.

## 7. API unit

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
  ./src ./configs ./docs/locks ./pyproject.toml ./uv.lock ./README.md ./alembic.ini \
  ./reports/dq ./reports/tca ./infra/ec2 \
  ubuntu@<host>:/tmp/uc-api/
# on the instance:
sudo rsync -a /tmp/uc-api/ /home/ucapi/Undercurrent-api/
sudo chown -R ucapi:ucapi /home/ucapi/Undercurrent-api && rm -rf /tmp/uc-api
```

- `reports/dq` and `reports/tca` are git-ignored, but the API reads them.
- `README.md` is needed because `pyproject.toml` names it as the package readme.

Install, outside trading hours (it uses CPU, disk and memory):

```bash
sudo -u ucapi sh -c 'cd ~/Undercurrent-api && nice -n 10 ~/.local/bin/uv sync --frozen --no-dev'
```

### Environment and service

```bash
cd /home/ucapi/Undercurrent-api
sudo install -o ucapi -g ucapi -m 600 infra/ec2/api.env.example .env
sudo -u ucapi nano .env        # DATABASE_URL (read-only role, $DB), UC_CORS_ORIGIN
sudo install -m 644 infra/ec2/undercurrent-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now undercurrent-api
systemctl status undercurrent-api --no-pager
curl -s http://127.0.0.1:8000/v1/mode        # "public_readonly": true
sudo ss -ltn | grep -E ':8000'               # 127.0.0.1 only
```

Never add `NEO_*` or `SSI_*` to this `.env`; the public API refuses to start with them.

The unit runs one uvicorn worker, caps memory at 700 MB, restarts on failure, hides
`/home/ubuntu` from the process, and ranks below the collector for CPU and OOM. Inside the
API, one compute request runs at a time (four more may wait up to 15 s, then 503), reads are
limited to 600/min and computes to 30/min per IP, and the database pool has 8 connections.

## 8. Domain: Namecheap → Cloudflare

Do this in order. The tunnel step needs an **Active** zone.

1. In Cloudflare, **Add a site** with your domain (the free plan is enough).
2. Cloudflare imports the records it finds. **Review every one before continuing.** Delete
   any `A` or `AAAA` record that points to the instance, and any record you do not
   recognise (registrar parking records). If this instance's address was ever published
   under another name, including a dynamic-DNS name, delete that record there too.
3. Copy the two Cloudflare nameservers it shows.
4. Namecheap → Domain List → Manage → **Nameservers** → **Custom DNS** → enter both →
   save. If DNSSEC is enabled at Namecheap, disable it first.
5. Wait until Cloudflare shows the zone as **Active** (minutes, sometimes up to 48 hours).
   From any machine, `dig +short NS <domain>` must list the Cloudflare nameservers.

Do not create the API hostname by hand: step 9 creates it.

## 9. Cloudflare Tunnel

Install `cloudflared` from Cloudflare's apt repository
(<https://pkg.cloudflare.com/index.html>). Choose a hostname on your domain for the API,
for example a subdomain `api.<domain>`.

```bash
cloudflared tunnel login                       # open the printed URL, pick the domain
cloudflared tunnel create undercurrent         # prints the tunnel ID
cloudflared tunnel route dns undercurrent <api hostname>   # CNAME to the tunnel, no IP
```

Install the unit and its files:

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin cloudflared
sudo install -d -m 755 /etc/cloudflared
cd /home/ucapi/Undercurrent-api/infra/ec2/cloudflared
sudo install -m 644 config.yml.template render_config.sh /etc/cloudflared/
sudo install -m 644 cloudflared.service /etc/systemd/system/
sudo install -o root -g cloudflared -m 640 ~/.cloudflared/<tunnel id>.json /etc/cloudflared/
sudo install -o root -g root -m 600 /dev/null /etc/cloudflared/tunnel.env
sudo nano /etc/cloudflared/tunnel.env
#   UC_PUBLIC_HOST=<api hostname>
#   UC_TUNNEL_ID=<tunnel id>
sudo systemctl daemon-reload
sudo systemctl enable --now cloudflared
systemctl status cloudflared --no-pager
journalctl -u cloudflared --no-pager | grep -i 'registered tunnel connection' | tail -4
```

Check `command -v envsubst` first (package `gettext-base`) and that `command -v cloudflared`
prints `/usr/bin/cloudflared`, the path in the unit. The unit renders the config from
`tunnel.env` at each start and refuses a missing or malformed value. Only `/v1/…` is
forwarded; every other path is 404 at the tunnel.

After `route dns` succeeds, remove the account certificate, which can manage tunnels for the
whole zone: `rm ~/.cloudflared/cert.pem`. The credentials `.json` stays; it is a secret.

Do not run `cloudflared service install`: it would add a second, differently configured unit.

### Check that the address is not exposed (on the instance)

```bash
H=<api hostname>
TOKEN=$(curl -s -X PUT http://169.254.169.254/latest/api/token \
  -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
MINE=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
  http://169.254.169.254/latest/meta-data/public-ipv4)
{ dig +short A $H; dig +short A <domain>; dig +short A www.<domain>; } |
  grep -qxF "$MINE" && echo "EXPOSED: fix DNS" || echo "not in DNS"
unset MINE TOKEN                 # nothing above prints the address
```

Also check the whole record list in the Cloudflare dashboard (mail records included).

## 10. Vercel

1. Import the repository. Set **Root Directory** to `web` and keep **"Include files outside
   of the Root Directory"** enabled: the build imports `content/` inside `web/` and
   `configs/analytics.yaml` above it. `web/vercel.json` sets the build and the `/app/*`
   rewrites.
2. Environment variables:

   | Name | Value |
   |---|---|
   | `VITE_API_BASE` | `https://<api hostname>/v1` |
   | `VITE_SENTRY_DSN_WEB` | the web project DSN, or leave unset to disable |
   | `VITE_SENTRY_ENVIRONMENT` | for example `public` |

   **Do not set `VITE_UC_API_KEY`.** Every `VITE_*` value is published in the bundle. The
   build fails on Vercel if the key is set or if `VITE_API_BASE` is not `https://`. Never
   use an IP address in any of these.
3. Deploy. Put the production origin (`https://<project>.vercel.app`, no path) into
   `UC_CORS_ORIGIN` on the instance and run `sudo systemctl restart undercurrent-api`.
   Preview deployments have other origins and are refused unless you list them.
4. A custom web domain is optional. If you add one, point it at Vercel and add its origin
   to `UC_CORS_ORIGIN`.

## 11. Smoke tests

### Caching in public mode

| Response | `Cache-Control` |
|---|---|
| Successful GET with data (`quality` OK or DEGRADED), URL naming a locked day before today | `public, max-age=0, must-revalidate, s-maxage=2592000` plus `ETag` (a matching `If-None-Match` gets 304) |
| Everything else: unlocked days, today, `NO_DATA`, non-day endpoints, POST, errors the API answers | `no-store` |

So a browser keeps a day but asks again every time, and Cloudflare answers from its copy
for up to 30 days. The `ETag` is the day's lock `run_id` plus a hash of the response. The
`run_id` is made of the mode, day, git commit and config hash, so a re-lock made on the
same commit and config keeps it; the tag then changes exactly when the response does. A
lock entry without a `run_id` is not cached.

Day URLs are bars, book (day, timeline, terrain), foreign, market, data quality, risk
overview and the three pre-trade GETs. `/v1/context` and `/v1/portfolio/...` take a date
but stay `no-store`: their bodies carry the current time. The API reads the lock file once,
at startup.

A bad query, path or body value is a 422 naming the parameter, in Vietnamese and English
(`error: BAD_PARAM`). A 500 from any other unhandled error carries no `Cache-Control`, so
the cache rule below must bypass responses without it.

### Cloudflare cache rule (once)

Do not rely on Cloudflare caching API JSON by default. In the zone: **Caching → Cache
Rules → Create rule**:

| Field | Value |
|---|---|
| When | Hostname equals `<api hostname>` **and** URI Path starts with `/v1/` |
| Cache eligibility | Eligible for cache |
| Edge TTL | **Use cache-control header if present, bypass cache if not** |
| Browser TTL | **Respect origin TTL** (required: see below) |
| Cache key | leave the default: the query string and the `Origin` header must stay in it |

Cloudflare's Browser Cache TTL takes whichever is **higher**, its own value or `max-age`
([Origin Cache Control](https://developers.cloudflare.com/cache/concepts/cache-control/)),
so any fixed value would replace `max-age=0` and browsers would stop revalidating. Keep
Origin Cache Control on (the default on the Free plan). Never choose an Edge TTL that
ignores the origin header: it would cache today's data and errors. Cloudflare does not use `Vary: Origin` by default; CORS stays correct because
`Origin` is part of the default cache key
([cache keys](https://developers.cloudflare.com/cache/how-to/cache-keys/)).

A cached answer never reaches the API, so it does not count against the per-IP limits.

### Prewarm (after each restore, once the API serves that database)

Run it on the instance, after the API has restarted on the new database and, on a refresh,
**after the purge below**. `UC_WEB_ORIGIN` is the Vercel origin: without it the entries are
not the ones browsers read.

```bash
cd ~/uc-db
UC_PUBLIC_HOST=<api hostname> UC_WEB_ORIGIN=https://<project>.vercel.app \
  nice -n 10 infra/db/prewarm.sh
```

It reads the locked days from `~/uc-db/docs/locks/hashes_lock.json` (`UC_LOCK_FILE`
overrides it; copy the file again after every re-lock) and requests every public GET
endpoint, the day ones for each locked day, one request at a time, for VIC and SSI at
10:30 (`--symbols`, `--slots`). Endpoints addressed by an order, batch run or book event
get one id each. Other symbols and slots are cached when someone first opens them. It
prints the request count, p50/p95/max time, the slowest path and every non-200, waits out
429s, and exits non-zero on any non-200. The report does not contain the hostname.

It sends two sets, each URL once: samples that cover every endpoint (above), and each
screen's default view for each locked day (the URLs the web app requests when a screen is
first opened at slot 10:30, including the data-dependent ones: the selected symbol, book
event and order). A browser test (`test_prewarm_covers_what_each_screen_requests_on_first_load`)
fails if a screen starts requesting a URL that prewarm does not.

For the 8 locked days a local run against the full database (not EC2, no tunnel) sent 269
requests, 215 answers cacheable and 54 `no-store`, with p50 64 ms, p95 273 ms, max 2,542 ms
and no non-200. In a browser, all 168 URLs of the screens' first loads on those days were
among them.

It warms the database's memory and only the Cloudflare location that serves the instance.
A visitor served by another location fills that cache on first use.

| Date | Requests | p50 / p95 / max (ms) | Cacheable / no-store | Non-200 |
|---|---|---|---|---|
| | | | | |

### Cloudflare cache check

From a network other than the instance's:

```bash
H=https://<api hostname>; O=https://<project>.vercel.app
look() { curl -s -D - -o /dev/null -H "Origin: $O" "$H$1" |
  grep -iE '^(HTTP|cf-cache-status|cache-control|etag|age|access-control-allow-origin)'; }
D='/v1/market/<locked day>?at=10%3A30'
look "$D"; look "$D"                     # second time: cf-cache-status HIT
look /v1/sessions; look /v1/sessions     # no-store, never HIT
look '/v1/market/<today>?at=10%3A30'     # no-store, never HIT
ETAG=$(curl -s -D - -o /dev/null -H "Origin: $O" "$H$D" | awk 'tolower($1)=="etag:" {print $2}' | tr -d '\r')
curl -s -o /dev/null -w '%{http_code}\n' -H "Origin: $O" -H "If-None-Match: $ETAG" "$H$D"   # 304
curl -s -D - -o /dev/null -H 'Origin: https://evil.example' "$H$D" | grep -ci access-control   # 0
```

- [ ] Locked day: `HIT` on the second call, with the `Cache-Control` of the table above
      unchanged (any other `max-age` than 0 means Browser TTL is not "respect origin")
      and `access-control-allow-origin` equal to the web origin.
- [ ] The conditional request gets 304.
- [ ] The other two: `cf-cache-status` is `BYPASS` or `DYNAMIC`.
- [ ] The foreign origin gets no CORS header, also after the entry is cached.

### Purge

Cloudflare serves its copy of a day for up to 30 days without asking the API. **Purge
everything** (Caching → Configuration) after any of: a database switch or switch back, a
deployment that changes API responses (code or `configs`), a new `docs/locks`, or a
changed `UC_CORS_ORIGIN`. Purge **after** the API has restarted, then prewarm. Browsers
need no purge: they revalidate on every request, so after the purge they get the new
answer.

The load test below goes through Cloudflare, where cached reads never reach the API. To
load the API itself, purge first, or run it with `--base-url http://127.0.0.1:8000`.

### From a network other than the instance's

```bash
H=https://<api hostname>
curl -s $H/v1/mode                                                          # public_readonly true
curl -s -o /dev/null -w '%{http_code}\n' -X POST $H/v1/sim/orders           # 403
curl -s -o /dev/null -w '%{http_code}\n' $H/v1/pipeline                     # 404
curl -s -o /dev/null -w '%{http_code}\n' $H/                                # 404
head -c 20000 /dev/zero | curl -s -o /dev/null -w '%{http_code}\n' -X POST \
  -H 'Content-Type: application/json' --data-binary @- $H/v1/pretrade        # 413
curl -s -D - -o /dev/null -H 'Origin: https://evil.example' $H/v1/mode | grep -ci access-control  # 0
curl -s -D - -o /dev/null -H 'Origin: https://<project>.vercel.app' $H/v1/mode | grep -i access-control
```

- [ ] With the instance address typed by hand (do not save the command), ports 80, 443,
      8000 and 5432 all fail: `nc -vz -w 5 <address> 443`.
- [ ] Rate limits are per client: after more than 18 quick pre-trade calls from one network
      return 429, a second network (for example a phone) still gets 200.
- [ ] In a browser, in Vietnamese and in English: the landing page shows as many sessions as
      there are locked days (8 now) and no lock mismatch; a deep link `/app/front/pretrade` survives a reload; there is no Vận
      hành workspace and no simulated-order button; `/app/ops/pipeline` shows "page not
      found"; the console shows no CORS error.

### Collector message rate and memory (during trading hours, on the instance)

The collector's message rate follows the market, so run this in continuous trading (for
example 09:30–11:00 on a trading day) and compare with the baseline taken just before the
load.

```bash
sudo python3 /home/ucapi/Undercurrent-api/infra/ec2/smoke_public.py \
  --base-url https://<api hostname> --date <session in the public database> \
  --unit undercurrent-api \
  --collector-health /home/ubuntu/Undercurrent/var/collector_health.json
free -h; swapon --show
sudo docker stats --no-stream undercurrent-db-1
sudo docker inspect -f 'oom={{.State.OOMKilled}} restarts={{.RestartCount}}' undercurrent-db-1
journalctl -u undercurrent-collector --since '-10 min' --no-pager | grep -ciE 'disconnect|error'
journalctl -k --since '-1 hour' --no-pager | grep -ci 'out of memory'
```

It records a 90-second baseline of `msg_per_min`, runs three rounds of 20 parallel reads
and 5 pre-trade calls, then watches 90 seconds more. It fails if any request fails, if API
resident memory reaches 700 MB, or if the median `msg_per_min` during or after the load is
below 80 % of the baseline. A zero baseline also fails: the check means nothing outside a
session. If the collector rate drops, stop the public side
(`sudo systemctl stop undercurrent-api`, then
`sudo docker stop undercurrent-db-1` if it does not recover) and investigate: the collector
comes first. Run it at most once per few minutes, or the per-IP compute limit answers 429.

**Record the numbers:**

| Date, time | Session phase | API RSS idle / peak (MB) | Postgres (MB) | Reads median / max (ms) | Pre-trade median / max (ms) | msg/min baseline / during / after | Swap used | Result |
|---|---|---|---|---|---|---|---|---|
| 2026-11-30, local rehearsal (not EC2): 8 locked days, capped database | no collector | 73 / 401 | 341 max | 525 / 11697 | 892 / 1209 | not measured | container peak 53 MB | pass, no OOM kill |
| | | | | | | | | |

The rehearsal ran on a developer machine with a faster CPU and disk. The slowest read there
took 11.7 s (13.7 s with 9 days), close to the role's 15 s statement timeout (which applies to each statement,
not the whole request). Expect slower times on 2 vCPU, and check the data-quality and book
pages of the oldest session by hand.

## 12. Refresh the public database after each re-lock

A re-lock changes `docs/locks/hashes_lock.json` and the hashes in `ops.stage_run`. The
landing page compares the two, so **the database and the lock file must be updated
together**. Do this outside trading hours, after the re-lock is approved and committed.

1. **Source machine:** `uv run python scripts/verify_locks.py` passes against the full
   database. The new lock file decides which days the dump publishes. Dump and copy as in step 6.
2. **Instance, disk:** `df -h /`. The old database stays during the restore. Delete old
   dump directories and any database older than the one now serving.
3. **Restore** into a new database and create the role grants (step 6, with a new `DB`
   name; reuse the role password). The API keeps serving the old database meanwhile.
4. **Files:** copy the new lock file for the prewarm
   (`rsync -aR ./docs/locks/hashes_lock.json ubuntu@<host>:uc-db/`). If code, `configs`,
   `docs/locks` or `reports` changed, copy them as in
   step 7 (run `uv sync` only if `uv.lock` changed). Re-check `infra/ec2` and `infra/db`
   for unit or script changes.
5. **Switch:** change the database name in `DATABASE_URL` in the API's `.env`, then
   `sudo systemctl restart undercurrent-api`. Steps 4 and 5 belong together: do not stop
   between them.
6. **Purge, prewarm, verify:** purge the Cloudflare cache, run the prewarm, then step 11
   including the cache check. On the landing page the lock counts must show **0 mismatches**, and
   the session count and last session must match the source.
7. **Web:** redeploy on Vercel if `web/` or `configs/analytics.yaml` changed.
8. **Clean up** after the new database has served correctly:
   `sudo docker exec undercurrent-db-1 dropdb -U undercurrent <old database>` (check the
   name against `.env` first), and `rm -r ~/uc-db/dumps/<stamp>`.

**Switching back:** until step 8, restore the previous database name in `.env` (and the
previous files, if step 4 copied any), restart the API and purge the Cloudflare cache.

## 13. Bronze retention on EC2 (v1)

Not part of v0, and there is no script yet. Bronze grows about 0.8 GB per trading day and is
the **only raw record**: a deleted file cannot be collected again.

Rule for v1: keep the newest **N days** on EC2. Delete an older day only after it was
copied to the WSL machine and **the byte sums match**: the same file list, and the same size
per file and in total, for that day on both sides. Never delete today's directory. Run on
both sides and compare the output (it must be identical and not empty):

```bash
cd <bronze root> && find 2026-11-16 -type f -printf '%P %s\n' | sort
find 2026-11-16 -type f -printf '%s\n' | awk '{s+=$1} END {print NR" files, "s" bytes"}'
```

Equal sizes do not prove equal content. If a deletion script is written, comparing
checksums (`rsync --checksum --dry-run`) is the stronger test.

## Rollback

`sudo systemctl disable --now cloudflared undercurrent-api`, then
`sudo docker stop undercurrent-db-1`. The collector is not affected. To remove the public
name, delete the tunnel's DNS record and the tunnel in Cloudflare. To remove the web app,
delete the Vercel deployment.

## Later

**v1, the daily cycle on EC2.** It does not fit next to the collector, the API and the
database on this instance: the project's per-process budget for the cycle is 1.5 GB. It
needs a larger instance, or scheduling outside trading hours with the public side stopped,
measured first. A larger instance means a stop/start: do the Elastic IP check in step 4.
