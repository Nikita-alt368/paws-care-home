"""
=============================================================================
PET ADOPTION SHELTER MANAGEMENT SYSTEM ("PAWS • CARE • HOME")
Module: database.py
Description: Thread-safe SQLite3 database layer with foreign key enforcement,
             secure password hashing, role-based access control (RBAC),
             unique ID generation, validation, and all CRUD operations.
Authors: Nikita Bhutia (R56454) & Jatin Sharma (R55730)
Submitted to: Atul Sir
=============================================================================
"""

import hashlib
import hmac
import io
import os
import re
import secrets
import sqlite3
from datetime import datetime

# Optional Pillow optimization for uploaded pet photos (bundled with Streamlit)
try:
    from PIL import Image, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB upload limit
ALLOWED_PHOTO_MIMES = ("image/jpeg", "image/png", "image/webp", "image/jpg")

# Maps pet type (species) to a short prefix for Special Pet IDs
SPECIES_ID_PREFIXES = {
    "dog": "DOG",
    "cat": "CAT",
    "rabbit": "RAB",
    "bird": "BRD",
    "hamster": "HAM",
    "turtle": "TUR",
    "fish": "FSH",
}

# Portable path: works on Windows, macOS, Linux, and web cloud hosts
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "shelter.db")

# Default administrator credentials seeded only when no admin account exists
DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = os.environ.get("SHELTER_ADMIN_PASSWORD", "admin123")
DEFAULT_ADMIN_NAME = "Shelter Administrator"
DEFAULT_ADMIN_PHONE = "9999999999"
DEFAULT_ADMIN_EMAIL = "admin@pawscarehome.org"

# Demo user password used when loading sample demo data
DEMO_USER_USERNAME = "aarav"
DEMO_USER_PASSWORD = "user123"


# =============================================================================
# 1. PASSWORD SECURITY HELPERS (100% PURE PYTHON STDLIB)
# =============================================================================

def hash_password(password):
    """
    Hashes a plain-text password using PBKDF2-HMAC-SHA256 with a random salt.
    Stored format: '<salt_hex>$<hash_hex>'
    """
    salt = secrets.token_hex(16)
    derived_key = hashlib.pbkdf2_hmac(
        "sha256",
        str(password).encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    )
    return f"{salt}${derived_key.hex()}"


def verify_password(password, stored_hash):
    """
    Verifies a plain-text password against a stored '<salt>$<hash>' value
    using constant-time comparison to avoid timing attacks.
    """
    if not stored_hash or "$" not in stored_hash:
        return False
    salt, expected_hex = stored_hash.split("$", 1)
    derived_key = hashlib.pbkdf2_hmac(
        "sha256",
        str(password).encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    )
    return hmac.compare_digest(derived_key.hex(), expected_hex)


# =============================================================================
# 2. DATABASE CONNECTION & INITIALIZATION
# =============================================================================

def get_connection():
    """
    Opens a SQLite connection configured for concurrent web access:
      - timeout=10.0 waits cleanly instead of failing on brief write locks
      - PRAGMA foreign_keys = ON enforces referential integrity
      - WAL journal mode improves simultaneous web read/write performance
    """
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
    except sqlite3.Error:
        # Gracefully continue if the host filesystem does not support WAL
        pass
    return conn


def _next_id(cursor, prefix, table_name, column_name):
    """
    Internal helper that generates the next sequential ID using an existing
    database cursor (safe inside multi-step transactions).
    """
    cursor.execute(f"SELECT {column_name} FROM {table_name}")
    rows = cursor.fetchall()

    max_number = 1000
    pattern = re.compile(rf"^{prefix}-(\d+)$")
    for row in rows:
        match = pattern.match(str(row[0]).strip())
        if match:
            num = int(match.group(1))
            if num > max_number:
                max_number = num

    return f"{prefix}-{max_number + 1}"


def generate_unique_id(prefix, table_name, column_name):
    """
    Generates the next sequential unique ID for a given table:
      PET -> PET-1001, ADP -> ADP-1001, REQ -> REQ-1001, USR -> USR-1001
    """
    conn = get_connection()
    try:
        return _next_id(conn.cursor(), prefix, table_name, column_name)
    finally:
        conn.close()


def init_db():
    """
    Safely creates required tables if they do not already exist and seeds
    a default Admin account on first run without altering existing records.
    """
    conn = get_connection()
    cursor = conn.cursor()

    # Table 1: PET
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS PET (
            pet_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            species TEXT NOT NULL,
            breed TEXT NOT NULL,
            age INTEGER NOT NULL,
            age_months INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'Available'
                CHECK(status IN ('Available', 'Adopted')),
            photo_data BLOB,
            photo_mime TEXT,
            created_at TEXT NOT NULL
        );
    """)

    # Safe migration for existing PET tables created before photo / age_months support
    pet_cols = {row[1] for row in cursor.execute("PRAGMA table_info(PET)").fetchall()}
    if "photo_data" not in pet_cols:
        cursor.execute("ALTER TABLE PET ADD COLUMN photo_data BLOB;")
    if "photo_mime" not in pet_cols:
        cursor.execute("ALTER TABLE PET ADD COLUMN photo_mime TEXT;")
    if "age_months" not in pet_cols:
        cursor.execute("ALTER TABLE PET ADD COLUMN age_months INTEGER NOT NULL DEFAULT 0;")

    # Table 5: SETTINGS (tracks secret password sync & UI overrides)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS SETTINGS (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
    """)

    # Table 2: ADOPTER
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ADOPTER (
            adopter_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
    """)

    # Table 3: REQUEST
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS REQUEST (
            request_id TEXT PRIMARY KEY,
            pet_id TEXT NOT NULL,
            adopter_id TEXT NOT NULL,
            request_status TEXT NOT NULL DEFAULT 'Pending'
                CHECK(request_status IN ('Pending', 'Approved', 'Rejected')),
            created_at TEXT NOT NULL,
            FOREIGN KEY (pet_id) REFERENCES PET(pet_id) ON DELETE CASCADE,
            FOREIGN KEY (adopter_id) REFERENCES ADOPTER(adopter_id) ON DELETE CASCADE
        );
    """)

    # Table 4: USERS (Authentication & Role-Based Access Control)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS USERS (
            user_id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'user')),
            adopter_id TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (adopter_id) REFERENCES ADOPTER(adopter_id) ON DELETE SET NULL
        );
    """)

    # Seed default Admin account only if no admin exists yet
    cursor.execute("SELECT COUNT(*) FROM USERS WHERE role = 'admin'")
    if cursor.fetchone()[0] == 0:
        admin_id = _next_id(cursor, "USR", "USERS", "user_id")
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            INSERT INTO USERS (
                user_id, username, full_name, email, phone,
                password_hash, role, adopter_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'admin', NULL, ?)
        """, (
            admin_id,
            DEFAULT_ADMIN_USERNAME,
            DEFAULT_ADMIN_NAME,
            DEFAULT_ADMIN_EMAIL,
            DEFAULT_ADMIN_PHONE,
            hash_password(DEFAULT_ADMIN_PASSWORD),
            now,
        ))

    conn.commit()
    conn.close()


