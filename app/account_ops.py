"""A person's own account: who they are, and changing their own password."""
from werkzeug.security import check_password_hash, generate_password_hash

from . import inventory_service as inv
from .inventory_service import InventoryError

MIN_PASSWORD = 8


def get_account(user_id):
    return inv.backend().one(
        "SELECT u.username, u.full_name, u.email, r.code AS role_code, r.name AS role_name, "
        "l.code AS location_code, l.name AS location_name "
        "FROM users u JOIN roles r ON r.id = u.role_id LEFT JOIN locations l ON l.id = u.location_id "
        "WHERE u.id = :i", i=user_id)


def change_password(user_id, current, new, confirm):
    """Change the signed-in person's own password. The current one has to be given."""
    row = inv.backend().one("SELECT password_hash FROM users WHERE id = :i AND is_active", i=user_id)
    if row is None:
        raise InventoryError("Account not found.")
    if not check_password_hash(row["password_hash"], current or ""):
        raise InventoryError("Your current password is not correct.")
    new = new or ""
    if len(new) < MIN_PASSWORD:
        raise InventoryError("The new password must be at least %d characters." % MIN_PASSWORD)
    if new != (confirm or ""):
        raise InventoryError("The new passwords do not match.")
    if check_password_hash(row["password_hash"], new):
        raise InventoryError("The new password is the same as the current one.")
    updated = inv.backend().one(
        "UPDATE users SET password_hash = :p WHERE id = :i AND is_active "
        "AND password_hash = :old RETURNING id",
        p=generate_password_hash(new), i=user_id, old=row["password_hash"])
    if updated is None:
        raise InventoryError("Your password changed while this request was being processed. Try again.")
    inv.write_audit(user_id, "password_change", "users", user_id)       # the password itself is never logged
