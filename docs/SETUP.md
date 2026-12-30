# SA Systems — Setup

> **Deploying to the clinic's actual server PC?** See
> [`PRODUCTION_DEPLOYMENT.md`](PRODUCTION_DEPLOYMENT.md) instead — this file
> covers local development only.

## What's implemented so far
- Django project skeleton (`config/`) with dev/prod settings split — both default to SQLite; Postgres is opt-in via `DB_ENGINE=postgres` if you outgrow SQLite (see "Database: SQLite vs PostgreSQL" below)
- Core app: soft-delete + timestamp mixins shared by every record model
- Accounts app: Staff Mode (default, no login) / Admin Mode (login) via `ModeMiddleware`, plus the admin-manageable `Doctor` model
- Models: `Patient`, `UAResult`, `XRayResult`, `XRayShortcut`, `Abbreviation`, `SystemSettings`, `BackupRecord`
- Dashboard with live, clickable counts (patient records, latest code, today's registrations)
- Base template + login page using the SA Systems color palette
- **Phase 3 — Patient management:**
  - Patient CRUD (create/view/edit/soft-delete), only Name + Code required
  - Unified search box: partial name/code match, or type a code range like `2600-2700` directly
  - Sorting: code asc/desc, name, date registered — with pagination
  - Icon-based row actions: View / Edit / Print / Copy / Delete (UA and X-ray icons are placeholders until Phases 4–5)
  - Print-friendly patient page (auto-opens the browser print dialog)
  - Copy: copies raw Code / Name / Birthday to the clipboard (no labels)
  - Toast notifications (bottom-right) instead of browser `alert()` popups
  - Batch Create testing tool at `/patients/batch-create/` — paste a JSON array of patient dicts, get a per-row success/failure report. Dev convenience, not gated behind Admin Mode — flag if you'd like that restricted before real clinic use.

## Not yet implemented (upcoming phases)
- Phase 4: UA CRUD + PDF generation (WeasyPrint)
- Phase 5: X-ray CRUD + Grok API integration + shortcuts
- Phase 6: Backup/restore, trash UI, settings UI
- Phase 7: Testing

## Known limitation to check on your machine
This sandbox has no network access to install Django, so everything was verified with
Python syntax checks only (`python -m py_compile` on every file) — not a live
`runserver` test. Please run migrations (see below) and click through, and report
anything odd — you've already caught two real bugs this way (the CORS fix, and the
overly-strict search), much appreciated.

## Migrations

Run this after updating the code:
```
python manage.py migrate
```

## Latest UI/UX refactor round
- Magnifying-glass icon is a real submit button in the search bar (dashboard + patient list)
- Dashboard labels renamed: "Total Patient Records" → "Number of Patient Records"; "Highest Patient Code" → "Latest Record Code"
- Admin access moved to the "by Engr. Inigo" footer text (click it to log in/out) — no separate button
- Actions are icon buttons with hover tooltips instead of plain text links
- Patient detail page header now reads "Code — Name"; Age is its own field, separate from Birthday
- New patient form order: Name, Code, Birthday, Sex first, then the rest — Tab/Enter flows naturally
- `confirm()` is still used before Delete (a decision gate, not a notification) — flag if you'd like a custom modal there too