def _get_setting(cursor, key, default=None):
    cursor.execute("SELECT value FROM SETTINGS WHERE key = ?", (key,))
    row = cursor.fetchone()
    return row[0] if row else default


def _set_setting(cursor, key, value):
    cursor.execute("""
        INSERT INTO SETTINGS (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
    """, (key, str(value)))


def set_admin_password(new_password, from_secret=False):
    """
    Ensures the default admin account uses the configured secret password.
    When from_secret=True, the secret is applied ONLY if it is a new secret
    value (different from the last synced secret), so password changes made
    inside the Admin Portal are NOT overwritten on subsequent reruns.
    """
    if not new_password or len(str(new_password)) < 6:
        return False
    conn = get_connection()
    cursor = conn.cursor()
    try:
        secret_digest = hashlib.sha256(str(new_password).encode("utf-8")).hexdigest()
        if from_secret:
            last_digest = _get_setting(cursor, "last_secret_sha256")
            if last_digest == secret_digest:
                return True  # Secret has not changed; keep any UI password update intact

        cursor.execute(
            "SELECT user_id, password_hash FROM USERS WHERE role = 'admin' "
            "ORDER BY created_at ASC, user_id ASC LIMIT 1"
        )
        row = cursor.fetchone()
        if row and not verify_password(new_password, row["password_hash"]):
            cursor.execute(
                "UPDATE USERS SET password_hash = ? WHERE user_id = ?",
                (hash_password(new_password), row["user_id"]),
            )
        if from_secret:
            _set_setting(cursor, "last_secret_sha256", secret_digest)
        conn.commit()
        return True
    finally:
        conn.close()


def is_admin_using_default_password():
    """Returns True if any admin account still uses the default 'admin123' password."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT password_hash FROM USERS WHERE role = 'admin'")
        rows = cursor.fetchall()
        return any(verify_password("admin123", r["password_hash"]) for r in rows)
    finally:
        conn.close()


def update_admin_account(user_id, new_username, new_full_name, new_phone, new_email, actor_role="admin"):
    """Admin-only: updates an admin account's username, full name, phone, and email."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return False, err, None

    ok, val_err = validate_username(new_username)
    if not ok:
        return False, val_err, None

    ok, val_err = validate_adopter_inputs(new_full_name, new_phone, new_email)
    if not ok:
        return False, val_err, None

    clean_username = new_username.strip().lower()
    clean_name = new_full_name.strip()
    clean_phone = re.sub(r"[\s\-\(\)\+]", "", str(new_phone))
    clean_email = new_email.strip().lower()

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT user_id, role FROM USERS WHERE user_id = ?",
            (user_id,),
        )
        target = cursor.fetchone()
        if not target or target["role"] != "admin":
            return False, "Admin account not found.", None

        cursor.execute(
            "SELECT 1 FROM USERS WHERE username = ? AND user_id != ?",
            (clean_username, user_id),
        )
        if cursor.fetchone():
            return False, f"Username '{clean_username}' is already taken. Choose another.", None

        cursor.execute("""
            UPDATE USERS
            SET username = ?, full_name = ?, phone = ?, email = ?
            WHERE user_id = ?
        """, (clean_username, clean_name, clean_phone, clean_email, user_id))
        conn.commit()

        cursor.execute("SELECT * FROM USERS WHERE user_id = ?", (user_id,))
        updated = _sanitize_user_row(cursor.fetchone())
        return True, f"Admin account updated! Your login username is now '@{clean_username}'.", updated
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error updating admin account: {e}", None
    finally:
        conn.close()


