# SA Systems

**SA Systems** is a local clinic management system built with **Django** to simplify patient record management and automate the generation of Urinalysis (UA) and X-ray reports. Designed for use within a single clinic, it helps improve workflow efficiency while keeping patient information organized and easily accessible over a local network.

## Features

* 👤 Patient record management
* 📋 Multiple UA and X-ray records per patient
* 🩺 Automated UA report generation
* 🤖 AI-assisted X-ray report correction (Grok API)
* 📄 Printable reports with PDF export
* 🔍 Fast patient search and sorting
* 📊 Dashboard analytics charts
* 🎨 Light, dark and Linux-rice themes
* 💾 Database backup and restore
* 🗑️ Trash system for recoverable deletions
* 🔐 Role-based permissions (Staff & Admin)
* ⚙️ Configurable system settings and X-ray parsing

Also included: staff chat with file and image sharing on the local network, API keys for other apps, skipped record codes, and pull-out history per patient. See `docs/SETUP.md`.

## Technology Stack

* **Backend:** Django, Django REST Framework
* **Database:** PostgreSQL (Production), SQLite (Development)
* **Frontend:** Django Templates, HTML, CSS, JavaScript
* **AI Integration:** Grok API (X-ray text correction)

## Project Goals

* Reduce manual paperwork
* Improve clinic workflow efficiency
* Organize patient records in a centralized system
* Generate consistent, printable medical reports
* Provide a maintainable and scalable foundation for future enhancements

## Future Plans

* Audit logs
* Activity history
* Additional report templates
* Enhanced local network deployment
* More AI-assisted workflow features