## Round 3 refactor (this update)
- **Admin access** → footer text now links straight to `/django-admin/` (Django's built-in admin), not the custom login page.
- **Copy format changed** to `CODE␠␠␠␠␠␠NAME␠␠␠␠YYYY-M-D` (6 spaces, then 4 spaces, non-zero-padded date) — matches your example exactly. Flag it if the written "yyyy/mm/dd" wording was meant literally instead (slashes, zero-padded) rather than the example.
- **Every list** (Patients) now shows View + Copy actions at minimum.
- **Patient list row actions** no longer include Edit/Delete/Print — those moved to the patient detail page's header, alongside a Copy button.
- **UA action icon** is now a vial; **X-ray action icon** is now a bone (both still placeholders until Phases 4–5).
- **Toast position**: already top-center from the prior round — left as-is since that's one of the two options you offered.
- **Patient form**: "Show more fields" toggle hides Contact Number / Address / Email / Occupation by default; Address is now a resizable textarea; a "Save & Add Another" button sits next to "Create Patient" for fast sequential entry.
- **Search overhaul**: Code / Name / Birthday column headers are now clickable sort toggles (with arrow indicators), and typing in the search box live-updates the results via AJAX (300ms debounce) — no page reload, and the URL still updates so results are shareable/bookmarkable.
- **Batch Create** now accepts a `.txt`/`.csv` file with pipe-delimited rows (`CODE|Name|MM/DD/YYYY|Sex`), in addition to the existing JSON paste option.

## Round 4 — general refactors + Phase 4 (UA module)

### General refactors
- **Civil Status** moved into the "Show more fields" group on the patient form.
- **Batch upload status**: results now show a summary banner ("Processed N
  row(s): X created, Y failed") above the per-row table, and the submit
  button shows "Processing…" while the request is in flight.
- **Better pagination**: replaced the plain "Page X of Y" text with a proper
  windowed control (1 … 4 5 [6] 7 8 … 42, Prev/Next, total count) — reused
  across the patient list and the UA list.

### Phase 4 — UA Results (new)
- Full CRUD at `/ua/` — list (searchable/paginated), create, edit, detail,
  soft-delete.
- **Patient autofill**: typing a name/code in the UA form hits a new
  autocomplete API (`/api/patients/autocomplete/`) and, on selecting a match,
  fills in Name, Age, Sex, and auto-assigns the Requesting Physician via the
  `Doctor` age-range table — all still manually editable afterward.
- **Date Received** defaults to today, editable.
- **Field choices**, per your spec: Ph (5.0–8.5 in 0.5 steps), Sugar/Protein
  (Negative/Trace/+1–+4), Specific Gravity (1.000–1.030 in 0.005 steps),
  Mucous Thread/Epithelial Cells/Bacteria (None/Rare/Few/Moderate/Many/Occasionally)
  are all dropdowns. Pus Cells and Red Blood Cells stay free-text (since
  "TNTC" and other exceptions happen) but preload with `-/HPF` as a starting
  point — I applied that same preload to Red Blood Cells too, since your PDF
  example shows the same `int-int/HPF` convention there; flag it if you'd
  rather RBC stayed blank.
- **Optional findings** (Hyaline Casts, Amorphous Urates Crystals, etc.) sit
  in a collapsible "Show additional findings" section and print below
  Bacteria on the report, only when filled in — plus a small "Add custom
  parameter" UI for anything outside the fixed field list (backed by the
  existing `custom_fields` JSON column).
- **PDF/print report** — `apps/ua/layout.py` draws your
  clinic's letterhead (name, address, tel, signature blocks, "NOT VALID
  WITHOUT DRY SEAL") at exact coordinates on long paper (8.5 x 13 in), used
  for both Print and Download PDF (print at "Actual size"). Letterhead details (clinic
  name/address/tel, medtech/physician name + license numbers) are now
  editable fields on `SystemSettings` — defaults match your uploaded example,
  but can be changed without touching code once the Settings UI exists (Phase 6).
- The vial icon on the patient list and the "Generate UA" action are now live
  (previously disabled placeholders).

### Migration note for this round
`SystemSettings` gained clinic-letterhead fields (`clinic_name`,
`clinic_address`, `clinic_tel`, `medtech_name`, `medtech_license_no`,
`physician_name`, `physician_license_no`). Run:
```
python manage.py makemigrations
python manage.py migrate
```
No changes to `Patient` or `UAResult` this round.

### One more thing to install
~~PDF generation needs WeasyPrint's system dependencies...~~ **Superseded below.**

## Round 5 — PDF engine fix + exact report formatting

### The crash (`libgobject-2.0-0` / error 0x7e)
That's WeasyPrint failing to find its GTK/Cairo/Pango native libraries on
Windows — WeasyPrint needs those installed system-wide, separate from `pip
install`, and that install step is notoriously easy to get wrong on Windows.

**Fix: switched the primary PDF engine to `xhtml2pdf`**, which is pure Python
(built on reportlab) with no native DLL dependencies at all — `pip install
xhtml2pdf` is the whole install. `weasyprint` is left in `requirements.txt`
as an optional alternative if you ever want it, but nothing in the app
depends on it anymore.

**Trade-off to know about:** xhtml2pdf's CSS support is more limited than
WeasyPrint's (no flexbox/grid, more basic box model), so the report template
was rewritten as a table-based layout to fit within that. It also has no
built-in access to Windows' font list the way a browser does — if "Calibri"
isn't resolvable on the machine generating the PDF, it'll fall back silently.
The template's font stack is `Calibri, Carlito, Arial, sans-serif` (Carlito
is a free metric-compatible Calibri substitute); if the PDF comes out in the
wrong font, installing Carlito or confirming Calibri is a real installed
font (not just an Office-only font) on that machine should fix it.