def create_admin_account(
    username, full_name, phone, email, password, confirm_password, actor_role="admin"
):
    """Admin-only: creates an additional Administrator account."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return False, err, None

    ok, val_err = validate_username(username)
    if not ok:
        return False, val_err, None

    ok, val_err = validate_adopter_inputs(full_name, phone, email)
    if not ok:
        return False, val_err, None

    ok, val_err = validate_password(password)
    if not ok:
        return False, val_err, None

    if password != confirm_password:
        return False, "Passwords do not match. Please re-enter them carefully.", None

    clean_username = username.strip().lower()
    clean_name = full_name.strip()
    clean_phone = re.sub(r"[\s\-\(\)\+]", "", str(phone))
    clean_email = email.strip().lower()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT 1 FROM USERS WHERE username = ?", (clean_username,))
        if cursor.fetchone():
            return False, f"Username '{clean_username}' is already taken. Choose another.", None

        admin_id = _next_id(cursor, "USR", "USERS", "user_id")
        cursor.execute("""
            INSERT INTO USERS (
                user_id, username, full_name, email, phone,
                password_hash, role, adopter_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'admin', NULL, ?)
        """, (
            admin_id,
            clean_username,
            clean_name,
            clean_email,
            clean_phone,
            hash_password(password),
            now,
        ))
        conn.commit()
        cursor.execute("SELECT * FROM USERS WHERE user_id = ?", (admin_id,))
        return (
            True,
            f"New Admin account created for '{clean_name}' with username '@{clean_username}'!",
            _sanitize_user_row(cursor.fetchone()),
        )
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error creating admin account: {e}", None
    finally:
        conn.close()


def get_all_admins(actor_role="admin"):
    """Admin-only: returns all Administrator accounts (without password hashes)."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return []

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT user_id, username, full_name, email, phone, role, created_at
        FROM USERS
        WHERE role = 'admin'
        ORDER BY created_at ASC, user_id ASC
    """)
    admins = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return admins


def delete_admin_account(target_user_id, actor_user_id, actor_role="admin"):
    """
    Admin-only: removes another Admin account.
    Safety checks: cannot delete yourself or the last remaining Admin.
    """
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return False, err

    if target_user_id == actor_user_id:
        return False, "You cannot remove the Admin account you are currently signed in with."

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM USERS WHERE role = 'admin'")
        if cursor.fetchone()[0] <= 1:
            return False, "Cannot remove the last remaining Admin account."

        cursor.execute(
            "SELECT username, role FROM USERS WHERE user_id = ?",
            (target_user_id,),
        )
        target = cursor.fetchone()
        if not target or target["role"] != "admin":
            return False, "Admin account not found."

        cursor.execute("DELETE FROM USERS WHERE user_id = ?", (target_user_id,))
        conn.commit()
        return True, f"Admin account '@{target['username']}' has been removed."
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error removing admin account: {e}"
    finally:
        conn.close()


def change_password(user_id, current_password, new_password, confirm_password):
    """
    Securely changes a logged-in user's (or Admin's) password after verifying
    the current password and validating the new password.
    """
    if not current_password:
        return False, "Please enter your current password."

    ok, err = validate_password(new_password)
    if not ok:
        return False, err

    if new_password != confirm_password:
        return False, "New password and confirmation do not match."

    if new_password == current_password:
        return False, "New password must be different from your current password."

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT user_id, role, password_hash FROM USERS WHERE user_id = ?",
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            return False, "Account not found."

        if not verify_password(current_password, row["password_hash"]):
            return False, "Current password is incorrect."

        cursor.execute(
            "UPDATE USERS SET password_hash = ? WHERE user_id = ?",
            (hash_password(new_password), user_id),
        )
        if row["role"] == "admin":
            _set_setting(cursor, "admin_password_changed_in_ui", "1")
        conn.commit()
        return True, "Password changed successfully! Use your new password next time you sign in."
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error changing password: {e}"
    finally:
        conn.close()


def get_special_id_prefix(species):
    """Returns a 3-letter type prefix for a pet's Special ID (e.g., DOG, CAT, RAB)."""
    key = str(species or "").strip().lower()
    if key in SPECIES_ID_PREFIXES:
        return SPECIES_ID_PREFIXES[key]
    letters = re.sub(r"[^a-zA-Z]", "", key).upper()
    if len(letters) >= 3:
        return letters[:3]
    return "PET"


def validate_special_pet_id(custom_id):
    """Validates an optional custom Special Pet ID (3–20 chars: A-Z, 0-9, -, _)."""
    clean = str(custom_id or "").strip().upper()
    if not clean:
        return True, "", ""
    if not re.match(r"^[A-Z0-9][A-Z0-9\-_]{2,19}$", clean):
        return (
            False,
            "Special ID must be 3–20 characters using only letters, numbers, '-' or '_'.",
            "",
        )
    return True, "", clean


def optimize_pet_photo(photo_bytes, photo_mime):
    """
    Validates and optionally resizes an uploaded pet photo to max 800×800 JPEG
    so shelter.db stays compact and fast on every web device.
    Returns: (ok: bool, err: str, bytes_or_none, mime_or_none)
    """
    if not photo_bytes:
        return True, "", None, None

    if len(photo_bytes) > MAX_PHOTO_BYTES:
        return False, "Photo is too large. Maximum allowed size is 5 MB.", None, None

    mime = str(photo_mime or "").strip().lower()
    if mime == "image/jpg":
        mime = "image/jpeg"
    if mime not in ALLOWED_PHOTO_MIMES:
        return False, "Unsupported image format. Upload a JPG, PNG, or WEBP photo.", None, None

    if HAS_PIL:
        try:
            with Image.open(io.BytesIO(photo_bytes)) as img:
                img = ImageOps.exif_transpose(img)
                if img.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    rgba = img.convert("RGBA")
                    bg.paste(rgba, mask=rgba.split()[-1])
                    img = bg
                elif img.mode != "RGB":
                    img = img.convert("RGB")
                img.thumbnail((800, 800))
                out = io.BytesIO()
                img.save(out, format="JPEG", quality=82, optimize=True)
                return True, "", out.getvalue(), "image/jpeg"
        except Exception:
            return False, "Could not read the uploaded image file. Please try another photo.", None, None

    return True, "", photo_bytes, mime


# =============================================================================
# 3. INPUT VALIDATION FUNCTIONS
# =============================================================================

def _require_admin(actor_role):
    """Checks that an operation is invoked with administrator privileges."""
    if actor_role != "admin":
        return False, "Access Denied: Only the Administrator can perform this action."
    return True, ""


