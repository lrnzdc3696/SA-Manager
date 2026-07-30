# SA Systems — Production Deployment

Two tracks below: **Windows** (a spare PC as the server) and **Linux /
Raspberry Pi** (if you're running the server on a Pi instead). Both reach the
same end state: the app running as a service, auto-starting on boot,
reachable from every workstation on the clinic's LAN.

Database defaults to **SQLite** on both tracks — that's fine for a single
clinic. PostgreSQL (Step 1 below) is optional; skip it unless you've
actually hit SQLite's limits (see `docs/SETUP.md`, "Database: SQLite vs
PostgreSQL").

---

## 1. (Optional) Install PostgreSQL

Skip this entire section if you're staying on SQLite — the default.

**Windows**: download from https://www.postgresql.org/download/windows/,
run the installer (note the `postgres` superuser password it asks you to set).

**Linux/Raspberry Pi**: `sudo apt install postgresql postgresql-contrib`

Either way, create a database and a dedicated app user (don't reuse the
`postgres` superuser for the app itself):
```sql
CREATE DATABASE sa_systems;
CREATE USER sa_systems_user WITH PASSWORD 'choose-a-strong-password';
GRANT ALL PRIVILEGES ON DATABASE sa_systems TO sa_systems_user;
```
(Windows: via `psql` — Start Menu → PostgreSQL → SQL Shell. Linux: `sudo -u postgres psql`.)

Then in `.env` (Step 3): set `DB_ENGINE=postgres` and fill in the `POSTGRES_*` values.

---

# Track A: Windows

Assumes a spare Windows PC stays on and connected to the LAN during business hours.

## A2. Get the app onto the server PC

1. Install Python 3.11+ (https://python.org — check "Add Python to PATH").
2. Copy the `sa_systems` project folder onto the PC (e.g. `C:\SA-System\sa_systems`).
3. Open a command prompt in that folder:
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

## A3. Configure `.env`

Copy `.env.example` to `.env` and edit it:
```
DJANGO_ENV=prod
DJANGO_SECRET_KEY=<generate a real one — see below>
DJANGO_ALLOWED_HOSTS=SA-system.local,localhost,127.0.0.1
DB_ENGINE=sqlite
```
(Add the `POSTGRES_*` values here too, instead, if you did Step 1.)

**Generate a real `DJANGO_SECRET_KEY`** (never use the placeholder — it also
encrypts your Groq API key, so treat it like a password):
```
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

## A4. Set up the database and admin account

```
python manage.py migrate
python manage.py createsuperuser
python manage.py collectstatic --noinput
```

Sanity-check it once manually:
```
waitress-serve --host=0.0.0.0 --port=8000 config.wsgi:application
```
Visit `http://127.0.0.1:8000/` on the server PC. Confirm login, dashboard,
and creating a test patient work. `Ctrl+C` to stop — the rest of this guide
sets it up to run properly.

## A5. Give the server PC a fixed IP

Static IP (Settings → Network → adapter → IPv4 → set manually), or a DHCP
reservation in your router. Note the IP (e.g. `192.168.1.50`).

## A6. Make `http://SA-system.local` resolve

On **every workstation** that needs access:
1. Notepad **as Administrator** → open `C:\Windows\System32\drivers\etc\hosts`
2. Add a line: `192.168.1.50    SA-system.local` (your server's actual IP)
3. Save.

## A7. Open the firewall

PowerShell **as Administrator** on the server PC:
```powershell
New-NetFirewallRule -DisplayName "SA Systems" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
```
(`-LocalPort 8000` instead if using port 8000 — see next step.)

## A8. Start the app

Use `start_production.bat` (project root) — migrates, collects static
files, starts via Waitress (production WSGI server, pure Python, no
nginx/IIS needed).

Port 80 (clean `http://SA-system.local`, no port number) needs the console
"Run as Administrator" — Windows reserves ports below 1024. Right-click →
"Run as administrator". Or edit the .bat to use `--port=8000` and skip that,
at the cost of typing `:8000` in the URL.

## A9. Auto-start on boot

**Task Scheduler**:
1. Create Task → General: "SA Systems Server", "Run whether user is logged
   on or not", check "Run with highest privileges".
2. Triggers: New → "At startup".
3. Actions: New → "Start a program" → `start_production.bat`, Start in: the project folder.
4. Save (enter the Windows account password).

Test: reboot, confirm the app comes back up from another PC.

## A10. Automatic nightly backups

Task Scheduler → Create Task → "SA Systems Nightly Backup":
- Trigger: Daily, low-traffic time (e.g. 11 PM)
- Action: Program `C:\SA-System\sa_systems\venv\Scripts\python.exe`,
  Arguments `manage.py create_backup`, Start in the project folder.

---

# Track B: Linux / Raspberry Pi

Assumes Raspberry Pi OS (or any Debian-based Linux) staying on and connected
to the LAN. Client workstations are still assumed to be Windows — the hosts
file step (B6) is written for that; adjust if your clients are also Linux/Mac.

## B2. Get the app onto the Pi

```bash
sudo apt update && sudo apt install python3-venv python3-pip
cd /opt   # or wherever you want it to live
sudo git clone <your repo>  sa_systems   # or copy the folder over via scp/USB
cd sa_systems
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## B3. Configure `.env`

Same as Windows (Step A3) — copy `.env.example` to `.env`, set
`DJANGO_SECRET_KEY` (same command works: `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`),
`DJANGO_ALLOWED_HOSTS`, and `DB_ENGINE=sqlite` (or Postgres values).

## B4. Set up the database and admin account

Same as Windows:
```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py collectstatic --noinput
```
Sanity-check: `waitress-serve --host=0.0.0.0 --port=8000 config.wsgi:application`,
visit `http://<pi-ip>:8000/` from another machine.

## B5. Give the Pi a fixed IP

Easiest: a DHCP reservation in your router, tied to the Pi's MAC address.
Alternatively edit `/etc/dhcpcd.conf` on the Pi to set a static IP directly.

## B6. Make `http://SA-system.local` resolve (on Windows clients)

Same as Step A6 — edit `C:\Windows\System32\drivers\etc\hosts` on each
workstation, pointing `SA-system.local` at the Pi's IP.

## B7. Open the firewall

If `ufw` is active:
```bash
sudo ufw allow 80/tcp
```
(Port 8000 instead if you're using that.)

## B8. Run it as a systemd service (auto-starts on boot, restarts if it crashes)

Create `/etc/systemd/system/sa-systems.service`:
```ini
[Unit]
Description=SA Systems
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/opt/sa_systems
Environment="DJANGO_ENV=prod"
ExecStart=/opt/sa_systems/venv/bin/waitress-serve --host=0.0.0.0 --port=80 config.wsgi:application
Restart=on-failure

[Install]
WantedBy=multi-user.target
```
Port 80 on Linux also needs elevated privileges — running the service as
`root` (change `User=pi` to `User=root`) is the simplest fix, or use
`setcap` to grant the venv's Python binary permission to bind low ports
without running as root, if you'd rather not do that.

Then:
```bash
sudo systemctl daemon-reload
sudo systemctl enable sa-systems
sudo systemctl start sa-systems
sudo systemctl status sa-systems   # confirm it's running
```

## B9. Automatic nightly backups

Add a cron job:
```bash
crontab -e
```
Add a line (runs at 11 PM daily):
```
0 23 * * * /opt/sa_systems/venv/bin/python /opt/sa_systems/manage.py create_backup
```

---

## Final check (both tracks)

From a **different** machine on the network:
1. Browse to `http://SA-system.local` (or `:8000`, if you used that port).
2. Confirm the dashboard loads, you can create a patient, and PDF generation works.
3. Log in as Admin → Settings → set the Groq API key and clinic letterhead
   details if you haven't already.

## Backing up off-machine

Whichever track you used, periodically copy the contents of `media/backups/`
somewhere else — a USB drive, another PC, cloud storage. A backup that only
lives on the same disk as the live database doesn't protect against that
disk failing.

## Upgrading later

1. Stop the service (close the console window on Windows /
   `sudo systemctl stop sa-systems` on Linux).
2. Replace the project files (keep `.env` and `db.sqlite3` — don't overwrite those).
3. Activate the venv, `pip install -r requirements.txt`, `python manage.py migrate`,
   `python manage.py collectstatic --noinput`.
4. Start it again (or reboot / `sudo systemctl start sa-systems`).

## Security notes
- `DJANGO_SECRET_KEY` also encrypts the Groq API key at rest — losing/changing
  it means re-entering the Groq key in Settings afterward.
- Keep `.env` out of version control and off any shared drive.
- This is built for LAN-only access — no HTTPS/TLS setup here. Don't
  port-forward it to the public internet without a lot more hardening than
  this guide covers.