### Report formatting — now matched to your Excel template exactly
Pulled fonts, sizes, colors, borders, and page margins directly from the
`NONE` sheet's cell formatting and page setup:
- Page margins: 1.265in top, 0.25in sides, 0.75in bottom (from the sheet's actual page setup)
- Clinic name: Calibri 22 bold, centered
- Address / tel: "Calibri Light" bold 11, centered
- Thick rule under the header (2.5pt solid)
- Patient info block: Calibri 11, each value underlined (matching the fill-in-form look from the sheet)
- "URINALYSIS RESULT": Calibri 16 bold, uppercase, centered
- Results grid: two columns, label left / underlined value, matching the sheet's row layout — optional findings (WBC in Clumps, Hyaline Casts, etc.) continue directly below Bacteria in the same style, no separate heading, matching your example sheets exactly
- "NOT VALID WITHOUT DRY SEAL": Calibri **9**, red — the sheet itself has this at size 11, but I went with your explicit instruction (9) since you called it out directly; flag it if you'd rather match the sheet's actual 11
- Signature blocks: name sits above a bottom-border line, title and license number sit below it — both Medical Technologist and Physician blocks

No model/migration changes this round — purely the PDF engine and template.

## Round 6 — dashboard semantics + batch-create polish

- **Batch Create** is now a real toolbar button (with an upload icon) next to
  "+ New Patient" on the patient list, instead of a small muted text link.
- **Batch upload loading state**: submitting either batch-create form now
  shows a full-page overlay with a spinner ("Processing your batch upload…")
  until the results page loads — useful for larger files that take a moment.

No model/migration changes this round.

## Round 7 — Phase 5: X-ray Results (built from your Flask reference tool)

Matched your reference tool's flow and UI patterns (step badges, tabs, review
cards with inline edit, loading bar, toast feedback) restyled into SA
Systems' existing color palette, and adapted per your answers:

- **Patient linkage**: every parsed X-ray result now links to a real `Patient`
  record. Each parsed card auto-searches by last name against your patient
  database and pre-fills the top match — you can override it by searching
  again before saving. A result can't be saved until it's linked.
- **Overlay PDF only**: kept the coordinate-based overlay generator for your
  pre-printed template paper (same coordinates as your reference tool — same
  physical form). Skipped the full-letterhead report PDF per your answer.
- **Autosave**: "Generate Overlay PDF & Save" does both in one action —
  creates an `XRayResult` per patient (linked, with its own reprint-able PDF
  saved to the PDF folder) *and* returns the combined multi-page overlay PDF
  for the whole batch, same as clicking "Print on Template" did in your tool.
- **Groq, not Grok**: confirmed and built against Groq
  (`llama-3.3-70b-versatile`) to match what you actually have working. The
  system-settings field is still named `grok_*` internally (avoided a
  pointless rename migration) but it's Groq under the hood — set the API key
  via Django admin (`SystemSettings`) once Admin Settings UI exists, or via
  `/django-admin/` in the meantime.
- **List/detail/edit/delete/reprint** for individual X-ray results, same
  pattern as UA results.

### Security note
Your uploaded `app.py` had a live Groq API key hardcoded in it. Now that
it's been shared here, I'd rotate that key in your Groq account and store
the new one only in `SystemSettings` (encrypted at rest), not in source.