def format_pet_age(years, months=0):
    """Formats a pet's age nicely using years and months (e.g., '6 months', '1 yr 4 mos')."""
    try:
        yrs = max(0, int(years or 0))
        mos = max(0, int(months or 0))
    except (ValueError, TypeError):
        return "Unknown"

    if yrs == 0 and mos == 0:
        return "Less than 1 month"
    if yrs == 0:
        return "1 month" if mos == 1 else f"{mos} months"
    if mos == 0:
        return "1 year" if yrs == 1 else f"{yrs} years"
    yr_label = "yr" if yrs == 1 else "yrs"
    mo_label = "mo" if mos == 1 else "mos"
    return f"{yrs} {yr_label} {mos} {mo_label}"


def validate_pet_inputs(name, species, breed, age, age_months=0):
    """Validates pet form fields including age in years (0–50) and months (0–11)."""
    if not name or not str(name).strip():
        return False, "Pet name cannot be empty."
    if not species or not str(species).strip():
        return False, "Species cannot be empty."
    if not breed or not str(breed).strip():
        return False, "Breed cannot be empty."

    try:
        age_int = int(age)
        if age_int < 0:
            return False, "Age (years) must be a non-negative whole number (0 or greater)."
        if age_int > 50:
            return False, "Please enter a realistic age (0 to 50 years)."
    except (ValueError, TypeError):
        return False, "Age (years) must be a valid whole number."

    try:
        months_int = int(age_months)
        if months_int < 0 or months_int > 11:
            return False, "Age (months) must be a whole number between 0 and 11."
    except (ValueError, TypeError):
        return False, "Age (months) must be a valid whole number."

    return True, ""


def validate_adopter_inputs(name, phone, email):
    """Validates name, 10-digit phone number, and email format."""
    if not name or not str(name).strip():
        return False, "Full name cannot be empty."

    clean_phone = re.sub(r"[\s\-\(\)\+]", "", str(phone or ""))
    if not clean_phone.isdigit() or len(clean_phone) != 10:
        return False, "Phone number must contain exactly 10 digits (e.g., 9876543210)."

    clean_email = str(email or "").strip()
    if not clean_email:
        return False, "Email address cannot be empty."
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean_email):
        return False, "Please enter a valid email address (e.g., name@example.com)."

    return True, ""


def validate_username(username):
    """Validates usernames: 3–20 characters, letters/digits/underscore only."""
    clean = str(username or "").strip().lower()
    if not clean:
        return False, "Username cannot be empty."
    if not re.match(r"^[a-z0-9_]{3,20}$", clean):
        return False, "Username must be 3–20 characters using only letters, numbers, or underscore (_)."
    return True, ""


def validate_password(password):
    """Validates password strength (minimum 6 characters)."""
    if not password or len(str(password)) < 6:
        return False, "Password must be at least 6 characters long."
    return True, ""


# =============================================================================
# 4. AUTHENTICATION & USER MANAGEMENT
# =============================================================================

def _sanitize_user_row(row):
    """Converts a USERS row to a dictionary without exposing password_hash."""
    if not row:
        return None
    data = dict(row)
    data.pop("password_hash", None)
    return data


def register_user_account(username, full_name, phone, email, password, confirm_password):
    """
    Public User Portal sign-up:
      - Always assigns role = 'user' (never 'admin').
      - Atomically creates both a linked ADOPTER record and a USERS login.
    Returns: (success, message, user_dict or None)
    """
    ok, err = validate_username(username)
    if not ok:
        return False, err, None

    ok, err = validate_adopter_inputs(full_name, phone, email)
    if not ok:
        return False, err, None

    ok, err = validate_password(password)
    if not ok:
        return False, err, None

    if password != confirm_password:
        return False, "Passwords do not match. Please re-enter them carefully.", None

    clean_username = username.strip().lower()
    clean_name = full_name.strip()
    clean_phone = re.sub(r"[\s\-\(\)\+]", "", str(phone))
    clean_email = email.strip().lower()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT 1 FROM USERS WHERE username = ?", (clean_username,))
        if cursor.fetchone():
            return False, f"Username '{clean_username}' is already taken. Choose another.", None

        adopter_id = _next_id(cursor, "ADP", "ADOPTER", "adopter_id")
        user_id = _next_id(cursor, "USR", "USERS", "user_id")

        # 1. Create linked adopter profile
        cursor.execute("""
            INSERT INTO ADOPTER (adopter_id, name, phone, email, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (adopter_id, clean_name, clean_phone, clean_email, now))

        # 2. Create user login account (strictly role = 'user')
        cursor.execute("""
            INSERT INTO USERS (
                user_id, username, full_name, email, phone,
                password_hash, role, adopter_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'user', ?, ?)
        """, (
            user_id, clean_username, clean_name, clean_email,
            clean_phone, hash_password(password), adopter_id, now,
        ))

        conn.commit()
        user_info = {
            "user_id": user_id,
            "username": clean_username,
            "full_name": clean_name,
            "email": clean_email,
            "phone": clean_phone,
            "role": "user",
            "adopter_id": adopter_id,
            "created_at": now,
        }
        return (
            True,
            f"Account created! Welcome, {clean_name}. Your Adopter ID is {adopter_id}.",
            user_info,
        )
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error during sign-up: {e}", None
    finally:
        conn.close()


def authenticate_user(username, password, expected_role):
    """
    Authenticates credentials for a specific login portal ('admin' or 'user').
    Strictly blocks cross-portal logins.
    Returns: (success, message, sanitized_user_dict or None)
    """
    clean_username = str(username or "").strip().lower()
    if not clean_username or not password:
        return False, "Please enter both username and password.", None

    if expected_role not in ("admin", "user"):
        return False, "Invalid portal selection.", None

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM USERS WHERE username = ?", (clean_username,))
    row = cursor.fetchone()
    conn.close()

    if not row or not verify_password(password, row["password_hash"]):
        return False, "Invalid username or password.", None

    if row["role"] != expected_role:
        if expected_role == "admin":
            return False, "Access Denied: This portal is restricted to Administrators only.", None
        return False, "This is the User Portal. Please switch to the Admin Portal tab to sign in.", None

    return True, f"Welcome back, {row['full_name']}!", _sanitize_user_row(row)


def get_user_by_id(user_id):
    """Fetches a single sanitized user record by user_id."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM USERS WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return _sanitize_user_row(row)


def update_user_profile(user_id, full_name, phone, email):
    """Updates a logged-in user's contact info and syncs it to their ADOPTER row."""
    ok, err = validate_adopter_inputs(full_name, phone, email)
    if not ok:
        return False, err, None

    clean_name = full_name.strip()
    clean_phone = re.sub(r"[\s\-\(\)\+]", "", str(phone))
    clean_email = email.strip().lower()

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM USERS WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            return False, "User account not found.", None

        cursor.execute("""
            UPDATE USERS SET full_name = ?, phone = ?, email = ?
            WHERE user_id = ?
        """, (clean_name, clean_phone, clean_email, user_id))

        if row["adopter_id"]:
            cursor.execute("""
                UPDATE ADOPTER SET name = ?, phone = ?, email = ?
                WHERE adopter_id = ?
            """, (clean_name, clean_phone, clean_email, row["adopter_id"]))

        conn.commit()
        cursor.execute("SELECT * FROM USERS WHERE user_id = ?", (user_id,))
        updated = _sanitize_user_row(cursor.fetchone())
        return True, "Profile details updated successfully.", updated
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error updating profile: {e}", None
    finally:
        conn.close()


def get_all_users(actor_role="admin"):
    """Admin-only: returns all registered user accounts (without password hashes)."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return []

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT user_id, username, full_name, email, phone, role, adopter_id, created_at
        FROM USERS
        ORDER BY role ASC, created_at DESC
    """)
    users = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return users


