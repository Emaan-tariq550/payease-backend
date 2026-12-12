"""
PayEase - Employee Payroll Management System
Single-file Python backend (Flask + OOP + JSON storage)

File location: payroll-system/backend/main.py
"""

# =====================================================================
# SECTION 1: IMPORTS
# =====================================================================
import os
import sys
import json
import math
import getpass
import secrets
from datetime import datetime, timedelta
from abc import ABC, abstractmethod

from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash


# =====================================================================
# SECTION 2: SETTINGS AND CONSTANTS
# =====================================================================
COMPANY_NAME = "PayEase"


BASE_DIR = os.path.dirname(os.path.abspath(__file__))

IS_VERCEL = os.environ.get("VERCEL") == "1"

if IS_VERCEL:
    DATA_DIR = "/tmp/data"

    from vercel.blob import sync as blob
    from vercel.blob._internal.credentials import default_sync_credentials
else:
    DATA_DIR = os.path.join(BASE_DIR, "data")


EMPLOYEES_FILE = os.path.join(DATA_DIR, "employees.json")
HISTORY_FILE = os.path.join(DATA_DIR, "payroll_history.json")
USERS_FILE = os.path.join(DATA_DIR, "users.json")
DEPARTMENTS_FILE = os.path.join(DATA_DIR, "departments.json")
ACTIVITY_FILE = os.path.join(DATA_DIR, "activity_logs.json")
ATTENDANCE_FILE = os.path.join(DATA_DIR, "attendance.json")
LEAVES_FILE = os.path.join(DATA_DIR, "leaves.json")
SECRET_KEY_FILE = os.path.join(DATA_DIR, "secret_key.txt")

if os.path.isdir(os.path.join(BASE_DIR, "templates")):
    TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
    STATIC_DIR = os.path.join(BASE_DIR, "static")
else:
    TEMPLATE_DIR = os.path.join(BASE_DIR, "..", "frontend", "templates")
    STATIC_DIR = os.path.join(BASE_DIR, "..", "frontend", "static")

FULL_TIME = "Full-Time"
PART_TIME = "Part-Time"

SUPER_ADMIN = "super_admin"
ADMIN = "admin"
HR_MANAGER = "hr_manager"
DEPARTMENT_MANAGER = "department_manager"
EMPLOYEE = "employee"

ROLE_LABELS = {
    SUPER_ADMIN: "Super Admin",
    ADMIN: "Admin",
    HR_MANAGER: "HR Manager",
    DEPARTMENT_MANAGER: "Department Manager",
    EMPLOYEE: "Employee",
}
ALL_ROLES = [SUPER_ADMIN, ADMIN, HR_MANAGER, DEPARTMENT_MANAGER, EMPLOYEE]
SWITCHABLE_ROLES = [ADMIN, HR_MANAGER]

DEPARTMENT_STATUSES = ["Active", "Inactive"]
EMPLOYMENT_STATUSES = ["Active", "On Leave", "Resigned", "Terminated"]
ATTENDANCE_STATUSES = ["Present", "Absent", "Late", "Half-Day", "On Leave"]
LEAVE_STATUSES = ["Pending", "Approved", "Rejected"]
PAYROLL_STATUSES = ["Draft", "Pending Review", "Approved", "Finalized"]

EMPTY_PROFILE = {
    "email": "",
    "phone": "",
    "address": "",
    "department_id": "",
    "manager_employee_id": "",
    "joining_date": "",
    "employment_status": "Active",
    "leave_balance": 12,
}

TEMPLATES = {
    "login": "login.html",
    "dashboard": "dashboard.html",
    "employees": "employees.html",
    "add_employee": "add_employee.html",
    "edit_employee": "edit_employee.html",
    "employee_details": "employee_details.html",
    "search": "search.html",
    "payroll": "payroll.html",
    "payslip": "payslip.html",
    "history": "history.html",
    "users": "admin_management.html",
    "departments": "departments.html",
    "edit_department": "edit_department.html",
    "activity": "activity_logs.html",
    "attendance": "attendance.html",
    "leaves": "leaves.html",
    "profile": "my_profile.html",
}

MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 5
SESSION_HOURS = 2
MAX_AMOUNT = 1000000000


class PayrollError(Exception):
    """Custom exception for expected application and validation errors."""
    pass


class DuplicatePayrollError(PayrollError):
    """Raised when payroll already exists for an employee and period."""
    pass


# =====================================================================
# SECTION 3: FILE HANDLING HELPERS (JSON)
# =====================================================================
def read_json_list(file_path):
    os.makedirs(DATA_DIR, exist_ok=True)

    if IS_VERCEL:
        filename = os.path.basename(file_path)
        blob_path = "payease-data/" + filename

        try:
            # ?cache=0 reads the latest copy instead of a cached one
            # (the cache can stay stale for up to 60 seconds).
            store_id = default_sync_credentials().store_id.lower()
            result = blob.get_blob(
                "https://" + store_id + ".private.blob.vercel-storage.com/"
                + blob_path + "?cache=0",
                access="private"
            )
            data = json.loads(result.body.decode("utf-8"))

        except blob.BlobNotFoundError:
            seed_path = os.path.join(
                BASE_DIR, "data", filename
            )

            if os.path.exists(seed_path):
                with open(seed_path, "r", encoding="utf-8") as file:
                    data = json.load(file)
            else:
                data = []

            if not isinstance(data, list):
                raise PayrollError(
                    filename + " must contain a JSON list."
                )

            write_json_file(file_path, data)
            return data

        except (ValueError, UnicodeDecodeError):
            raise PayrollError(
                filename + " is corrupted in cloud storage."
            )

        if not isinstance(data, list):
            raise PayrollError(
                filename + " must contain a JSON list."
            )

        return data

    # Normal local JSON storage
    if not os.path.exists(file_path):
        write_json_file(file_path, [])
        return []

    try:
        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, list):
            raise ValueError("Expected JSON list")

        return data

    except (ValueError, OSError):
        backup_name = (
            file_path + ".corrupt-" +
            datetime.now().strftime("%Y%m%d%H%M%S")
        )

        try:
            os.replace(file_path, backup_name)
            print("WARNING: Corrupted file backed up.")
        except OSError:
            raise PayrollError(
                "JSON file is corrupted and could not be backed up."
            )

        return []


def write_json_file(file_path, data):

    if IS_VERCEL:
        filename = os.path.basename(file_path)

        blob.put_blob(
            "payease-data/" + filename,
            json.dumps(data, indent=4).encode("utf-8"),
            access="private",
            content_type="application/json",
            allow_overwrite=True
        )
        return

    # Normal local JSON storage
    temp_path = file_path + ".tmp"

    try:
        os.makedirs(os.path.dirname(file_path), exist_ok=True)

        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

        os.replace(temp_path, file_path)

    except OSError:
        raise PayrollError(
            "Could not save data to file. Check folder permissions."
        )

def get_secret_key():

    env_key = os.environ.get("PAYEASE_SECRET_KEY")

    if env_key:
        return env_key

    if IS_VERCEL:
        raise RuntimeError(
            "PAYEASE_SECRET_KEY is missing from Vercel."
        )

    os.makedirs(DATA_DIR, exist_ok=True)

    if os.path.exists(SECRET_KEY_FILE):
        with open(SECRET_KEY_FILE, "r", encoding="utf-8") as file:
            saved = file.read().strip()

        if saved:
            return saved

    new_key = secrets.token_hex(32)

    with open(SECRET_KEY_FILE, "w", encoding="utf-8") as file:
        file.write(new_key)

    return new_key
# =====================================================================
# SECTION 4: VALIDATION AND PROFILE HELPERS
# =====================================================================
def validate_text(value, field_name, max_length=60):
    text = "" if value is None else str(value).strip()
    if not text:
        raise PayrollError(field_name + " cannot be empty.")
    if len(text) > max_length:
        raise PayrollError(field_name + " is too long (max " + str(max_length) + " characters).")
    return text


def validate_employee_id(value):
    text = validate_text(value, "Employee ID", 20)
    for ch in text:
        if not ((ch.isascii() and ch.isalnum()) or ch in ("-", "_")):
            raise PayrollError("Employee ID can only contain letters, numbers, '-' and '_'.")
    return text


def validate_number(value, field_name):
    if value is None or str(value).strip() == "":
        raise PayrollError(field_name + " is required.")
    try:
        num = float(str(value).strip())
    except ValueError:
        raise PayrollError(field_name + " must be a number.")
    if not math.isfinite(num):
        raise PayrollError(field_name + " must be a valid number.")
    return num


def validate_non_negative(value, field_name):
    num = validate_number(value, field_name)
    if num < 0:
        raise PayrollError(field_name + " cannot be negative.")
    if num > MAX_AMOUNT:
        raise PayrollError(field_name + " is too large.")
    return round(num, 2)


def validate_period(value):
    text = str(value or "").strip()
    try:
        datetime.strptime(text, "%Y-%m")
    except ValueError:
        raise PayrollError("Payroll period must look like 2026-12.")
    return text