### Previously flagged as "not carried over" — now built
- **Batch view** — `/xray/batches/` groups results by each "Parse & Save" run, with a combined reprint action. (The session-grouped *History* UI from your reference tool specifically — with its collapsible cards — wasn't rebuilt; this is a simpler list+detail version. Say the word if you want the collapsible-card style specifically.)
- **Dark theme** — now the site-wide default, with a light/dark toggle in the top nav (persisted in the browser).
- Multi-select reprint is still per-record or per-batch, not an arbitrary multi-select — flag it if you need that specifically.

## Round 7 — Admin Settings, theme, logo, live batch progress, list filters, X-ray batches

- **Admin Settings page is now real** (`/settings/`, admin-only): paste your Groq API key there (it gets encrypted before saving — pasting it directly into `/django-admin/` would NOT work correctly, since that field expects an already-encrypted value). Also edits the parsing model/prompt, PDF folder, and clinic letterhead fields. See "Using your Groq key" below.
- **Logo**: your uploaded mark is now the topbar logo and favicon (`static/images/logo.png`).
- **Site-wide theme overhaul**: adopted your reference X-ray tool's whole design system (IBM Plex Sans/Mono, navy/accent/green/red/purple palette, card/badge/button styles) — dark by default, with a toggle button in the top nav that persists your choice.
- **Batch Create button** now matches "+ New Patient" styling (they share one button style).
- **Batch upload progress**: both the file and JSON batch-create forms now parse client-side, upload in chunks of 25, and show a live progress bar + running created/failed counts instead of one silent request.
- **UA/X-ray lists**: sortable column headers (Code, Patient, Date, Case No. where applicable) plus filters — UA by Requesting Physician and date range, X-ray by date range.
- **X-ray batches**: new `XRayBatch` model groups every "Parse & Save" run; `/xray/batches/` lists them, each with a detail view and a "reprint whole batch" action.

### Using your Groq key
1. Go to `/settings/` (or click "Settings" in the nav — visible only in Admin Mode; click "by Engr. Inigo" in the footer to log in first).
2. Paste your key into **Groq API Key** and hit **Save Settings**.
3. That's it — the X-ray parse tool reads it from there now. If you ever need a fresh key, generate one at console.groq.com and repeat this step; the old one stays encrypted at rest either way.

## Round 8 — optional patient linking, input styling, X-ray label cleanup

- **Patient linking is now automatic-if-found, optional otherwise** — for
  both UA and X-ray. If a match is found (autocomplete for UA, fuzzy
  last-name match for X-ray), it links automatically; if not, the result
  still saves with `patient` left blank (`null=True` now) rather than
  blocking the save. Each list page shows an **"N Unlinked"** button when
  there are any, filtering to just those — link them later by opening Edit
  and searching for the now-encoded patient.
- **Migration needed**: `patient` is now nullable on both `UAResult` and
  `XRayResult`. Run `makemigrations && migrate` (no data loss — existing
  linked records are untouched, this only relaxes the constraint).
- **Styled file/date inputs**: the batch-create file picker and the From/To
  date filters on both list pages now match the rest of the theme instead of
  looking like unstyled browser defaults.
- **X-ray labels de-"batch"-ified**: the button is "New X-ray Result(s)"
  (works the same whether you paste one patient or twenty), and the grouped
  view is labeled "Grouped View" / "Grouped X-ray Results" instead of
  "Batch"/"By Batch" anywhere in the UI. (The underlying `XRayBatch` model
  name is just internal plumbing — no user-facing impact.)

## Roadmap — what's left from the original spec

**Built so far:** Patients (CRUD, search/sort/filter, batch import), UA Results (CRUD, PDF, dropdown-driven fields, patient
autofill), X-ray Results (batch paste-and-parse via Groq, overlay PDF,
grouped view, optional linking), Admin Settings, dashboard, Staff/Admin mode.

**Not built yet:**
1. **Trash system UI** — records are already soft-deleted everywhere
   (`is_deleted`/`deleted_at` on Patient, UA, X-ray), but there's no page yet
   to view/restore/permanently-delete them. Right now the only way to see
   deleted records is `/django-admin/`.
2. **Backup/restore** — no UI yet for staff to export/import a portable backup
   file, per the original spec's "Backup System."
3. **X-ray Shortcuts & Abbreviation CRUD UI** — both models exist
   (`XRayShortcut`, `Abbreviation`) but there's no admin page to manage them,
   and the X-ray form doesn't use them yet to auto-expand text as you type.
4. **Multiple admin account management UI** — creating additional admin
   users currently means using `/django-admin/` or `createsuperuser`; no
   in-app "Manage Users" page yet.
5. **Audit Log** — scaffolded in the original plan, not implemented; no
   activity history is currently tracked anywhere.
6. **Analytics dashboard** (patient trends, report volume) — future-phase item,
   not started.
7. **Testing phase** — no automated tests written yet (large-dataset,
   permissions, PDF generation).

Given where things stand, my suggestion would be Trash + Backup next, since
both are data-safety features explicitly called out as important in your
original brief — but happy to prioritize differently if something else is
more urgent for daily use right now.

## Round 9 — bug fixes, doctor management, Trash system

**Bug fixes:**
- **Fixed a real crash**: `/xray/batches/` was throwing `TemplateSyntaxError`
  — that template used `render_pagination` without `{% load patient_extras %}`.
- **Batch upload robustness**: added a hidden `{% csrf_token %}` on the batch-create
  page (guarantees the CSRF cookie exists even if it's the first page loaded),
  a 25-second timeout per chunk so a hung request can't trap you on the
  loading screen forever, and a working **Cancel** button on the overlay.
  Short answer to "am I stuck?": you shouldn't be — if you ever are again,
  Cancel will get you out, and please screenshot/describe what you saw.
- **Fixed spacing bugs**: the X-ray review-and-edit panel had double spacing
  (a global 16px margin stacking with a 10px grid gap); the UA form's "Result
  Values" section had two unevenly-stacked columns (5 rows vs 4) that made it
  look lopsided — restructured so fields pair row-by-row instead (Ph next to
  Red Blood Cells, Sugar next to Mucous Thread, etc.), matching the printed
  report's layout too.

**New:**
- **Doctor management** — `/accounts/doctors/` (linked from Settings): add,
  edit, deactivate, delete doctors and their age ranges.
- **Current Doctor for Pedia/Adult** — two new Settings fields that act as a
  day-to-day override (whoever's on duty) and take priority over the age-range
  table when set. Assumption, since your message got cut off here: I used the
  existing age-17-and-under / 18-and-up threshold from the original spec —
  flag it if you meant a different split.
- **Trash system** — `/trash/` (admin-only, linked in the nav): Patients, UA
  Results, and X-ray Results that have been soft-deleted, each with Restore
  and permanent Delete Forever actions.

### Migration note for this round
New: `Doctor` gets no schema change, but `SystemSettings` gains
`current_pedia_doctor` and `current_adult_doctor`. Run:
```
python manage.py makemigrations
python manage.py migrate
```

### Still outstanding (from the roadmap)
- Backup/restore UI
- X-ray Shortcuts & Abbreviation management UI (and wiring them into the
  X-ray form so typing an abbreviation auto-expands it)
- Multi-admin management UI (works via `/django-admin/` today)
- Audit Log (not implemented — no activity history tracked yet)
- Analytics dashboard
- Automated tests

## Round 10 — the rest of the roadmap

Everything from the "still outstanding" list is now built:

- **Backup/Restore** (`/backups/`) — create a backup (DB fixture + PDF folder,
  zipped) with one click, download past backups, or restore from an uploaded
  file. Staff-accessible per the original spec (not admin-gated).
- **X-ray Shortcuts & Abbreviations** (`/xray/reference/`, linked from the
  batch tool) — full CRUD, and abbreviations are sent to the Groq parser so
  it expands them consistently in generated reports.
- **Multi-admin management** (`/accounts/users/`, linked from Settings) —
  create additional admin accounts, deactivate/reactivate them. Guards
  against deactivating your own account or the last active admin, so you
  can't lock yourself out.
- **Doctor management** (`/accounts/doctors/`, linked from Settings) — CRUD
  for the age-range table, plus the Pedia/Adult override fields from last round.
- **Audit Log** — every delete/restore/permanent-delete (Patient, UA,
  X-ray), settings save, doctor/user change, and backup create/restore now
  writes an `AuditLog` entry. Dashboard's "Recent Activity" panel shows the
  latest few; `/activity/` (nav, admin-only) has the full paginated trail.
- **Analytics** (`/analytics/`, nav, admin-only) — patient registrations, UA
  results, and X-ray results per month (last 6 months) as simple bar charts,
  plus UA workload by doctor. Deliberately basic — a starting point, not a
  full BI tool.
- **Test suite** — `apps/{patients,ua,xray,accounts,core}/tests.py` now have
  real `TestCase`-based coverage: model behavior (age calc, soft delete/restore,
  optional patient linking), search/sort/filter, the Staff/Admin permission
  boundary on destructive actions, doctor age-matching + the Settings
  override, and audit logging. Run with `python manage.py test`. (This
  sandbox has no Django installed to actually run them — please run the
  suite on your end and let me know what fails, if anything.)

### Migration note for this round
New model: `AuditLog` (core app). No changes to existing models. Run:
```
python manage.py makemigrations
python manage.py migrate
```

### Genuinely remaining (lower priority, not started)
- Deeper analytics (exportable reports, date-range filters on the charts)
- A collapsible/expandable History UI matching your reference tool's exact
  look for the X-ray batch view (current version is a simpler list+detail)
- CI/deployment automation

## Local development setup

```bash
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt

copy .env.example .env
# edit .env: set DJANGO_SECRET_KEY to a random string, leave DJANGO_ENV=dev

python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser   # creates your first Admin Mode account
python manage.py runserver
```

Visit `http://127.0.0.1:8000/` — you'll land on the dashboard in **Staff Mode**
(no login). Click "by Engr. Inigo" in the footer to switch to **Admin Mode**.

## Notes
- `DJANGO_ENV=prod` turns on production settings (WhiteNoise static files, stricter security headers) — it does **not** require Postgres. Database is still SQLite by default even in prod; see "Database: SQLite vs PostgreSQL" below.
- The Grok API key is encrypted at rest (see `apps/settings_app/crypto.py`) using a key derived from `DJANGO_SECRET_KEY` — keep that secret safe and back it up separately from the database.
- Patient codes are manually entered by staff (not auto-generated) and must be unique — enforced at the database level, even against trashed records.

## Database: SQLite vs PostgreSQL

**SQLite is the default in both dev and production**, and it's a genuinely
fine choice for a single clinic — the "28,000+ patients" scale from the
original spec is small for SQLite. Nothing extra to install or configure.

The one thing to watch for: SQLite locks the whole database file briefly on
each write, so if several staff save records at the exact same moment, one
of them can occasionally hit a "database is locked" error. For a handful of
workstations this is usually rare enough not to matter in practice.

**Switch to PostgreSQL if:**
- You start actually seeing "database is locked" errors during normal use, or
- You outgrow a single server PC and want the database reachable from
  multiple app servers.

To switch: set `DB_ENGINE=postgres` and the `POSTGRES_*` variables in
`.env`, then follow the PostgreSQL setup steps in
`docs/PRODUCTION_DEPLOYMENT.md`. Until then, skip that section entirely.

## Round 11 — production deployment

- **`docs/PRODUCTION_DEPLOYMENT.md`** — full walkthrough: PostgreSQL setup,
  fixed IP, `SA-system.local` hostname resolution via the `hosts` file,
  Windows Firewall rule, running via Waitress (pure-Python production WSGI
  server — no nginx/IIS needed), auto-start on boot via Task Scheduler, and
  scheduled nightly backups.
- **`start_production.bat`** — migrates, collects static files, and starts
  the server via Waitress in one step.
- **`python manage.py create_backup`** — new management command that does
  exactly what the "Create Backup Now" button does, headlessly — built for
  Task Scheduler to run nightly. The backup logic was extracted into
  `apps/backups/services.py` so the button and the command share one
  implementation instead of two copies drifting apart.
- **WhiteNoise** added for production static file serving (compressed,
  hashed filenames, no separate web server process needed).
- **Cleaned up dead config**: `GROK_API_KEY`, `GROK_API_URL`, and
  `PDF_ROOT_FOLDER` were leftover env-var settings from before the Groq
  switch and are no longer read by any code — everything Groq/PDF-related
  is configured via the in-app Admin Settings page now. Removed from
  `base.py` and `.env.example` to avoid the confusion of two places that
  look like they configure the same thing.

No new migrations this round — settings/deployment changes only.

## Round 12 — permission model adjustments + dashboard content

- **Backup loading screen** — Create/Restore now show a loading overlay
  while the request is in flight (dumpdata + zipping media can take a
  moment). Fixed a real bug while wiring this up: the restore confirmation
  and the loading overlay were two independent listeners, so the overlay
  would have shown even if you clicked "Cancel" on the confirm dialog —
  consolidated into one listener so Cancel actually cancels.
- **Activity Log and Analytics are now staff-visible** (previously
  Admin-only) — both are read-only reporting, nothing mutates data there.
- **Recent Generated Reports** (dashboard) — now actually populated: the 6
  most recent UA + X-ray results, interleaved by creation time, each linking
  to its detail page. Staff-visible.
- **System Status** (dashboard) — now shows real setup checks: Groq API key
  set/not set, active doctor count, and whether the Pedia/Adult doctor
  overrides are configured. Staff-visible (doesn't reveal the key itself,
  just whether one's been set).
- **Nav visibility changed**: Settings and Trash are no longer hidden from
  Staff Mode — they're always shown, just dimmed with a lock icon. Clicking
  either while in Staff Mode sends you to the login page (via the existing
  `admin_required` decorator's redirect) rather than the link simply not
  existing. Backups, Activity, and Analytics show as normal, unlocked links.

No new migrations this round.

## X-ray history, settings access and record codes (Dec 2026)

- **X-Ray Results** opens on History (by group, individual or date) with search,
  sorting, pagination, multi-select **Generate result**, and Created / Printed /
  Submitted status. **Add New Report** holds the dictation parser. The separate
  batch pages and stored per-record PDF copies were removed.
- **Settings:** General and Activity are open to everyone; AI & System (API key,
  model, parsing prompt, PDF folder), Backups and Trash need an admin login.
  Create one with `python manage.py createsuperuser`.
- **Record codes** must be unique among active patients only. A record in Trash
  releases its code, and cannot be restored while another patient uses it.

## X-ray editor, group editing and open backups (Dec 2026)

- **Backups** need no admin login. A restore without login accepts clinic data
  only and keeps the admin-only AI & System values.
- **Shortcuts & Abbreviations** were removed. Their database tables are kept.
- **Add New Report:** full-width steps, a sample button, a character-limit
  warning (`RAW_TEXT_LIMIT` in `apps/xray/views.py`) and per-result Delete.
- **History:** Edit group, date-and-last-name group titles, case number first.

## Chat, API keys, accounts and report names (Dec 2026)

**After updating:** run `python manage.py migrate` and `python manage.py collectstatic --noinput`, then restart the service.

- **Accounts.** Existing logins stay admins. Anyone who can open the app can create a Staff account from the sign-in page; admins can deactivate it under Settings > Users. Staff can use chat; only admins can manage users, API keys, AI settings, the PDF folder and Trash.
- **Profile** (click your picture): display name, photo and password. Photos are kept in `media/avatars/` and are not in backups.
- **Chat** (`/chat/`). Needs a login. New messages show in the bell, a pop-up and the tab title while SA Manager is open. Works on the local network without internet. Files up to 25 MB are kept in `media/chat/`. Chat history, chat files and accounts are **not** part of backups.
- **API keys** (Settings > API keys). Other apps call `GET /api/v1/patients/?code=1234` (or `?q=name`) with `Authorization: Bearer <key>`. A key is shown once.
- **Reply format** used by the API (Settings > General): `{code}`, `{name}`, `{birthday}`.
- **Report file names** (Settings > General): `{date}`, `{surnames}`, `{codes}`, `{count}`.
- **PDF folder** (Settings > AI and system): the folder button browses the server computer. Blank, or a Windows path on Linux, means `~/SA-Reports`.
- **Backup reminder:** shows when no backup has been downloaded for 7 days.
