# PayEase - Employee Payroll Management System

A web-based payroll system built with Python Flask (OOP, JSON storage) and an HTML/CSS/JavaScript frontend using Jinja2 templates.

## Features
- Role-based login: Super Admin, Admin, HR Manager
- Employee management (add, edit, delete, search, details) for Full-Time and Part-Time staff
- Payroll calculation with bonus and deductions; hours for Part-Time staff
- Payroll correction that keeps the old record as "superseded" (audit trail)
- Printable payslips
- Payroll history with employee filter
- User management (create, change role, activate/deactivate, reset password, delete)
- CSRF protection, hashed passwords, login lockout, session timeout

## Project structure
```
payroll-system/
├── README.md
├── backend/
│   ├── main.py
│   └── data/                 (JSON files are created here automatically)
└── frontend/
    ├── templates/            (base.html + 11 page templates)
    └── static/
        ├── css/style.css
        ├── js/script.js
        └── images/
```
Do not create `backend/templates` or `backend/static`: if they exist, the backend ignores the `frontend` folder.

## Setup and run
1. Install Python 3.9+ and Flask: `pip install flask`
2. Create the Super Admin (first time only):
   ```
   cd backend
   python main.py setup
   ```
3. Start the app: `python main.py`
4. Open http://127.0.0.1:5000

Optional: set `PAYEASE_SECRET_KEY` to use your own session key, and `PAYEASE_HTTPS=1` when serving over HTTPS.

## Roles
| Feature | Super Admin | Admin | HR Manager |
|---|---|---|---|
| Dashboard, employees, search | Yes | Yes | Yes |
| Add / edit / delete employees | Yes | Yes | Yes |
| See salary and hourly rates | Yes | Yes | No |
| Calculate / correct payroll | Yes | Yes | No |
| Payslips and payroll history | Yes | Yes | No |
| User management | Yes | No | No |

HR Manager can enter a salary when adding an employee but never sees salary figures. When editing, leaving the pay box blank keeps the current pay. Permissions are enforced by the backend; the sidebar only hides unavailable items.

## Testing checklist
- Create an Admin and an HR Manager in User Management.
- HR Manager: no Payroll, History or Users in the sidebar; no salary column; opening `/payroll` shows "Access denied".
- Admin: add Full-Time and Part-Time employees; calculate payroll; calculate the same period again to see the existing record and Correct Payroll form; check history shows Active/Superseded; open and print a payslip.
- Super Admin: change role, deactivate (user is logged out), activate, reset password, delete.

## Troubleshooting
- **No styling:** check `frontend/static/css/style.css` exists, then hard refresh (Ctrl + F5).
- **TemplateNotFound:** all 12 files must be in `frontend/templates`.
- **Setup message on login page:** run `python main.py setup`.
- **Startup error about a corrupted JSON file:** the app could not back it up. Fix or move that file in `backend/data`, then restart.

## Known limitations
- Failed-login counters are kept in memory and reset when the app restarts.
- JSON file storage is not designed for many users writing at the same time.
- Amounts are shown without a currency symbol.
- Intended for learning/small-scale use, not production deployment.

## Note for the project report
The original proposal describes a command-line application. The final system is a web-based payroll management system, so the documentation should describe it that way.