# =============================================================================
# 5. PET CRUD OPERATIONS
# =============================================================================

def add_pet(
    name,
    species,
    breed,
    age,
    actor_role="admin",
    age_months=0,
    custom_pet_id="",
    photo_bytes=None,
    photo_mime=None,
):
    """
    Admin-only: adds a new pet with age in years & months, optional photo,
    and optional custom Special ID (auto-generates e.g. DOG-1001 if blank).
    """
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return False, err, None

    is_valid, val_err = validate_pet_inputs(name, species, breed, age, age_months=age_months)
    if not is_valid:
        return False, val_err, None

    id_ok, id_err, clean_custom_id = validate_special_pet_id(custom_pet_id)
    if not id_ok:
        return False, id_err, None

    photo_ok, photo_err, final_photo, final_mime = optimize_pet_photo(photo_bytes, photo_mime)
    if not photo_ok:
        return False, photo_err, None

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    try:
        if clean_custom_id:
            cursor.execute("SELECT 1 FROM PET WHERE UPPER(pet_id) = ?", (clean_custom_id,))
            if cursor.fetchone():
                return (
                    False,
                    f"Special ID '{clean_custom_id}' is already in use. Choose another or leave blank to auto-generate.",
                    None,
                )
            pet_id = clean_custom_id
        else:
            prefix = get_special_id_prefix(species)
            pet_id = _next_id(cursor, prefix, "PET", "pet_id")

        cursor.execute("""
            INSERT INTO PET (
                pet_id, name, species, breed, age, age_months, status,
                photo_data, photo_mime, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'Available', ?, ?, ?)
        """, (
            pet_id,
            name.strip(),
            species.strip(),
            breed.strip(),
            int(age),
            int(age_months),
            final_photo,
            final_mime,
            now,
        ))
        conn.commit()
        return True, f"Pet '{name.strip()}' ({species.strip()}) registered with Special ID: {pet_id}", pet_id
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error while adding pet: {e}", None
    finally:
        conn.close()


def get_all_pets(status_filter="All"):
    """Retrieves all pets, optionally filtered by status ('Available' or 'Adopted')."""
    conn = get_connection()
    cursor = conn.cursor()
    if status_filter and status_filter != "All":
        cursor.execute(
            "SELECT * FROM PET WHERE status = ? ORDER BY created_at DESC, pet_id DESC",
            (status_filter,),
        )
    else:
        cursor.execute("SELECT * FROM PET ORDER BY created_at DESC, pet_id DESC")
    pets = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return pets


def get_pet_by_id(pet_id):
    """Fetches a single pet record by pet_id."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM PET WHERE pet_id = ?", (pet_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def update_pet(
    pet_id,
    name,
    species,
    breed,
    age,
    status,
    actor_role="admin",
    age_months=0,
    photo_bytes=None,
    photo_mime=None,
    remove_photo=False,
):
    """Admin-only: updates an existing pet's details (age years & months), status, and photo."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return False, err

    if not get_pet_by_id(pet_id):
        return False, f"Pet with ID '{pet_id}' was not found."

    is_valid, val_err = validate_pet_inputs(name, species, breed, age, age_months=age_months)
    if not is_valid:
        return False, val_err

    if status not in ("Available", "Adopted"):
        return False, "Pet status must be either 'Available' or 'Adopted'."

    final_photo = None
    final_mime = None
    if photo_bytes:
        photo_ok, photo_err, final_photo, final_mime = optimize_pet_photo(photo_bytes, photo_mime)
        if not photo_ok:
            return False, photo_err

    conn = get_connection()
    cursor = conn.cursor()
    try:
        if photo_bytes:
            cursor.execute("""
                UPDATE PET
                SET name = ?, species = ?, breed = ?, age = ?, age_months = ?, status = ?,
                    photo_data = ?, photo_mime = ?
                WHERE pet_id = ?
            """, (
                name.strip(), species.strip(), breed.strip(),
                int(age), int(age_months), status, final_photo, final_mime, pet_id,
            ))
        elif remove_photo:
            cursor.execute("""
                UPDATE PET
                SET name = ?, species = ?, breed = ?, age = ?, age_months = ?, status = ?,
                    photo_data = NULL, photo_mime = NULL
                WHERE pet_id = ?
            """, (name.strip(), species.strip(), breed.strip(), int(age), int(age_months), status, pet_id))
        else:
            cursor.execute("""
                UPDATE PET
                SET name = ?, species = ?, breed = ?, age = ?, age_months = ?, status = ?
                WHERE pet_id = ?
            """, (name.strip(), species.strip(), breed.strip(), int(age), int(age_months), status, pet_id))
        conn.commit()
        return True, f"Pet details for '{pet_id}' updated successfully."
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error updating pet: {e}"
    finally:
        conn.close()


