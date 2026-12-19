"""Password hashing (bcrypt) and user accounts."""
import bcrypt
from pymongo.errors import DuplicateKeyError, WriteError

from .crud import now_utc


def hash_password(password, rounds=12):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds)).decode()


def check_password(password, password_hash):
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except (ValueError, TypeError):
        return False


def register_user(db, name, email, phone, password, role="user"):
    email = (email or "").strip().lower()
    if len((name or "").strip()) < 2:
        raise ValueError("Please enter your name.")
    if "@" not in email:
        raise ValueError("Please enter a valid e-mail address.")
    if len(password or "") < 6:
        raise ValueError("Password must be at least 6 characters.")
    doc = {"name": name.strip(), "email": email, "phone": (phone or "").strip(), "role": role,
           "passwordHash": hash_password(password), "createdAt": now_utc()}
    try:
        doc["_id"] = db.users.insert_one(doc).inserted_id
    except DuplicateKeyError:
        raise ValueError("An account with this e-mail already exists.") from None
    except WriteError as exc:
        raise ValueError(f"Invalid data: {exc}") from None
    doc.pop("passwordHash")
    return doc


def authenticate(db, email, password):
    user = db.users.find_one({"email": (email or "").strip().lower()})
    if user and check_password(password or "", user.get("passwordHash", "")):
        user.pop("passwordHash", None)
        return user
    return None