def validate_username(value):
    text = str(value or "").strip().lower()
    if len(text) < 3 or len(text) > 20:
        raise PayrollError("Username must be between 3 and 20 characters.")
    for ch in text:
        if not ((ch.isascii() and ch.isalnum()) or ch == "_"):
            raise PayrollError("Username can only contain letters, numbers, and '_'.")
    return text


def validate_password(value):
    pwd = str(value or "")
    if len(pwd) < 8:
        raise PayrollError("Password must be at least 8 characters long.")
    if len(pwd) > 128:
        raise PayrollError("Password is too long (max 128 characters).")
    return pwd


def validate_choice(value, allowed_values, field_name):
    text = str(value or "").strip()
    if text not in allowed_values:
        raise PayrollError("Please select a valid " + field_name.lower() + ".")
    return text


def validate_role(value, allowed_roles):
    role = str(value or "").strip()
    if role not in allowed_roles:
        raise PayrollError("Please select a valid role.")
    return role


def is_valid_amount(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and value >= 0


def clean_history_record(record):
    if not isinstance(record, dict):
        return None
    rec_id = record.get("record_id")
    if isinstance(rec_id, bool) or not isinstance(rec_id, int) or rec_id < 1:
        return None
    for key in ["employee_id", "employee_name", "payroll_period"]:
        if not isinstance(record.get(key), str) or not record.get(key).strip():
            return None
    if record.get("employee_type") not in (FULL_TIME, PART_TIME):
        return None
    try:
        validate_period(record["payroll_period"])
    except PayrollError:
        return None
    for key in ["bonus", "gross_salary", "deductions", "net_salary"]:
        if not is_valid_amount(record.get(key)):
            return None

    cleaned = dict(record)
    for key in ["monthly_salary", "hourly_rate", "working_hours"]:
        if key not in cleaned:
            cleaned[key] = 0
        elif not is_valid_amount(cleaned[key]):
            return None
    if "base_pay" not in cleaned:
        cleaned["base_pay"] = round(cleaned["gross_salary"] - cleaned["bonus"], 2)
    elif not is_valid_amount(cleaned["base_pay"]):
        return None

    if not isinstance(cleaned.get("job_role"), str):
        cleaned["job_role"] = ""
    if not isinstance(cleaned.get("calculation_date"), str):
        cleaned["calculation_date"] = ""
    if cleaned.get("status", "active") not in ("active", "superseded"):
        return None
    cleaned["status"] = cleaned.get("status", "active")
    if cleaned.get("corrects_record_id") is not None and (
        isinstance(cleaned["corrects_record_id"], bool)
        or not isinstance(cleaned["corrects_record_id"], int)
    ):
        return None
    cleaned["corrects_record_id"] = cleaned.get("corrects_record_id")
    cleaned.setdefault("payroll_status", "Draft")
    cleaned.setdefault("approval_date", "")
    return cleaned


def blank_to_zero(value):
    if value is None or str(value).strip() == "":
        return "0"
    return value


def get_current_period():
    return datetime.now().strftime("%Y-%m")


def read_profile(source, fallback=None, strict=False):
    """Read profile fields from an Employee object, form dict, or stored dict."""
    base = dict(EMPTY_PROFILE)
    if isinstance(fallback, dict):
        for k in EMPTY_PROFILE:
            if k in fallback:
                base[k] = fallback[k]
    elif fallback is not None and hasattr(fallback, "profile") and isinstance(fallback.profile, dict):
        for k in EMPTY_PROFILE:
            if k in fallback.profile:
                base[k] = fallback.profile[k]

    if source is None:
        return base
    if hasattr(source, "profile") and isinstance(source.profile, dict):
        for k in EMPTY_PROFILE:
            if k in source.profile:
                base[k] = source.profile[k]
        return base
    if isinstance(source, dict):
        for k in EMPTY_PROFILE:
            if k in source:
                val = source[k]
                if k == "employment_status":
                    val = validate_choice(val, EMPLOYMENT_STATUSES, "Employment status")
                elif k == "leave_balance":
                    val = int(validate_non_negative(blank_to_zero(val), "Leave balance"))
                else:
                    val = str(val or "").strip()
                base[k] = val

    if strict and base.get("employment_status") not in EMPLOYMENT_STATUSES:
        base["employment_status"] = "Active"
    return base


def has_left(target):
    """Return True if an employee or linked user has left the company."""
    if target is None:
        return False
    if hasattr(target, "profile"):
        status = str(read_profile(target).get("employment_status", "Active")).strip().lower()
        return status in ("resigned", "terminated")
    if isinstance(target, dict):
        emp_id = str(target.get("employee_id", "")).strip()
        if emp_id and "payroll_system" in globals():
            emp = payroll_system.find_employee(emp_id)
            if emp is not None:
                return has_left(emp)
        status = str(target.get("employment_status", "Active")).strip().lower()
        return status in ("resigned", "terminated")
    return False


# =====================================================================
# SECTION 5A: EMPLOYEE CLASSES (OOP)
# =====================================================================
class Employee(ABC):
    """Abstract parent class for all employees."""

    def __init__(self, employee_id, name, job_role, employee_type):
        self.__employee_id = validate_employee_id(employee_id)
        self.__name = validate_text(name, "Employee name")
        self.__job_role = validate_text(job_role, "Job role")
        self.__employee_type = employee_type
        self.profile = dict(EMPTY_PROFILE)

    @property
    def employee_id(self):
        return self.__employee_id

    @property
    def name(self):
        return self.__name

    @name.setter
    def name(self, new_name):
        self.__name = validate_text(new_name, "Employee name")

    @property
    def job_role(self):
        return self.__job_role

    @job_role.setter
    def job_role(self, new_role):
        self.__job_role = validate_text(new_role, "Job role")

    @property
    def employee_type(self):
        return self.__employee_type

    def get_employee_type(self):
        return self.__employee_type

    @abstractmethod
    def calculate_salary(self, bonus=0, working_hours=0):
        pass

    @abstractmethod
    def get_salary_info(self):
        pass

    @abstractmethod
    def get_pay_details(self, working_hours=0):
        pass

    @abstractmethod
    def get_pay_rate(self):
        pass

    @abstractmethod
    def update_pay_rate(self, new_value):
        pass

    def calculate_net_salary(self, gross_salary, deductions):
        deductions = validate_non_negative(deductions, "Deductions")
        if deductions > gross_salary:
            raise PayrollError("Deductions cannot be greater than gross salary.")
        return round(gross_salary - deductions, 2)

    def to_dict(self):
        return {
            "employee_id": self.__employee_id,
            "name": self.__name,
            "job_role": self.__job_role,
            "employee_type": self.__employee_type,
            **read_profile(self),
        }


class FullTimeEmployee(Employee):
    """Full-time employee with fixed monthly salary."""

    def __init__(self, employee_id, name, job_role, monthly_salary):
        super().__init__(employee_id, name, job_role, FULL_TIME)
        self.__monthly_salary = validate_non_negative(monthly_salary, "Monthly salary")

    @property
    def monthly_salary(self):
        return self.__monthly_salary

    @monthly_salary.setter
    def monthly_salary(self, new_salary):
        self.__monthly_salary = validate_non_negative(new_salary, "Monthly salary")

    def calculate_salary(self, bonus=0, working_hours=0):
        bonus = validate_non_negative(bonus, "Bonus")
        return round(self.__monthly_salary + bonus, 2)

    def get_salary_info(self):
        return "{:.2f} per month".format(self.__monthly_salary)

    def get_pay_details(self, working_hours=0):
        return {
            "monthly_salary": self.__monthly_salary,
            "hourly_rate": 0,
            "working_hours": 0,
            "base_pay": self.__monthly_salary,
        }

    def get_pay_rate(self):
        return self.__monthly_salary

    def update_pay_rate(self, new_value):
        self.monthly_salary = new_value

    def to_dict(self):
        data = super().to_dict()
        data["monthly_salary"] = self.__monthly_salary
        return data


class PartTimeEmployee(Employee):
    """Part-time employee paid by working hours x hourly rate."""

    def __init__(self, employee_id, name, job_role, hourly_rate):
        super().__init__(employee_id, name, job_role, PART_TIME)
        self.__hourly_rate = validate_non_negative(hourly_rate, "Hourly rate")

    @property
    def hourly_rate(self):
        return self.__hourly_rate

    @hourly_rate.setter
    def hourly_rate(self, new_rate):
        self.__hourly_rate = validate_non_negative(new_rate, "Hourly rate")

    def calculate_salary(self, bonus=0, working_hours=0):
        bonus = validate_non_negative(bonus, "Bonus")
        hours = validate_non_negative(working_hours, "Working hours")
        return round(hours * self.__hourly_rate + bonus, 2)

    def get_salary_info(self):
        return "{:.2f} per hour".format(self.__hourly_rate)

    def get_pay_details(self, working_hours=0):
        hours = validate_non_negative(working_hours, "Working hours")
        return {
            "monthly_salary": 0,
            "hourly_rate": self.__hourly_rate,
            "working_hours": hours,
            "base_pay": round(hours * self.__hourly_rate, 2),
        }

    def get_pay_rate(self):
        return self.__hourly_rate

    def update_pay_rate(self, new_value):
        self.hourly_rate = new_value

    def to_dict(self):
        data = super().to_dict()
        data["hourly_rate"] = self.__hourly_rate
        return data


# =====================================================================
# SECTION 5B: USER ROLE CLASSES (OOP)
# =====================================================================
SELF_SERVICE_PERMISSIONS = [
    "view_own_profile", "edit_own_profile", "view_own_attendance",
    "submit_leave", "view_own_leaves", "view_own_payroll",
]


class User(ABC):
    """Abstract base class for user roles."""

    ROLE = ""

    def __init__(self, username, employee_id=""):
        self.__username = username
        self.__employee_id = employee_id

    @property
    def username(self):
        return self.__username

    @property
    def employee_id(self):
        return self.__employee_id

    @property
    def role(self):
        return self.ROLE

    @property
    def role_label(self):
        return ROLE_LABELS[self.ROLE]

    @abstractmethod
    def get_permissions(self):
        pass

    @abstractmethod
    def creatable_roles(self):
        pass

    @abstractmethod
    def manageable_roles(self):
        pass

    def has_permission(self, permission):
        return permission in self.get_permissions()

    def can_manage_role(self, target_role):
        return target_role in self.manageable_roles()


class SuperAdmin(User):
    ROLE = SUPER_ADMIN

    def get_permissions(self):
        return [
            "view_dashboard", "view_employees", "search_employees", "add_employee",
            "edit_employee", "delete_employee", "view_salary",
            "calculate_payroll", "approve_payroll", "generate_payslip", "view_history",
            "view_departments", "manage_departments", "assign_manager",
            "view_attendance", "verify_attendance", "view_leaves", "review_leaves",
            "manage_users", "change_roles", "view_activity_logs",
        ]

    def creatable_roles(self):
        return [ADMIN, HR_MANAGER]

    def manageable_roles(self):
        return [ADMIN, HR_MANAGER, DEPARTMENT_MANAGER, EMPLOYEE]


class Admin(User):
    ROLE = ADMIN

    def get_permissions(self):
        return [
            "view_dashboard", "view_employees", "search_employees", "add_employee",
            "edit_employee", "delete_employee", "view_salary",
            "calculate_payroll", "approve_payroll", "generate_payslip", "view_history",
            "view_departments", "manage_departments", "assign_manager",
            "view_attendance", "view_leaves", "manage_users",
        ]

    def creatable_roles(self):
        return [HR_MANAGER]

    def manageable_roles(self):
        return [HR_MANAGER, DEPARTMENT_MANAGER, EMPLOYEE]


class HRManager(User):
    ROLE = HR_MANAGER

    def get_permissions(self):
        return [
            "view_dashboard", "view_employees", "search_employees", "add_employee",
            "edit_employee", "view_departments", "assign_manager",
            "view_attendance", "verify_attendance", "view_leaves", "review_leaves",
            "manage_users",
        ]

    def creatable_roles(self):
        return []

    def manageable_roles(self):
        return [DEPARTMENT_MANAGER, EMPLOYEE]


class DepartmentManager(User):
    ROLE = DEPARTMENT_MANAGER

    def get_permissions(self):
        return ([
            "view_dashboard", "view_employees", "search_employees",
            "view_attendance", "submit_attendance", "view_leaves", "decide_leaves",
        ] + SELF_SERVICE_PERMISSIONS)

    def creatable_roles(self):
        return []

    def manageable_roles(self):
        return []


class EmployeeUser(User):
    ROLE = EMPLOYEE

    def get_permissions(self):
        return ["view_dashboard"] + SELF_SERVICE_PERMISSIONS

    def creatable_roles(self):
        return []

    def manageable_roles(self):
        return []


USER_CLASSES = {
    SUPER_ADMIN: SuperAdmin,
    ADMIN: Admin,
    HR_MANAGER: HRManager,
    DEPARTMENT_MANAGER: DepartmentManager,
    EMPLOYEE: EmployeeUser,
}


def build_user(user_record):
    user_class = USER_CLASSES[user_record["role"]]
    return user_class(user_record["username"], user_record.get("employee_id", ""))


def build_permission_table():
    table = {}
    for role in ALL_ROLES:
        sample_user = USER_CLASSES[role]("sample")
        for perm in sample_user.get_permissions():
            table.setdefault(perm, []).append(role)
    return table


PERMISSIONS = build_permission_table()


# =====================================================================
# SECTION 5C: ACTIVITY LOGGER & DEPARTMENTS
# =====================================================================
class ActivityLogger:
    def __init__(self, file_path):
        self.__file_path = file_path
        self.__logs = []
        self.load_logs()

    def load_logs(self):
        self.__logs = []
        for item in read_json_list(self.__file_path):
            act_id = item.get("activity_id") if isinstance(item, dict) else None
            if (
                isinstance(item, dict)
                and isinstance(act_id, int)
                and not isinstance(act_id, bool)
                and isinstance(item.get("username"), str)
                and isinstance(item.get("role"), str)
                and isinstance(item.get("action"), str)
                and isinstance(item.get("timestamp"), str)
            ):
                self.__logs.append(item)
            else:
                print("WARNING: an invalid activity record was skipped.")

    def log(self, username, role, action):
        highest = max([item["activity_id"] for item in self.__logs], default=0)
        entry = {
            "activity_id": highest + 1,
            "username": username,
            "role": role,
            "action": action,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        self.__logs.append(entry)
        try:
            write_json_file(self.__file_path, self.__logs)
        except PayrollError:
            print("WARNING: could not save activity log.")

    def get_recent(self, limit=200):
        return list(reversed(self.__logs[-limit:]))


class Department:
    def __init__(self, department_id, name, status="Active", manager_employee_id="", created_date=""):
        self.__department_id = validate_text(department_id, "Department ID", 20)
        self.__name = validate_text(name, "Department name", 40)
        self.__status = validate_choice(status, DEPARTMENT_STATUSES, "Department status")
        self.__manager_employee_id = str(manager_employee_id or "")
        self.__created_date = str(created_date) if created_date else datetime.now().strftime("%Y-%m-%d")

    @property
    def department_id(self):
        return self.__department_id

    @property
    def name(self):
        return self.__name

    @name.setter
    def name(self, new_name):
        self.__name = validate_text(new_name, "Department name", 40)

    @property
    def status(self):
        return self.__status

    @status.setter
    def status(self, new_status):
        self.__status = validate_choice(new_status, DEPARTMENT_STATUSES, "Department status")

    @property
    def manager_employee_id(self):
        return self.__manager_employee_id

    @manager_employee_id.setter
    def manager_employee_id(self, employee_id):
        self.__manager_employee_id = str(employee_id or "")

    @property
    def created_date(self):
        return self.__created_date

    def to_dict(self):
        return {
            "department_id": self.__department_id,
            "name": self.__name,
            "status": self.__status,
            "manager_employee_id": self.__manager_employee_id,
            "created_date": self.__created_date,
        }


class DepartmentRegistry:
    def __init__(self, file_path):
        self.__file_path = file_path
        self.departments = []
        self.load_departments()

    def load_departments(self):
        self.departments = []
        for item in read_json_list(self.__file_path):
            try:
                dept = Department(
                    item.get("department_id"),
                    item.get("name"),
                    item.get("status", "Active"),
                    item.get("manager_employee_id", ""),
                    item.get("created_date", ""),
                )
            except (PayrollError, AttributeError):
                print("WARNING: an invalid department record was skipped.")
                continue
            if self.find_department(dept.department_id) is None and self.find_by_name(dept.name) is None:
                self.departments.append(dept)
            else:
                print("WARNING: a duplicate department was skipped.")

    def save_departments(self):
        write_json_file(self.__file_path, [d.to_dict() for d in self.departments])

    def find_department(self, department_id):
        wanted = str(department_id or "").strip().lower()
        for dept in self.departments:
            if dept.department_id.lower() == wanted:
                return dept
        return None

    def find_by_name(self, name):
        wanted = str(name or "").strip().lower()
        for dept in self.departments:
            if dept.name.lower() == wanted:
                return dept
        return None

    def get_next_id(self):
        highest = 0
        for dept in self.departments:
            text = dept.department_id
            if text.startswith("DEP-") and text[4:].isdigit():
                highest = max(highest, int(text[4:]))
        return "DEP-" + str(highest + 1).zfill(3)

    def add_department(self, name):
        name = validate_text(name, "Department name", 40)
        if self.find_by_name(name) is not None:
            raise PayrollError("A department named '" + name + "' already exists.")
        dept = Department(self.get_next_id(), name)
        self.departments.append(dept)
        try:
            self.save_departments()
        except PayrollError:
            self.departments.remove(dept)
            raise
        return dept

    def update_department(self, department_id, name, status):
        dept = self.find_department(department_id)
        if dept is None:
            raise PayrollError("Department not found.")
        new_name = validate_text(name, "Department name", 40)
        new_status = validate_choice(status, DEPARTMENT_STATUSES, "Department status")
        other = self.find_by_name(new_name)
        if other is not None and other is not dept:
            raise PayrollError("A department named '" + new_name + "' already exists.")
        old_name, old_status = dept.name, dept.status
        dept.name, dept.status = new_name, new_status
        try:
            self.save_departments()
        except PayrollError:
            dept.name, dept.status = old_name, old_status
            raise
        return dept


# =====================================================================
# SECTION 5D: ATTENDANCE & LEAVE MANAGER
# =====================================================================
class OrganizationManager:
    def __init__(self, attendance_file, leaves_file):
        self.attendance_file = attendance_file
        self.leaves_file = leaves_file
        self.attendance = []
        self.leaves = []
        self.load_all()

    def load_all(self):
        self.attendance = [r for r in read_json_list(self.attendance_file) if isinstance(r, dict)]
        self.leaves = [l for l in read_json_list(self.leaves_file) if isinstance(l, dict)]

    def save_attendance(self):
        write_json_file(self.attendance_file, self.attendance)

    def save_leaves(self):
        write_json_file(self.leaves_file, self.leaves)

    def _next_id(self, rows, field):
        highest = 0
        for row in rows:
            val = row.get(field, 0)
            if isinstance(val, int) and not isinstance(val, bool) and val > highest:
                highest = val
        return highest + 1

    def submit_attendance(self, employee, date_str, check_in, check_out, working_hours, status):
        prof = read_profile(employee)
        rec = {
            "record_id": self._next_id(self.attendance, "record_id"),
            "employee_id": employee.employee_id,
            "employee_name": employee.name,
            "department_id": prof.get("department_id", ""),
            "date": validate_text(date_str, "Date", 20),
            "check_in": str(check_in or "09:00").strip(),
            "check_out": str(check_out or "17:00").strip(),
            "working_hours": validate_non_negative(blank_to_zero(working_hours), "Working hours"),
            "status": validate_choice(status, ATTENDANCE_STATUSES, "Attendance status"),
            "verified": False,
        }
        self.attendance.append(rec)
        self.save_attendance()
        return rec

    def verify_attendance(self, record_id):
        for row in self.attendance:
            if row.get("record_id") == int(record_id):
                row["verified"] = True
                self.save_attendance()
                return row
        raise PayrollError("Attendance record not found.")

    def submit_leave(self, employee, leave_type, start_date, end_date, reason):
        prof = read_profile(employee)
        req = {
            "leave_id": self._next_id(self.leaves, "leave_id"),
            "employee_id": employee.employee_id,
            "employee_name": employee.name,
            "department_id": prof.get("department_id", ""),
            "leave_type": validate_text(leave_type, "Leave type", 30),
            "start_date": validate_text(start_date, "Start date", 20),
            "end_date": validate_text(end_date, "End date", 20),
            "reason": validate_text(reason, "Reason", 200),
            "status": "Pending",
            "request_date": datetime.now().strftime("%Y-%m-%d"),
            "reviewed_by": "",
        }
        self.leaves.append(req)
        self.save_leaves()
        return req

    def decide_leave(self, leave_id, decision, reviewer_username, employee=None):
        decision = validate_choice(decision, ["Approved", "Rejected"], "Leave decision")
        for req in self.leaves:
            if req.get("leave_id") == int(leave_id):
                req["status"] = decision
                req["reviewed_by"] = reviewer_username
                if decision == "Approved" and employee is not None:
                    bal = int(read_profile(employee).get("leave_balance", 12))
                    employee.profile["leave_balance"] = max(0, bal - 1)
                    self.submit_attendance(
                        employee,
                        req.get("start_date", datetime.now().strftime("%Y-%m-%d")),
                        "09:00",
                        "17:00",
                        8,
                        "On Leave",
                    )
                self.save_leaves()
                return req
        raise PayrollError("Leave request not found.")


# =====================================================================
# SECTION 6: PAYROLL SYSTEM CLASS
# =====================================================================
class PayrollSystem:
    def __init__(self, employees_file, history_file):
        self.employees_file = employees_file
        self.history_file = history_file
        self.employees = []
        self.history = []
        self.load_employees()
        self.load_history()

    def create_employee_from_dict(self, data):
        if not isinstance(data, dict):
            raise PayrollError("Invalid employee data.")
        emp_type = data.get("employee_type")
        if emp_type == FULL_TIME:
            emp = FullTimeEmployee(
                data.get("employee_id"),
                data.get("name"),
                data.get("job_role"),
                data.get("monthly_salary"),
            )
        elif emp_type == PART_TIME:
            emp = PartTimeEmployee(
                data.get("employee_id"),
                data.get("name"),
                data.get("job_role"),
                data.get("hourly_rate"),
            )
        else:
            raise PayrollError("Unknown employee type.")
        emp.profile = read_profile(data, dict(EMPTY_PROFILE), strict=True)
        return emp

    def load_employees(self):
        self.employees = []
        for item in read_json_list(self.employees_file):
            try:
                emp = self.create_employee_from_dict(item)
                if self.find_employee(emp.employee_id) is None:
                    self.employees.append(emp)
                else:
                    print("WARNING: duplicate employee ID skipped: " + emp.employee_id)
            except (PayrollError, AttributeError, TypeError):
                print("WARNING: an invalid employee record was skipped.")

    def load_history(self):
        self.history = []
        seen_ids = set()
        for raw in read_json_list(self.history_file):
            cleaned = clean_history_record(raw)
            if cleaned is None:
                print("WARNING: an invalid payroll record was skipped.")
                continue
            if cleaned["record_id"] in seen_ids:
                print("WARNING: duplicate payroll record_id skipped: " + str(cleaned["record_id"]))
                continue
            seen_ids.add(cleaned["record_id"])
            self.history.append(cleaned)

    def save_employees(self):
        write_json_file(self.employees_file, [e.to_dict() for e in self.employees])

    def save_history(self):
        write_json_file(self.history_file, self.history)

    def find_employee(self, employee_id):
        wanted = str(employee_id or "").strip().lower()
        for emp in self.employees:
            if emp.employee_id.lower() == wanted:
                return emp
        return None

    def add_employee(self, employee_id, name, job_role, employee_type, monthly_salary, hourly_rate):
        employee_id = validate_employee_id(employee_id)
        name = validate_text(name, "Employee name")
        job_role = validate_text(job_role, "Job role")
        if self.find_employee(employee_id) is not None:
            raise PayrollError("Employee ID '" + employee_id + "' already exists.")

        if employee_type == FULL_TIME:
            emp = FullTimeEmployee(employee_id, name, job_role, monthly_salary)
        elif employee_type == PART_TIME:
            emp = PartTimeEmployee(employee_id, name, job_role, hourly_rate)
        else:
            raise PayrollError("Please select a valid employee type.")

        self.employees.append(emp)
        try:
            self.save_employees()
        except PayrollError:
            self.employees.remove(emp)
            raise
        return emp

    def update_employee(self, employee_id, name, job_role, pay_value):
        emp = self.find_employee(employee_id)
        if emp is None:
            raise PayrollError("Employee not found.")
        old_name = emp.name
        old_role = emp.job_role
        old_pay = emp.get_pay_rate()

        new_name = validate_text(name, "Employee name")
        new_role = validate_text(job_role, "Job role")
        new_pay = validate_non_negative(pay_value, "Salary / hourly rate")

        emp.name = new_name
        emp.job_role = new_role
        emp.update_pay_rate(new_pay)
        try:
            self.save_employees()
        except PayrollError:
            emp.name = old_name
            emp.job_role = old_role
            emp.update_pay_rate(old_pay)
            raise

    def delete_employee(self, employee_id):
        emp = self.find_employee(employee_id)
        if emp is None:
            raise PayrollError("Employee not found.")
        idx = self.employees.index(emp)
        name = emp.name
        self.employees.pop(idx)
        try:
            self.save_employees()
        except PayrollError:
            self.employees.insert(idx, emp)
            raise
        return name

    def search_employees(self, query):
        q = str(query or "").strip().lower()
        if not q:
            raise PayrollError("Please enter an employee ID or name to search.")
        return [
            e for e in self.employees
            if q == e.employee_id.lower() or q in e.name.lower()
        ]

    def get_next_record_id(self):
        return max([r["record_id"] for r in self.history], default=0) + 1

    def find_active_record(self, employee_id, payroll_period):
        wanted_id = str(employee_id or "").strip().lower()
        wanted_period = str(payroll_period or "").strip()
        for r in self.history:
            if (
                r["employee_id"].lower() == wanted_id
                and r["payroll_period"] == wanted_period
                and r.get("status", "active") == "active"
            ):
                return r
        return None

    def calculate_payroll(self, employee_id, payroll_period, bonus, deductions, working_hours, allow_correction=False):
        emp = self.find_employee(employee_id)
        if emp is None:
            raise PayrollError("Employee not found. Please select a valid employee.")

        payroll_period = validate_period(payroll_period)
        bonus = validate_non_negative(blank_to_zero(bonus), "Bonus")
        deductions = validate_non_negative(blank_to_zero(deductions), "Deductions")

        existing = self.find_active_record(emp.employee_id, payroll_period)
        if existing is not None and not allow_correction:
            raise DuplicatePayrollError(
                "Payroll already exists for " + emp.employee_id + " in " + payroll_period + "."
            )

        hours = 0.0
        if emp.get_employee_type() == PART_TIME:
            hours = validate_non_negative(blank_to_zero(working_hours), "Working hours")

        gross_salary = emp.calculate_salary(bonus=bonus, working_hours=hours)
        net_salary = emp.calculate_net_salary(gross_salary, deductions)
        details = emp.get_pay_details(working_hours=hours)

        old_status = None
        corrects_id = None
        if existing is not None and allow_correction:
            old_status = existing.get("status", "active")
            existing["status"] = "superseded"
            corrects_id = existing["record_id"]

        record = {
            "record_id": self.get_next_record_id(),
            "employee_id": emp.employee_id,
            "employee_name": emp.name,
            "job_role": emp.job_role,
            "employee_type": emp.get_employee_type(),
            "payroll_period": payroll_period,
            "monthly_salary": details["monthly_salary"],
            "hourly_rate": details["hourly_rate"],
            "working_hours": details["working_hours"],
            "base_pay": details["base_pay"],
            "bonus": bonus,
            "gross_salary": gross_salary,
            "deductions": deductions,
            "net_salary": net_salary,
            "calculation_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "status": "active",
            "corrects_record_id": corrects_id,
            "payroll_status": "Draft",
            "approval_date": "",
        }
        self.history.append(record)
        try:
            self.save_history()
        except PayrollError:
            self.history.remove(record)
            if existing is not None and old_status is not None:
                existing["status"] = old_status
            raise
        return record

    def find_record(self, record_id):
        for r in self.history:
            if r["record_id"] == record_id:
                return r
        return None

    def generate_payslip(self, record_id):
        rec = self.find_record(record_id)
        if rec is None:
            raise PayrollError("Payroll record not found.")
        emp = self.find_employee(rec["employee_id"])
        return {
            "company_name": COMPANY_NAME,
            "record": rec,
            "employee": emp,
        }

    def get_history(self, employee_id=None):
        selected = [
            r for r in self.history
            if employee_id is None or r["employee_id"].lower() == str(employee_id).strip().lower()
        ]
        selected.reverse()
        return selected

    def get_statistics(self):
        full_time_count = sum(1 for e in self.employees if e.get_employee_type() == FULL_TIME)
        part_time_count = sum(1 for e in self.employees if e.get_employee_type() == PART_TIME)

        current_period = get_current_period()
        latest_net = {}
        for r in self.history:
            if r["payroll_period"] == current_period and r.get("status", "active") == "active":
                latest_net[r["employee_id"]] = r["net_salary"]

        total_net = round(sum(latest_net.values()), 2)
        return {
            "total_employees": len(self.employees),
            "full_time_count": full_time_count,
            "part_time_count": part_time_count,
            "monthly_payroll": total_net,
            "total_net_payroll": total_net,
            "payroll_label": "Total Net Payroll (Current Month)",
            "current_period": current_period,
            "total_records": len(self.history),
        }


# =====================================================================
# SECTION 7: USER MANAGER CLASS
# =====================================================================
class UserManager:
    def __init__(self, users_file):
        self.__users_file = users_file
        self.__users = []
        self.load_users()

    def load_users(self):
        self.__users = []
        used_usernames = set()
        super_admin_loaded = False
        for user in read_json_list(self.__users_file):
            if not (
                isinstance(user, dict)
                and isinstance(user.get("username"), str)
                and isinstance(user.get("password_hash"), str)
                and user.get("role") in ALL_ROLES
            ):
                print("WARNING: an invalid user record was skipped.")
                continue
            try:
                username = validate_username(user["username"])
            except PayrollError:
                print("WARNING: a user with an invalid username was skipped.")
                continue
            if username in used_usernames:
                print("WARNING: duplicate username skipped: " + username)
                continue
            if user["role"] == SUPER_ADMIN and super_admin_loaded:
                print("WARNING: duplicate Super Admin skipped: " + username)
                continue
            if "active" not in user:
                user["active"] = True
            elif not isinstance(user["active"], bool):
                user["active"] = False
            if not isinstance(user.get("employee_id"), str):
                user["employee_id"] = ""

            user["username"] = username
            used_usernames.add(username)
            if user["role"] == SUPER_ADMIN:
                super_admin_loaded = True
            self.__users.append(user)

    def save_users(self):
        write_json_file(self.__users_file, self.__users)

    def __find_stored_user(self, username):
        wanted = str(username or "").strip().lower()
        for user in self.__users:
            if user["username"] == wanted:
                return user
        return None

    def find_user(self, username):
        user = self.__find_stored_user(username)
        return dict(user) if user is not None else None

    def login_of(self, employee_id):
        wanted = str(employee_id or "").strip().lower()
        for user in self.__users:
            if str(user.get("employee_id", "")).strip().lower() == wanted:
                return {
                    "username": user["username"],
                    "role": user["role"],
                    "role_label": ROLE_LABELS.get(user["role"], user["role"]),
                    "active": user.get("active", True),
                }
        return None

    def disable_login(self, employee_id):
        wanted = str(employee_id or "").strip().lower()
        changed = False
        for user in self.__users:
            if str(user.get("employee_id", "")).strip().lower() == wanted and user.get("active", True):
                user["active"] = False
                changed = True
        if changed:
            self.save_users()

    def __get_manageable_user(self, actor, username):
        user = self.__find_stored_user(username)
        if user is None:
            raise PayrollError("Account not found.")
        if user["role"] == SUPER_ADMIN:
            raise PayrollError("The Super Admin account cannot be changed or deleted.")
        if user["username"] == actor.username:
            raise PayrollError("You cannot change your own account here.")
        if not actor.can_manage_role(user["role"]):
            raise PayrollError(
                "Your role (" + actor.role_label + ") cannot manage "
                + ROLE_LABELS[user["role"]] + " accounts."
            )
        return user

    def super_admin_exists(self):
        return any(u["role"] == SUPER_ADMIN for u in self.__users)

    def __add_user(self, username, password, role, employee_id=""):
        username = validate_username(username)
        password = validate_password(password)
        if self.__find_stored_user(username) is not None:
            raise PayrollError("Username '" + username + "' is already taken.")
        new_user = {
            "username": username,
            "password_hash": generate_password_hash(password),
            "role": role,
            "employee_id": str(employee_id or "").strip(),
            "active": True,
            "created_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        self.__users.append(new_user)
        try:
            self.save_users()
        except PayrollError:
            self.__users.remove(new_user)
            raise

    def create_super_admin(self, username, password):
        if self.super_admin_exists():
            raise PayrollError("A Super Admin account already exists.")
        self.__add_user(username, password, SUPER_ADMIN)

    def create_account(self, creator, username, password, role, employee_id=""):
        role = validate_role(role, creator.creatable_roles())
        self.__add_user(username, password, role, employee_id=employee_id)

    def create_employee_login(self, actor, username, password, employee_id):
        if not actor.can_manage_role(EMPLOYEE):
            raise PayrollError("You are not allowed to create employee logins.")
        if self.login_of(employee_id) is not None:
            raise PayrollError("This employee already has a login.")
        self.__add_user(username, password, EMPLOYEE, employee_id=employee_id)

    def change_role(self, actor, username, new_role):
        if not actor.has_permission("change_roles"):
            raise PayrollError("Only the Super Admin can change roles.")
        new_role = validate_role(new_role, SWITCHABLE_ROLES)
        user = self.__get_manageable_user(actor, username)
        if user["role"] not in SWITCHABLE_ROLES:
            raise PayrollError("This account's role is set through the employee record.")
        old_role = user["role"]
        user["role"] = new_role
        try:
            self.save_users()
        except PayrollError:
            user["role"] = old_role
            raise

    def set_active(self, actor, username, is_active):
        user = self.__get_manageable_user(actor, username)
        old_active = user["active"]
        user["active"] = bool(is_active)
        try:
            self.save_users()
        except PayrollError:
            user["active"] = old_active
            raise

    def reset_password(self, actor, username, new_password):
        new_password = validate_password(new_password)
        user = self.__get_manageable_user(actor, username)
        old_hash = user["password_hash"]
        user["password_hash"] = generate_password_hash(new_password)
        try:
            self.save_users()
        except PayrollError:
            user["password_hash"] = old_hash
            raise

    def delete_account(self, actor, username):
        user = self.__get_manageable_user(actor, username)
        self.__users.remove(user)
        try:
            self.save_users()
        except PayrollError:
            self.__users.append(user)
            raise

    def verify_login(self, username, password):
        user = self.find_user(username)
        if user is None:
            return None
        if check_password_hash(user["password_hash"], password):
            return user
        return None

    def get_accounts(self, actor):
        accounts = []
        for user in self.__users:
            if actor.can_manage_role(user["role"]):
                accounts.append({
                    "username": user["username"],
                    "role": user["role"],
                    "role_label": ROLE_LABELS[user["role"]],
                    "employee_id": user.get("employee_id", ""),
                    "active": user["active"],
                    "created_date": user.get("created_date", ""),
                })
        return accounts

    def count_by_role(self):
        counts = {r: 0 for r in ALL_ROLES}
        for user in self.__users:
            counts[user["role"]] += 1
        return counts


# =====================================================================
# SECTION 8: FLASK APP, SECURITY (roles, CSRF, login limits) AND ROUTES
# =====================================================================
app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR)
app.secret_key = get_secret_key()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=SESSION_HOURS)
if IS_VERCEL or os.environ.get("PAYEASE_HTTPS") == "1":
    app.config["SESSION_COOKIE_SECURE"] = True

payroll_system = PayrollSystem(EMPLOYEES_FILE, HISTORY_FILE)
user_manager = UserManager(USERS_FILE)
department_registry = DepartmentRegistry(DEPARTMENTS_FILE)
activity_logger = ActivityLogger(ACTIVITY_FILE)
org_manager = OrganizationManager(ATTENDANCE_FILE, LEAVES_FILE)

failed_logins = {}


def create_super_admin_from_env():
    """Vercel has no terminal, so the first Super Admin comes from env variables."""
    username = os.environ.get("PAYEASE_ADMIN_USERNAME")
    password = os.environ.get("PAYEASE_ADMIN_PASSWORD")
    if username and password and not user_manager.super_admin_exists():
        try:
            user_manager.create_super_admin(username, password)
        except PayrollError as err:
            print("Could not create Super Admin: " + str(err))


create_super_admin_from_env()


@app.before_request
def reload_data():
    """Vercel runs several server copies, so each request loads fresh data."""
    if not IS_VERCEL or request.endpoint == "static":
        return None
    payroll_system.load_employees()
    payroll_system.load_history()
    user_manager.load_users()
    department_registry.load_departments()
    activity_logger.load_logs()
    org_manager.load_all()
    return None


def sync_managers():
    """Keep department manager IDs in sync with employee profiles."""
    for dept in department_registry.departments:
        dept.manager_employee_id = ""
    for emp in payroll_system.employees:
        prof = read_profile(emp)
        mgr_id = str(prof.get("manager_employee_id", "")).strip()
        dept_id = str(prof.get("department_id", "")).strip()
        if mgr_id and dept_id:
            dept = department_registry.find_department(dept_id)
            if dept is not None and not dept.manager_employee_id:
                dept.manager_employee_id = mgr_id
    try:
        department_registry.save_departments()
    except PayrollError:
        pass


def get_current_user():
    username = session.get("username")
    if username is None:
        return None
    user = user_manager.find_user(username)
    if user is None or not user.get("active", True) or has_left(user):
        session.clear()
        return None
    return {
        "username": user["username"],
        "role": user["role"],
        "employee_id": user.get("employee_id", ""),
    }


def get_user_object():
    user = get_current_user()
    if user is None:
        return None
    return build_user(user)


def log_activity(action):
    user = get_current_user()
    if user is not None:
        activity_logger.log(user["username"], user["role"], action)


def login_check():
    if get_current_user() is None:
        flash("Please log in to continue.", "error")
        return redirect(url_for("login"))
    return None


def permission_check(permission):
    denied = login_check()
    if denied is not None:
        return denied
    user_obj = get_user_object()
    if not user_obj.has_permission(permission):
        flash(
            "Access denied. Your role (" + user_obj.role_label + ") is not allowed to do this.",
            "error",
        )
        return redirect(url_for("dashboard"))
    return None


def visible_employees(user_obj=None):
    if user_obj is None:
        user_obj = get_user_object()
    if user_obj is None:
        return []
    if user_obj.role in (SUPER_ADMIN, ADMIN, HR_MANAGER):
        return list(payroll_system.employees)
    if user_obj.role == DEPARTMENT_MANAGER:
        mgr_emp = payroll_system.find_employee(user_obj.employee_id)
        dept_id = read_profile(mgr_emp).get("department_id", "")
        return [
            e for e in payroll_system.employees
            if read_profile(e).get("department_id", "") == dept_id
        ]
    if user_obj.role == EMPLOYEE:
        emp = payroll_system.find_employee(user_obj.employee_id)
        return [emp] if emp is not None else []
    return []


def get_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


def get_login_key(username):
    return str(request.remote_addr) + "|" + str(username or "").strip().lower()


def get_lock_message(key):
    info = failed_logins.get(key)
    if info is None or info["locked_until"] is None:
        return None
    if datetime.now() >= info["locked_until"]:
        del failed_logins[key]
        return None
    seconds_left = int((info["locked_until"] - datetime.now()).total_seconds())
    minutes_left = seconds_left // 60 + 1
    return "Too many failed attempts. Please try again in about " + str(minutes_left) + " minute(s)."


def record_failed_login(key):
    info = failed_logins.get(key)
    if info is None:
        info = {"count": 0, "locked_until": None}
        failed_logins[key] = info
    info["count"] += 1
    if info["count"] >= MAX_LOGIN_ATTEMPTS:
        info["locked_until"] = datetime.now() + timedelta(minutes=LOCKOUT_MINUTES)


@app.before_request
def check_csrf_token():
    if request.method != "POST":
        return None
    sent_token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
    saved_token = session.get("csrf_token", "")
    if not saved_token or not secrets.compare_digest(
        str(sent_token).encode("utf-8"), str(saved_token).encode("utf-8")
    ):
        flash("Security check failed (invalid or expired form). Please try again.", "error")
        return redirect(request.referrer or url_for("dashboard"))
    return None


@app.context_processor
def add_user_info_to_templates():
    user = get_current_user()
    user_obj = get_user_object()
    is_super_admin = user is not None and user["role"] == SUPER_ADMIN
    can = {
        perm: (user_obj is not None and user_obj.has_permission(perm))
        for perm in PERMISSIONS
    }
    return {
        "current_user": user,
        "is_super_admin": is_super_admin,
        "role_label": user_obj.role_label if user_obj else "",
        "can": can,
        "csrf_token": get_csrf_token(),
        "company_name": COMPANY_NAME,
    }


@app.after_request
def stop_page_caching(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    if get_current_user() is not None:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        key = get_login_key(username)
        lock_message = get_lock_message(key)

        if not username or not password:
            flash("Please enter both username and password.", "error")
        elif lock_message is not None:
            flash(lock_message, "error")
        else:
            user = user_manager.verify_login(username, password)
            if user is None:
                record_failed_login(key)
                flash("Incorrect username or password.", "error")
            elif not user.get("active", True) or has_left(user):
                flash("This account is inactive. Please contact an administrator.", "error")
            else:
                failed_logins.pop(key, None)
                session.clear()
                session.permanent = True
                session["username"] = user["username"]
                activity_logger.log(user["username"], user["role"], "Logged in")
                flash("Welcome, " + user["username"] + "!", "success")
                return redirect(url_for("dashboard"))

    setup_needed = not user_manager.super_admin_exists()
    setup_message = ""
    if setup_needed:
        setup_message = (
            "No Super Admin account exists yet. Stop the app, run "
            "'python main.py setup' in the terminal, and start the app again."
        )
    return render_template(
        TEMPLATES["login"],
        setup_needed=setup_needed,
        setup_message=setup_message,
    )


@app.route("/logout", methods=["POST"])
def logout():
    log_activity("Logged out")
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/")
def dashboard():
    denied = permission_check("view_dashboard")
    if denied is not None:
        return denied

    user = get_current_user()
    stats = payroll_system.get_statistics()
    recent_records = payroll_system.get_history()[:5]
    show_payroll = user["role"] in PERMISSIONS.get("view_history", [])
    if not show_payroll:
        stats["total_net_payroll"] = None
        stats["monthly_payroll"] = None
        stats["total_records"] = None
        recent_records = []

    counts = user_manager.count_by_role()
    account_count = counts[ADMIN] + counts[HR_MANAGER] if user["role"] == SUPER_ADMIN else 0

    return render_template(
        TEMPLATES["dashboard"],
        stats=stats,
        recent_records=recent_records,
        show_payroll=show_payroll,
        account_count=account_count,
        admin_count=account_count,
        role_counts=counts,
        scoped_employees=visible_employees(),
    )


@app.route("/my_profile")
def my_profile():
    denied = login_check()
    if denied is not None:
        return denied
    user = get_current_user()
    emp = payroll_system.find_employee(user.get("employee_id", ""))
    emp_records = payroll_system.get_history(emp.employee_id) if emp else []
    emp_attendance = [r for r in org_manager.attendance if emp and r.get("employee_id") == emp.employee_id]
    emp_leaves = [l for l in org_manager.leaves if emp and l.get("employee_id") == emp.employee_id]
    return render_template(
        TEMPLATES["profile"],
        employee=emp,
        profile=read_profile(emp),
        department=department_registry.find_department(read_profile(emp).get("department_id", "")),
        records=emp_records,
        attendance_records=list(reversed(emp_attendance)),
        leave_records=list(reversed(emp_leaves)),
    )


@app.route("/employees")
def view_employees():
    denied = permission_check("view_employees")
    if denied is not None:
        return denied
    return render_template(TEMPLATES["employees"], employees=visible_employees())


@app.route("/employee_details/<employee_id>")
def employee_details(employee_id):
    denied = permission_check("view_employees")
    if denied is not None:
        return denied
    emp = payroll_system.find_employee(employee_id)
    if emp is None or emp not in visible_employees():
        flash("Employee not found.", "error")
        return redirect(url_for("view_employees"))

    records = payroll_system.get_history(emp.employee_id) if get_current_user()["role"] in PERMISSIONS.get("view_history", []) else []
    dept = department_registry.find_department(read_profile(emp).get("department_id", ""))
    return render_template(
        TEMPLATES["employee_details"],
        employee=emp,
        records=records,
        login=user_manager.login_of(emp.employee_id),
        department=dept,
    )


@app.route("/employee_details/<employee_id>/login", methods=["POST"])
def create_employee_login(employee_id):
    denied = permission_check("manage_users")
    if denied is not None:
        return denied
    emp = payroll_system.find_employee(employee_id)
    if emp is None:
        flash("Employee not found.", "error")
        return redirect(url_for("view_employees"))
    try:
        user_manager.create_employee_login(
            get_user_object(),
            request.form.get("username"),
            request.form.get("password"),
            emp.employee_id,
        )
        log_activity("Created login for employee " + emp.employee_id)
        flash("Employee login created.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("employee_details", employee_id=emp.employee_id))


@app.route("/add_employee", methods=["GET", "POST"])
def add_employee():
    denied = permission_check("add_employee")
    if denied is not None:
        return denied

    if request.method == "POST":
        try:
            profile = read_profile(request.form, dict(EMPTY_PROFILE), strict=True)
            new_emp = payroll_system.add_employee(
                request.form.get("employee_id"),
                request.form.get("name"),
                request.form.get("job_role"),
                request.form.get("employee_type"),
                request.form.get("monthly_salary"),
                request.form.get("hourly_rate"),
            )
            new_emp.profile.update(profile)
            payroll_system.save_employees()
            sync_managers()
            log_activity("Added employee " + new_emp.employee_id)
            flash("Employee added successfully.", "success")
            return redirect(url_for("view_employees"))
        except PayrollError as err:
            flash(str(err), "error")
        return render_template(
            TEMPLATES["add_employee"],
            form=request.form,
            departments=department_registry.departments,
            statuses=EMPLOYMENT_STATUSES,
        )

    return render_template(
        TEMPLATES["add_employee"],
        form={},
        departments=department_registry.departments,
        statuses=EMPLOYMENT_STATUSES,
    )


@app.route("/edit_employee/<employee_id>", methods=["GET", "POST"])
def edit_employee(employee_id):
    denied = permission_check("edit_employee")
    if denied is not None:
        return denied

    emp = payroll_system.find_employee(employee_id)
    if emp is None:
        flash("Employee not found.", "error")
        return redirect(url_for("view_employees"))

    if request.method == "POST":
        try:
            pay_value = (
                request.form.get("monthly_salary")
                if emp.get_employee_type() == FULL_TIME
                else request.form.get("hourly_rate")
            )
            if (pay_value is None or str(pay_value).strip() == "") and get_current_user()["role"] not in PERMISSIONS.get("view_salary", []):
                pay_value = emp.get_pay_rate()

            profile = read_profile(request.form, emp.profile, strict=True)
            payroll_system.update_employee(
                employee_id,
                request.form.get("name"),
                request.form.get("job_role"),
                pay_value,
            )
            emp.profile.update(profile)
            payroll_system.save_employees()
            sync_managers()
            log_activity("Updated employee " + employee_id)
            flash("Employee updated successfully.", "success")
            return redirect(url_for("view_employees"))
        except PayrollError as err:
            flash(str(err), "error")

    return render_template(
        TEMPLATES["edit_employee"],
        employee=emp,
        departments=department_registry.departments,
        statuses=EMPLOYMENT_STATUSES,
    )


@app.route("/delete_employee/<employee_id>", methods=["POST"])
def delete_employee(employee_id):
    denied = permission_check("delete_employee")
    if denied is not None:
        return denied
    try:
        name = payroll_system.delete_employee(employee_id)
        user_manager.disable_login(employee_id)
        sync_managers()
        log_activity("Deleted employee " + employee_id)
        flash("Employee '" + name + "' deleted. Salary history was kept.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("view_employees"))


@app.route("/search")
def search():
    denied = permission_check("search_employees")
    if denied is not None:
        return denied

    query = request.args.get("query")
    results = None
    if query is not None:
        try:
            allowed = set(visible_employees())
            results = [e for e in payroll_system.search_employees(query) if e in allowed]
            if not results:
                flash("No matching employee found.", "error")
        except PayrollError as err:
            flash(str(err), "error")
    return render_template(TEMPLATES["search"], query=query or "", results=results)


@app.route("/payroll", methods=["GET", "POST"])
def payroll():
    denied = permission_check("calculate_payroll")
    if denied is not None:
        return denied

    result = None
    existing_record = None
    selected_id = request.args.get("employee_id", "")

    if request.method == "POST":
        selected_id = request.form.get("employee_id", "").strip()
        try:
            result = payroll_system.calculate_payroll(
                selected_id,
                request.form.get("payroll_period"),
                request.form.get("bonus"),
                request.form.get("deductions"),
                request.form.get("working_hours"),
                allow_correction=False,
            )
            log_activity("Calculated payroll #" + str(result["record_id"]) + " for " + result["employee_id"])
            flash("Salary calculated and saved to history.", "success")
        except DuplicatePayrollError as err:
            flash(str(err), "error")
            existing_record = payroll_system.find_active_record(selected_id, request.form.get("payroll_period", ""))
        except PayrollError as err:
            flash(str(err), "error")

    return render_template(
        TEMPLATES["payroll"],
        employees=payroll_system.employees,
        result=result,
        existing_record=existing_record,
        selected_id=selected_id,
        current_period=get_current_period(),
        form=request.form if request.method == "POST" else {},
    )


@app.route("/payroll/correct", methods=["POST"])
def correct_payroll():
    denied = permission_check("calculate_payroll")
    if denied is not None:
        return denied
    selected_id = request.form.get("employee_id", "").strip()
    try:
        result = payroll_system.calculate_payroll(
            selected_id,
            request.form.get("payroll_period"),
            request.form.get("bonus"),
            request.form.get("deductions"),
            request.form.get("working_hours"),
            allow_correction=True,
        )
        log_activity("Corrected payroll #" + str(result["record_id"]) + " for " + result["employee_id"])
        flash("Payroll corrected. Previous record marked as superseded.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("history"))


@app.route("/payroll/<int:record_id>/status", methods=["POST"])
def update_payroll_status(record_id):
    denied = permission_check("approve_payroll")
    if denied is not None:
        return denied
    new_status = request.form.get("status", "Approved")
    try:
        validate_choice(new_status, PAYROLL_STATUSES, "Payroll status")
        rec = payroll_system.find_record(record_id)
        if rec is None:
            raise PayrollError("Payroll record not found.")
        rec["payroll_status"] = new_status
        rec["approval_date"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        payroll_system.save_history()
        log_activity("Set payroll #" + str(record_id) + " to " + new_status)
        flash("Payroll status updated to " + new_status + ".", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("history"))


@app.route("/payslip/<record_id>")
def payslip(record_id):
    denied = permission_check("generate_payslip")
    if denied is not None:
        return denied
    try:
        number = int(record_id)
    except ValueError:
        flash("Invalid payroll record.", "error")
        return redirect(url_for("history"))
    try:
        data = payroll_system.generate_payslip(number)
    except PayrollError as err:
        flash(str(err), "error")
        return redirect(url_for("history"))
    return render_template(
        TEMPLATES["payslip"],
        payslip=data,
        record=data["record"],
        employee=data["employee"],
        company_name=COMPANY_NAME,
    )


@app.route("/history")
def history():
    denied = permission_check("view_history")
    if denied is not None:
        return denied
    emp_id = request.args.get("employee_id")
    if emp_id is not None and emp_id.strip() == "":
        emp_id = None
    records = payroll_system.get_history(emp_id)
    return render_template(
        TEMPLATES["history"],
        records=records,
        employee_id=emp_id or "",
        statuses=PAYROLL_STATUSES,
    )


@app.route("/attendance", methods=["GET", "POST"])
def attendance_page():
    denied = login_check()
    if denied is not None:
        return denied
    user_obj = get_user_object()

    if request.method == "POST":
        if not (user_obj.has_permission("submit_attendance") or user_obj.has_permission("verify_attendance")):
            flash("You are not allowed to update attendance.", "error")
            return redirect(url_for("attendance_page"))
        try:
            emp = payroll_system.find_employee(request.form.get("employee_id"))
            if emp is None:
                raise PayrollError("Employee not found.")
            if user_obj.role == DEPARTMENT_MANAGER and emp not in visible_employees(user_obj):
                raise PayrollError("You can only submit attendance for your own department.")
            rec = org_manager.submit_attendance(
                emp,
                request.form.get("date"),
                request.form.get("check_in"),
                request.form.get("check_out"),
                request.form.get("working_hours"),
                request.form.get("status"),
            )
            log_activity("Submitted attendance #" + str(rec["record_id"]) + " for " + emp.employee_id)
            flash("Attendance record saved.", "success")
            return redirect(url_for("attendance_page"))
        except PayrollError as err:
            flash(str(err), "error")

    allowed_ids = {e.employee_id for e in visible_employees(user_obj)}
    if user_obj.role == EMPLOYEE:
        records = [r for r in org_manager.attendance if r.get("employee_id") == user_obj.employee_id]
    else:
        records = [r for r in org_manager.attendance if r.get("employee_id") in allowed_ids]

    return render_template(
        TEMPLATES["attendance"],
        records=list(reversed(records)),
        employees=visible_employees(user_obj),
        statuses=ATTENDANCE_STATUSES,
    )


@app.route("/attendance/<int:record_id>/verify", methods=["POST"])
def verify_attendance_route(record_id):
    denied = permission_check("verify_attendance")
    if denied is not None:
        return denied
    try:
        rec = org_manager.verify_attendance(record_id)
        log_activity("Verified attendance #" + str(rec["record_id"]))
        flash("Attendance verified.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("attendance_page"))


@app.route("/leaves", methods=["GET", "POST"])
def leaves_page():
    denied = login_check()
    if denied is not None:
        return denied
    user_obj = get_user_object()

    if request.method == "POST":
        if not user_obj.has_permission("submit_leave"):
            flash("You are not allowed to submit leave requests.", "error")
            return redirect(url_for("leaves_page"))
        try:
            emp = payroll_system.find_employee(user_obj.employee_id) or payroll_system.find_employee(request.form.get("employee_id"))
            if emp is None:
                raise PayrollError("No employee profile linked to your account.")
            req = org_manager.submit_leave(
                emp,
                request.form.get("leave_type"),
                request.form.get("start_date"),
                request.form.get("end_date"),
                request.form.get("reason"),
            )
            log_activity("Submitted leave request #" + str(req["leave_id"]))
            flash("Leave request submitted.", "success")
            return redirect(url_for("leaves_page"))
        except PayrollError as err:
            flash(str(err), "error")

    if user_obj.role == EMPLOYEE:
        visible_leaves = [l for l in org_manager.leaves if l.get("employee_id") == user_obj.employee_id]
    else:
        allowed_ids = {e.employee_id for e in visible_employees(user_obj)}
        visible_leaves = [l for l in org_manager.leaves if l.get("employee_id") in allowed_ids]

    return render_template(
        TEMPLATES["leaves"],
        leaves=list(reversed(visible_leaves)),
        employees=visible_employees(user_obj),
    )


@app.route("/leaves/<int:leave_id>/decide", methods=["POST"])
def decide_leave_route(leave_id):
    denied = login_check()
    if denied is not None:
        return denied
    user_obj = get_user_object()
    if not (user_obj.has_permission("decide_leaves") or user_obj.has_permission("review_leaves")):
        flash("Access denied.", "error")
        return redirect(url_for("leaves_page"))
    try:
        target = next((l for l in org_manager.leaves if l.get("leave_id") == leave_id), None)
        emp = payroll_system.find_employee(target.get("employee_id")) if target else None
        if user_obj.role == DEPARTMENT_MANAGER and emp not in visible_employees(user_obj):
            raise PayrollError("You can only review leave for your own department.")
        org_manager.decide_leave(leave_id, request.form.get("decision"), user_obj.username, emp)
        if emp is not None:
            payroll_system.save_employees()
        log_activity("Reviewed leave #" + str(leave_id) + " -> " + str(request.form.get("decision")))
        flash("Leave request updated.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("leaves_page"))


@app.route("/departments", methods=["GET", "POST"])
def departments():
    denied = permission_check("view_departments")
    if denied is not None:
        return denied

    if request.method == "POST":
        denied = permission_check("manage_departments")
        if denied is not None:
            return denied
        try:
            dept = department_registry.add_department(request.form.get("name"))
            log_activity("Created department " + dept.department_id + " (" + dept.name + ")")
            flash("Department created.", "success")
            return redirect(url_for("departments"))
        except PayrollError as err:
            flash(str(err), "error")

    return render_template(
        TEMPLATES["departments"],
        departments=department_registry.departments,
        form=request.form,
    )


@app.route("/departments/<department_id>/edit", methods=["GET", "POST"])
def edit_department(department_id):
    denied = permission_check("manage_departments")
    if denied is not None:
        return denied

    dept = department_registry.find_department(department_id)
    if dept is None:
        flash("Department not found.", "error")
        return redirect(url_for("departments"))

    if request.method == "POST":
        try:
            department_registry.update_department(
                department_id,
                request.form.get("name"),
                request.form.get("status"),
            )
            log_activity("Updated department " + dept.department_id)
            flash("Department updated.", "success")
            return redirect(url_for("departments"))
        except PayrollError as err:
            flash(str(err), "error")

    return render_template(
        TEMPLATES["edit_department"],
        department=dept,
        statuses=DEPARTMENT_STATUSES,
    )


@app.route("/activity")
def activity_logs():
    denied = permission_check("view_activity_logs")
    if denied is not None:
        return denied
    return render_template(
        TEMPLATES["activity"],
        logs=activity_logger.get_recent(200),
        role_labels=ROLE_LABELS,
    )


@app.route("/users", methods=["GET", "POST"])
def user_management():
    denied = permission_check("manage_users")
    if denied is not None:
        return denied
    actor = get_user_object()

    if request.method == "POST":
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password")
        try:
            if confirm is not None and confirm != password:
                raise PayrollError("Passwords do not match.")
            user_manager.create_account(
                actor,
                request.form.get("username"),
                password,
                request.form.get("role"),
                employee_id=request.form.get("employee_id", ""),
            )
            log_activity("Created account " + str(request.form.get("username", "")).strip().lower())
            flash("Account created.", "success")
            return redirect(url_for("user_management"))
        except PayrollError as err:
            flash(str(err), "error")

    roles = [{"value": r, "label": ROLE_LABELS[r]} for r in actor.creatable_roles()]
    switchable = [{"value": r, "label": ROLE_LABELS[r]} for r in SWITCHABLE_ROLES]
    accounts = user_manager.get_accounts(actor)
    return render_template(
        TEMPLATES["users"],
        accounts=accounts,
        admins=accounts,
        roles=roles,
        switchable=switchable,
        employees=payroll_system.employees,
        form=request.form,
    )


@app.route("/admins")
def admins_redirect():
    denied = permission_check("manage_users")
    if denied is not None:
        return denied
    return redirect(url_for("user_management"))


@app.route("/users/<username>/role", methods=["POST"])
def change_user_role(username):
    denied = permission_check("manage_users")
    if denied is not None:
        return denied
    try:
        user_manager.change_role(get_user_object(), username, request.form.get("role"))
        log_activity("Changed role of " + username + " to " + str(request.form.get("role", "")))
        flash("Role updated.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("user_management"))


@app.route("/users/<username>/deactivate", methods=["POST"])
def deactivate_user(username):
    denied = permission_check("manage_users")
    if denied is not None:
        return denied
    try:
        user_manager.set_active(get_user_object(), username, False)
        log_activity("Deactivated account " + username)
        flash("Account deactivated.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("user_management"))


@app.route("/users/<username>/activate", methods=["POST"])
def activate_user(username):
    denied = permission_check("manage_users")
    if denied is not None:
        return denied
    try:
        user_manager.set_active(get_user_object(), username, True)
        log_activity("Activated account " + username)
        flash("Account activated.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("user_management"))


@app.route("/users/<username>/password", methods=["POST"])
def reset_user_password(username):
    denied = permission_check("manage_users")
    if denied is not None:
        return denied
    new_password = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password")
    try:
        if confirm is not None and confirm != new_password:
            raise PayrollError("Passwords do not match.")
        user_manager.reset_password(get_user_object(), username, new_password)
        log_activity("Reset password for " + username)
        flash("Password updated.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("user_management"))


@app.route("/users/<username>/delete", methods=["POST"])
def delete_user(username):
    denied = permission_check("manage_users")
    if denied is not None:
        return denied
    try:
        user_manager.delete_account(get_user_object(), username)
        log_activity("Deleted account " + username)
        flash("Account deleted.", "success")
    except PayrollError as err:
        flash(str(err), "error")
    return redirect(url_for("user_management"))


# =====================================================================
# SECTION 9: FIRST-RUN SETUP AND PROGRAM START
# =====================================================================
def run_first_time_setup():
    if user_manager.super_admin_exists():
        print("A Super Admin account already exists.")
        return True

    print("\n=== PayEase First-Run Setup: Create Super Admin ===")
    try:
        username = input("Super Admin username: ")
        password = getpass.getpass("Password (minimum 8 characters): ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Passwords do not match. Setup cancelled.")
            return False
        user_manager.create_super_admin(username, password)
    except PayrollError as err:
        print("Setup failed: " + str(err))
        return False
    except (KeyboardInterrupt, EOFError):
        print("\nSetup cancelled.")
        return False

    print("Super Admin account created. You can now run the app.")
    return True


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "setup":
        run_first_time_setup()
    else:
        if not user_manager.super_admin_exists():
            print("No Super Admin account found.")
            if not run_first_time_setup():
                print("Run 'python main.py setup' first to create a Super Admin.")
                sys.exit(1)
        app.run(host="127.0.0.1", port=5000, debug=False)