def search_pets(query="", status_filter="All"):
    """Case-insensitive partial search across Pet ID, Name, Species, and Breed."""
    conn = get_connection()
    cursor = conn.cursor()
    pattern = f"%{str(query or '').strip().lower()}%"

    if status_filter and status_filter != "All":
        cursor.execute("""
            SELECT * FROM PET
            WHERE (
                LOWER(pet_id) LIKE ? OR
                LOWER(name) LIKE ? OR
                LOWER(species) LIKE ? OR
                LOWER(breed) LIKE ?
            ) AND status = ?
            ORDER BY created_at DESC, pet_id DESC
        """, (pattern, pattern, pattern, pattern, status_filter))
    else:
        cursor.execute("""
            SELECT * FROM PET
            WHERE (
                LOWER(pet_id) LIKE ? OR
                LOWER(name) LIKE ? OR
                LOWER(species) LIKE ? OR
                LOWER(breed) LIKE ?
            )
            ORDER BY created_at DESC, pet_id DESC
        """, (pattern, pattern, pattern, pattern))

    pets = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return pets


# =============================================================================
# 6. ADOPTER CRUD OPERATIONS
# =============================================================================

def register_adopter(name, phone, email, actor_role="admin"):
    """Admin-only: manually registers a new adopter record."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return False, err, None

    is_valid, val_err = validate_adopter_inputs(name, phone, email)
    if not is_valid:
        return False, val_err, None

    clean_phone = re.sub(r"[\s\-\(\)\+]", "", str(phone))
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()
    cursor = conn.cursor()
    try:
        adopter_id = _next_id(cursor, "ADP", "ADOPTER", "adopter_id")
        cursor.execute("""
            INSERT INTO ADOPTER (adopter_id, name, phone, email, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (adopter_id, name.strip(), clean_phone, email.strip().lower(), now))
        conn.commit()
        return True, f"Adopter '{name.strip()}' registered successfully with ID: {adopter_id}", adopter_id
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error registering adopter: {e}", None
    finally:
        conn.close()


def get_all_adopters(actor_role="admin"):
    """Admin-only: returns all registered adopters."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return []

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM ADOPTER ORDER BY created_at DESC, adopter_id DESC")
    adopters = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return adopters


def get_adopter_by_id(adopter_id):
    """Fetches a single adopter record by adopter_id."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM ADOPTER WHERE adopter_id = ?", (adopter_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


# =============================================================================
# 7. ADOPTION REQUEST WORKFLOW (WITH RBAC & DUPLICATE PREVENTION)
# =============================================================================

def submit_adoption_request(pet_id, adopter_id, actor_role="admin", actor_adopter_id=None):
    """
    Submits a new 'Pending' adoption request:
      - Admin can submit on behalf of any existing adopter.
      - User can submit ONLY for their own linked adopter_id.
      - Blocks requests for already 'Adopted' pets.
      - Blocks duplicate 'Pending' requests for the same pet & adopter.
    """
    if actor_role == "user":
        if not actor_adopter_id or str(adopter_id).strip() != str(actor_adopter_id).strip():
            return False, "Access Denied: Users can only submit requests for their own account.", None
    elif actor_role != "admin":
        return False, "Access Denied: Please sign in first.", None

    clean_pet_id = str(pet_id or "").strip()
    clean_adopter_id = str(adopter_id or "").strip()

    if not clean_pet_id or not clean_adopter_id:
        return False, "Both Pet ID and Adopter ID are required.", None

    pet = get_pet_by_id(clean_pet_id)
    if not pet:
        return False, f"Pet ID '{clean_pet_id}' does not exist.", None

    adopter = get_adopter_by_id(clean_adopter_id)
    if not adopter:
        return False, f"Adopter ID '{clean_adopter_id}' does not exist.", None

    if pet["status"] == "Adopted":
        return False, f"Cannot submit request: '{pet['name']}' ({clean_pet_id}) is already Adopted!", None

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT request_id FROM REQUEST
            WHERE pet_id = ? AND adopter_id = ? AND request_status = 'Pending'
        """, (clean_pet_id, clean_adopter_id))
        duplicate = cursor.fetchone()
        if duplicate:
            return False, (
                f"Duplicate Request Blocked: '{adopter['name']}' already has a Pending "
                f"request ({duplicate['request_id']}) for '{pet['name']}'."
            ), None

        request_id = _next_id(cursor, "REQ", "REQUEST", "request_id")
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            INSERT INTO REQUEST (request_id, pet_id, adopter_id, request_status, created_at)
            VALUES (?, ?, ?, 'Pending', ?)
        """, (request_id, clean_pet_id, clean_adopter_id, now))
        conn.commit()
        return True, f"Adoption request submitted with ID: {request_id} (Status: Pending).", request_id
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error creating request: {e}", None
    finally:
        conn.close()


