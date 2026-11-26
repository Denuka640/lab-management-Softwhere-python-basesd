# LabSync — Lab & Batch Timetable Management System

A self-sustaining, locally hosted web application for managing laboratory bookings, batch schedules, and weekly master timetables. Built with **FastAPI**, **Tailwind CSS + Vanilla JavaScript**, and **MySQL (XAMPP)**.

---

## Key Features

- **Public Weekly Master Timetable (`/`)**:
  - Loads immediately without authentication.
  - Fixed **7-day Monday–Sunday** grid defaulting to the current week.
  - Week navigation (**Previous Week**, **Current Week**, **Next Week**), a **Date Picker** that snaps any chosen date to its Monday–Sunday week, and **Lab / Batch** filters.
  - Displays only `approved` slots with **Admin Preset** and **Approved Request** badges.
- **Batch Representative Dashboard (`/dashboard`)**:
  - Each standard user (`role = 'user'`) is assigned to a specific batch in **User Master** and acts as that batch's representative.
  - Requests are locked to the user's assigned batch (both in the UI and enforced on the backend with `403 Forbidden` for any other batch).
  - Track request statuses (`pending`, `approved`, `rejected`, `cancelled`) with administrator remarks and cancel `pending` requests.
- **Administrator Console (`/admin`)**:
  - **Approval Queue**: Approve or reject pending requests with optional remarks.
  - **Direct Preset Scheduler**: Immediately lock a Lab & Batch slot onto the weekly timetable (`booking_type = 'preset'`, `status = 'approved'`).
  - **Revoke**: Cancel any approved booking or preset.
  - **Master Data CRUD**: Manage Labs, Batches, and Users (standard users require an assigned batch and default to `must_change_password = 1`; admins cannot deactivate, demote, or delete their own account).
- **Strict Overlap Prevention**:
  - Uses MySQL InnoDB transactions with `SELECT ... FOR UPDATE` locking on the parent `labs` row and `lab_bookings` so two overlapping `approved` bookings cannot be created for the same lab and date.
- **Self-Sustaining Startup & Host Environment Helper**:
  - Automatically creates `lab_timetable_db`, all 4 tables, missing columns/foreign keys on existing databases (`ensure_column_exists` / `ensure_foreign_key_exists`), and the default `admin` account on startup.
  - `start.bat` automatically runs `setup_env.py`, picks a free port if `8000` is already occupied (e.g., `8001`), opens the app in your browser, and launches Uvicorn.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python 3.10+, FastAPI, Uvicorn, Pydantic |
| **Database** | MySQL (XAMPP, `127.0.0.1:3306`, InnoDB, `utf8mb4`) via PyMySQL |
| **Security & Auth** | `bcrypt` password hashing, `itsdangerous` HTTP-only signed session cookies |
| **Frontend** | Semantic HTML5, Jinja2 Templates, Tailwind CSS (CDN), Vanilla ES6+ Fetch API |

---

## Quick Start (Windows + XAMPP)

1. **Ensure XAMPP is installed** (or MySQL is available on `127.0.0.1:3306` with user `root` and empty password `""`).
2. **One-Click Launch**: Double-click `start.bat`.
   - If `.venv` is missing or MySQL is stopped, `start.bat` automatically runs the environment helper (`setup_env.bat` / `setup_env.py`), creates `.venv`, installs packages from `requirements.txt`, attempts to start XAMPP MySQL, initializes `lab_timetable_db`, detects an available port (default `8000`, or next free port such as `8001`), opens your browser, and launches Uvicorn.
   - Keep the terminal window open while using the application.

### Default Administrator Credentials
- **Username**: `admin`
- **Password**: `Admin@123`

> **Note**: Change the default administrator password after your first login using the **Change Password** button in the top bar.

---

## Automated Environment Setup Helper

If you are setting up a fresh host machine or want to repair the environment without starting the server:
- Double-click **`setup_env.bat`** (or run `python setup_env.py`).
- What it checks and fixes automatically:
  1. Verifies Python 3.10+ (and attempts `winget` installation on Windows if missing).
  2. Creates `.venv` if absent.
  3. Installs all dependencies from `requirements.txt` into `.venv`.
  4. Checks TCP port `127.0.0.1:3306` and auto-starts XAMPP `mysqld.exe` (or Windows `mysql` service) if MySQL is not running.
  5. Runs `init_database()` to create `lab_timetable_db`, tables, any missing columns/constraints, and the default admin user.

---

## Database Schema (`lab_timetable_db`)

1. **`users`**: `user_id` (PK), `username` (UNIQUE), `password_hash`, `full_name`, `role` (`admin` | `user`), `batch_id` (FK -> `batches`, NULL for admins / required for standard users), `must_change_password`, `is_active`, `created_at`, `updated_at`.
2. **`labs`**: `lab_id` (PK), `lab_code` (UNIQUE), `lab_name`, `capacity`, `location`, `is_active`, `created_at`.
3. **`batches`**: `batch_id` (PK), `batch_code` (UNIQUE), `batch_name`, `department`, `is_active`, `created_at`.
4. **`lab_bookings`**: `booking_id` (PK), `lab_id` (FK), `batch_id` (FK), `requested_by` (FK), `approved_by` (FK, NULL), `booking_date`, `start_time`, `end_time`, `purpose`, `booking_type` (`request` | `preset`), `status` (`pending` | `approved` | `rejected` | `cancelled`), `admin_remarks`, `created_at`, `updated_at`.

---

## Project Structure

```text
lab management/
├── main.py                  # FastAPI app, lifespan DB init, page & auth routes
├── database.py              # MySQL connection, schema/column migration helpers & seeder
├── auth.py                  # Bcrypt helpers, signed cookie auth, role guards
├── setup_env.py             # Automated host environment & port detection helper
├── setup_env.bat            # Windows wrapper for setup_env.py
├── start.bat                # One-click setup + auto-port Uvicorn launcher
├── requirements.txt         # Python dependencies
├── routers/
│   ├── timetable.py         # Public weekly timetable & filter endpoints
│   ├── bookings.py          # Batch-rep requests, admin approvals, presets, overlap checks
│   └── masters.py           # Admin CRUD for Labs, Batches, and Users
├── templates/
│   ├── index.html           # Public 7-day weekly timetable
│   ├── login.html           # Sign-in page
│   ├── user_dashboard.html  # Batch representative dashboard
│   └── admin_dashboard.html # Administrator console
└── static/js/
    └── app.js               # Fetch API client, grid renderer, modals, toasts
```

---

## Troubleshooting

- **MySQL connection error (`2003`)**: Open **XAMPP Control Panel** and click **Start** next to **MySQL**, or run `setup_env.bat`.
- **Port 8000 already in use (`WinError 10013`)**: `start.bat` automatically detects if `8000` is occupied and switches to the next available port (e.g., `8001`), printing the exact URL in the console.
- **Forgot password**: Log in as an Admin and reset the user's password in **User Master**.