def get_all_requests(status_filter="All", actor_role="admin"):
    """Admin-only: fetches all requests joined with Pet and Adopter details."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return []

    conn = get_connection()
    cursor = conn.cursor()
    base_query = """
        SELECT
            r.request_id,
            r.request_status,
            r.created_at AS request_date,
            p.pet_id,
            p.name AS pet_name,
            p.species,
            p.breed,
            p.age,
            p.age_months,
            p.status AS pet_status,
            p.photo_data AS pet_photo_data,
            a.adopter_id,
            a.name AS adopter_name,
            a.phone AS adopter_phone,
            a.email AS adopter_email
        FROM REQUEST r
        JOIN PET p ON r.pet_id = p.pet_id
        JOIN ADOPTER a ON r.adopter_id = a.adopter_id
    """
    if status_filter and status_filter != "All":
        cursor.execute(
            base_query + " WHERE r.request_status = ? ORDER BY r.created_at DESC, r.request_id DESC",
            (status_filter,),
        )
    else:
        cursor.execute(base_query + " ORDER BY r.created_at DESC, r.request_id DESC")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_requests_for_adopter(adopter_id, status_filter="All"):
    """User-scoped: fetches only requests belonging to the given adopter_id."""
    if not adopter_id:
        return []

    conn = get_connection()
    cursor = conn.cursor()
    base_query = """
        SELECT
            r.request_id,
            r.request_status,
            r.created_at AS request_date,
            p.pet_id,
            p.name AS pet_name,
            p.species,
            p.breed,
            p.age,
            p.age_months,
            p.status AS pet_status
        FROM REQUEST r
        JOIN PET p ON r.pet_id = p.pet_id
        WHERE r.adopter_id = ?
    """
    if status_filter and status_filter != "All":
        cursor.execute(
            base_query + " AND r.request_status = ? ORDER BY r.created_at DESC, r.request_id DESC",
            (adopter_id, status_filter),
        )
    else:
        cursor.execute(
            base_query + " ORDER BY r.created_at DESC, r.request_id DESC",
            (adopter_id,),
        )
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_request_by_id(request_id):
    """Fetches a single joined adoption request by request_id."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            r.request_id,
            r.request_status,
            r.created_at AS request_date,
            p.pet_id,
            p.name AS pet_name,
            p.species,
            p.breed,
            p.age,
            p.age_months,
            p.status AS pet_status,
            p.photo_data AS pet_photo_data,
            a.adopter_id,
            a.name AS adopter_name,
            a.phone AS adopter_phone,
            a.email AS adopter_email
        FROM REQUEST r
        JOIN PET p ON r.pet_id = p.pet_id
        JOIN ADOPTER a ON r.adopter_id = a.adopter_id
        WHERE r.request_id = ?
    """, (request_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def approve_request(request_id, actor_role="admin"):
    """
    Admin-only: approves a Pending request atomically:
      1. Sets request_status = 'Approved'.
      2. Sets PET.status = 'Adopted'.
      3. Automatically rejects all other Pending requests for the same pet.
    """
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return False, err

    req = get_request_by_id(request_id)
    if not req:
        return False, f"Request ID '{request_id}' not found."
    if req["request_status"] != "Pending":
        return False, f"Action disallowed: Request '{request_id}' is already {req['request_status']}."

    pet = get_pet_by_id(req["pet_id"])
    if not pet:
        return False, f"Associated pet '{req['pet_id']}' no longer exists."
    if pet["status"] == "Adopted":
        return False, f"Action blocked: Pet '{pet['name']}' ({pet['pet_id']}) has already been adopted."

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE REQUEST SET request_status = 'Approved' WHERE request_id = ?",
            (request_id,),
        )
        cursor.execute(
            "UPDATE PET SET status = 'Adopted' WHERE pet_id = ?",
            (req["pet_id"],),
        )
        cursor.execute("""
            UPDATE REQUEST
            SET request_status = 'Rejected'
            WHERE pet_id = ? AND request_id != ? AND request_status = 'Pending'
        """, (req["pet_id"], request_id))
        auto_rejected = cursor.rowcount
        conn.commit()

        note = (
            f" ({auto_rejected} competing pending request(s) automatically rejected.)"
            if auto_rejected > 0
            else ""
        )
        return (
            True,
            f"Request '{request_id}' Approved! '{pet['name']}' is now adopted by '{req['adopter_name']}'.{note}",
        )
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database transaction failed: {e}"
    finally:
        conn.close()


def reject_request(request_id, actor_role="admin"):
    """Admin-only: rejects a Pending request while keeping the pet Available."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return False, err

    req = get_request_by_id(request_id)
    if not req:
        return False, f"Request ID '{request_id}' not found."
    if req["request_status"] != "Pending":
        return False, f"Action disallowed: Request '{request_id}' is already {req['request_status']}."

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE REQUEST SET request_status = 'Rejected' WHERE request_id = ?",
            (request_id,),
        )
        conn.commit()
        return True, f"Request '{request_id}' marked as Rejected. Pet remains Available."
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Database error rejecting request: {e}"
    finally:
        conn.close()


# =============================================================================
# 8. KPI METRICS, ADOPTION HISTORY & DEMO DATA LOADER
# =============================================================================

def get_kpi_metrics():
    """Returns shelter-wide live KPI counts for the Admin Dashboard."""
    conn = get_connection()
    cursor = conn.cursor()
    metrics = {
        "total_pets": cursor.execute("SELECT COUNT(*) FROM PET").fetchone()[0],
        "available_pets": cursor.execute("SELECT COUNT(*) FROM PET WHERE status = 'Available'").fetchone()[0],
        "adopted_pets": cursor.execute("SELECT COUNT(*) FROM PET WHERE status = 'Adopted'").fetchone()[0],
        "registered_adopters": cursor.execute("SELECT COUNT(*) FROM ADOPTER").fetchone()[0],
        "pending_requests": cursor.execute("SELECT COUNT(*) FROM REQUEST WHERE request_status = 'Pending'").fetchone()[0],
    }
    conn.close()
    return metrics


def get_user_kpi_metrics(adopter_id):
    """Returns user-specific KPI counts for the User Dashboard."""
    conn = get_connection()
    cursor = conn.cursor()
    available = cursor.execute("SELECT COUNT(*) FROM PET WHERE status = 'Available'").fetchone()[0]
    adopted = cursor.execute("SELECT COUNT(*) FROM PET WHERE status = 'Adopted'").fetchone()[0]

    my_pending = 0
    my_approved = 0
    my_rejected = 0
    if adopter_id:
        my_pending = cursor.execute(
            "SELECT COUNT(*) FROM REQUEST WHERE adopter_id = ? AND request_status = 'Pending'",
            (adopter_id,),
        ).fetchone()[0]
        my_approved = cursor.execute(
            "SELECT COUNT(*) FROM REQUEST WHERE adopter_id = ? AND request_status = 'Approved'",
            (adopter_id,),
        ).fetchone()[0]
        my_rejected = cursor.execute(
            "SELECT COUNT(*) FROM REQUEST WHERE adopter_id = ? AND request_status = 'Rejected'",
            (adopter_id,),
        ).fetchone()[0]

    conn.close()
    return {
        "available_pets": available,
        "adopted_pets": adopted,
        "my_pending": my_pending,
        "my_approved": my_approved,
        "my_rejected": my_rejected,
    }


def get_adoption_history(include_rejected=False, actor_role="admin"):
    """Admin-only: returns Approved adoptions (or Approved + Rejected decisions)."""
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return []

    conn = get_connection()
    cursor = conn.cursor()
    query = """
        SELECT
            r.request_id,
            r.request_status,
            r.created_at AS decision_date,
            p.pet_id,
            p.name AS pet_name,
            p.species,
            p.breed,
            p.age,
            p.age_months,
            a.adopter_id,
            a.name AS adopter_name,
            a.phone AS adopter_phone,
            a.email AS adopter_email
        FROM REQUEST r
        JOIN PET p ON r.pet_id = p.pet_id
        JOIN ADOPTER a ON r.adopter_id = a.adopter_id
    """
    if include_rejected:
        query += " WHERE r.request_status IN ('Approved', 'Rejected') ORDER BY r.created_at DESC"
    else:
        query += " WHERE r.request_status = 'Approved' ORDER BY r.created_at DESC"

    cursor.execute(query)
    history = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return history


def load_sample_demo_data(actor_role="admin"):
    """
    Admin-only: inserts 5 sample pets, 3 adopters, 2 pending requests, and
    1 demo user login ('aarav' / 'user123' linked to ADP-1001) ONLY if the
    PET, ADOPTER, and REQUEST tables are empty.
    """
    allowed, err = _require_admin(actor_role)
    if not allowed:
        return False, err

    conn = get_connection()
    cursor = conn.cursor()

    pet_count = cursor.execute("SELECT COUNT(*) FROM PET").fetchone()[0]
    adopter_count = cursor.execute("SELECT COUNT(*) FROM ADOPTER").fetchone()[0]
    req_count = cursor.execute("SELECT COUNT(*) FROM REQUEST").fetchone()[0]

    if pet_count > 0 or adopter_count > 0 or req_count > 0:
        conn.close()
        return False, "Sample data not loaded: database already contains existing records."

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sample_pets = [
        ("PET-1001", "Bella", "Dog", "Golden Retriever", 3, "Available", now),
        ("PET-1002", "Milo", "Cat", "Persian", 2, "Available", now),
        ("PET-1003", "Coco", "Rabbit", "Holland Lop", 1, "Available", now),
        ("PET-1004", "Rocky", "Dog", "German Shepherd", 4, "Available", now),
        ("PET-1005", "Luna", "Cat", "Siamese", 2, "Available", now),
    ]
    sample_adopters = [
        ("ADP-1001", "Aarav Sharma", "9876543210", "aarav.sharma@example.com", now),
        ("ADP-1002", "Priya Patel", "9823456789", "priya.patel@example.com", now),
        ("ADP-1003", "Rohan Verma", "9123456780", "rohan.verma@example.com", now),
    ]
    sample_requests = [
        ("REQ-1001", "PET-1001", "ADP-1001", "Pending", now),
        ("REQ-1002", "PET-1002", "ADP-1002", "Pending", now),
    ]

    try:
        cursor.executemany("""
            INSERT INTO PET (pet_id, name, species, breed, age, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, sample_pets)
        cursor.executemany("""
            INSERT INTO ADOPTER (adopter_id, name, phone, email, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, sample_adopters)
        cursor.executemany("""
            INSERT INTO REQUEST (request_id, pet_id, adopter_id, request_status, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, sample_requests)

        # Optionally create demo user login linked to ADP-1001 if username free
        cursor.execute("SELECT 1 FROM USERS WHERE username = ?", (DEMO_USER_USERNAME,))
        if not cursor.fetchone():
            demo_user_id = _next_id(cursor, "USR", "USERS", "user_id")
            cursor.execute("""
                INSERT INTO USERS (
                    user_id, username, full_name, email, phone,
                    password_hash, role, adopter_id, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'user', 'ADP-1001', ?)
            """, (
                demo_user_id,
                DEMO_USER_USERNAME,
                "Aarav Sharma",
                "aarav.sharma@example.com",
                "9876543210",
                hash_password(DEMO_USER_PASSWORD),
                now,
            ))

        conn.commit()
        return (
            True,
            "Loaded 5 sample pets, 3 adopters, 2 pending requests, and demo user login "
            f"('{DEMO_USER_USERNAME}' / '{DEMO_USER_PASSWORD}').",
        )
    except sqlite3.Error as e:
        conn.rollback()
        return False, f"Failed to load sample data: {e}"
    finally:
        conn.close()


# Auto-initialize schema & default admin account on import
init_db()
