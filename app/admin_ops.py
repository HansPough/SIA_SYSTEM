"""Admin: users and locations (owner only).

Kept out of the blueprint so the routes stay thin, following the same pattern
as inventory_ops / purchasing_ops / delivery_ops.
"""
import datetime as dt
import json
import re

from werkzeug.security import generate_password_hash

from . import inventory_service as inv
from .inventory_service import InventoryError

PAGE_SIZE = 50
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
SHOP_ROLES = ("shop_manager", "shop_staff")
WAREHOUSE_ROLES = ("warehouse_manager", "warehouse_staff")


def _b():
    return inv.backend()

def _lock(sql):
    return sql + " FOR UPDATE" if inv._backend_supports_locking else sql


def _like(q):
    return "%" + q.strip().lower() + "%"


def _paged(sql_count, sql_rows, page, **params):
    total = _b().one(sql_count, **params)["n"]
    pages = max(1, -(-total // PAGE_SIZE))
    page = min(max(1, page), pages)
    rows = _b().all(sql_rows + " LIMIT %d OFFSET %d" % (PAGE_SIZE, (page - 1) * PAGE_SIZE), **params)
    return {"rows": rows, "total": total, "page": page, "pages": pages}


def list_roles():
    return _b().all("SELECT id, code, name FROM roles ORDER BY id")


def list_locations(active_only=False):
    sql = "SELECT id, code, name, loc_type, is_active FROM locations"
    if active_only:
        sql += " WHERE is_active"
    return _b().all(sql + " ORDER BY code")


# ---------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------

def list_users(q="", page=1):
    where, p = " WHERE 1 = 1", {}
    if q.strip():
        where += (" AND (LOWER(u.username) LIKE :q OR LOWER(u.full_name) LIKE :q "
                  "OR LOWER(COALESCE(u.email, '')) LIKE :q)")
        p["q"] = _like(q)
    frm = ("FROM users u JOIN roles r ON r.id = u.role_id "
           "LEFT JOIN locations l ON l.id = u.location_id" + where)
    cols = ("SELECT u.id, u.username, u.full_name, u.email, u.is_active, u.created_at, "
            "r.name AS role_name, r.code AS role_code, l.code AS location_code, "
            "(SELECT MAX(a.created_at) FROM audit_log a WHERE a.user_id = u.id AND a.action = 'login') AS last_login ")
    return _paged("SELECT COUNT(*) AS n " + frm,
                  cols + frm + " ORDER BY u.is_active DESC, u.full_name", page, **p)


def get_user(user_id):
    return _b().one(
        "SELECT u.*, r.code AS role_code, r.name AS role_name, l.code AS location_code "
        "FROM users u JOIN roles r ON r.id = u.role_id "
        "LEFT JOIN locations l ON l.id = u.location_id WHERE u.id = :i", i=user_id)


def _shop_manager_waiting(location_id, user_id):
    """Deliveries and receipts that still need this shop's manager, unless another one is active there."""
    others = _b().one(
        "SELECT COUNT(*) AS n FROM users u JOIN roles r ON r.id = u.role_id "
        "WHERE u.location_id = :l AND r.code = 'shop_manager' AND u.is_active AND u.id <> :i",
        l=location_id, i=user_id)["n"]
    if others:
        return []
    out = []
    ts = _b().all("SELECT ts_no FROM transfer_slips WHERE to_location_id = :l AND status = 'in_transit' "
                  "ORDER BY ts_no", l=location_id)
    if len(ts) == 1:
        out.append("1 delivery on the way (%s)" % ts[0]["ts_no"])
    elif ts:
        out.append("%d deliveries on the way (%s)" % (len(ts), inv.capped_list([r["ts_no"] for r in ts])))
    ars = _b().all(
        "SELECT ar.ar_no FROM acknowledgment_receipts ar JOIN transfer_slips t ON t.id = ar.ts_id "
        "WHERE t.to_location_id = :l AND NOT EXISTS (SELECT 1 FROM document_signatures ds "
        "WHERE ds.doc_type = 'AR' AND ds.doc_id = ar.id AND ds.slot = 'received_by') ORDER BY ar.ar_no",
        l=location_id)
    if len(ars) == 1:
        out.append("1 receipt waiting for a signature (%s)" % ars[0]["ar_no"])
    elif ars:
        out.append("%d receipts waiting for a signature (%s)"
                   % (len(ars), inv.capped_list([r["ar_no"] for r in ars])))
    return out


def save_user(actor, user_id, data):
    """Create or update a user. Returns (user_id, username, created).

    Password is required on create, optional on edit (blank keeps the old one).
    An owner cannot remove their own owner role or deactivate themselves.
    """
    username = (data.get("username") or "").strip()
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip()
    password = data.get("password") or ""
    is_active = bool(data.get("is_active"))
    if not username:
        raise InventoryError("Username is required.")
    if not USERNAME_RE.fullmatch(username):
        raise InventoryError("Username must be 3-30 characters: letters, numbers, dot, dash or underscore.")
    if not full_name:
        raise InventoryError("Full name is required.")
    if len(full_name) > 100:
        raise InventoryError("Full name can be at most 100 characters.")
    if email and ("@" not in email or len(email) > 120):
        raise InventoryError("Enter a valid email address (or leave it blank).")
    if not user_id and not password:
        raise InventoryError("A password is required for a new user.")
    if password and len(password) < 8:
        raise InventoryError("The password must be at least 8 characters.")

    role = _b().one("SELECT id, code, name FROM roles WHERE id = :i",
                    i=(data.get("role_id") or "").strip())
    if role is None:
        raise InventoryError("Choose a role.")
    if user_id and int(user_id) == int(actor["id"]) and role["code"] != "owner":
        raise InventoryError("You cannot remove your own owner role.")
    location_id = (data.get("location_id") or "").strip() or None
    location = None
    if location_id is not None:
        location = _b().one("SELECT id, code, loc_type FROM locations WHERE id = :i", i=location_id)
        if location is None:
            raise InventoryError("Choose a valid location.")
    if role["code"] == "owner":
        if location is not None:
            raise InventoryError("An owner is not tied to one shop or warehouse. Leave Location blank.")
    else:
        if location is None:
            raise InventoryError("Choose the shop or warehouse this user works in.")
        if role["code"] in SHOP_ROLES and location["loc_type"] != "shop":
            raise InventoryError("A shop role needs a shop location.")
        if role["code"] in WAREHOUSE_ROLES and location["loc_type"] != "warehouse":
            raise InventoryError("A warehouse role needs a warehouse location.")

    if user_id:
        old = get_user(user_id)
        if old is None:
            raise InventoryError("User not found.")
        if int(user_id) == int(actor["id"]) and not is_active:
            raise InventoryError("You cannot deactivate your own account.")
        if old["role_code"] == "shop_manager" and old["is_active"]:
            new_location_id = location["id"] if location else None
            leaving = (not is_active or role["code"] != "shop_manager"
                       or new_location_id != old["location_id"])
            if leaving:
                _b().one(_lock("SELECT id FROM locations WHERE id = :l"), l=old["location_id"])
                waiting = _shop_manager_waiting(old["location_id"], user_id)
                if waiting:
                    action = "deactivate" if not is_active else "remove"
                    raise InventoryError("Cannot %s the last shop manager at %s: %s."
                                         % (action, old["location_code"], "; ".join(waiting)))
        dup = _b().one("SELECT id FROM users WHERE LOWER(username) = :u AND id <> :i",
                       u=username.lower(), i=user_id)
        if dup:
            raise InventoryError("That username is already used.")
        if password:
            _b().execute(
                "UPDATE users SET username = :u, full_name = :f, email = :e, password_hash = :p, "
                "role_id = :r, location_id = :l, is_active = :a WHERE id = :i",
                u=username, f=full_name, e=email or None, p=generate_password_hash(password),
                r=role["id"], l=location["id"] if location else None, a=is_active, i=user_id)
        else:
            _b().execute(
                "UPDATE users SET username = :u, full_name = :f, email = :e, "
                "role_id = :r, location_id = :l, is_active = :a WHERE id = :i",
                u=username, f=full_name, e=email or None,
                r=role["id"], l=location["id"] if location else None, a=is_active, i=user_id)
        inv.write_audit(actor["id"], "update", "users", user_id,
                        old={"username": old["username"], "full_name": old["full_name"], "email": old["email"],
                             "role": old["role_code"], "location": old["location_code"],
                             "active": bool(old["is_active"])},
                        new={"username": username, "full_name": full_name, "email": email or None,
                             "role": role["code"], "location": location["code"] if location else None,
                             "active": is_active, **({"password_reset": True} if password else {})})
        return int(user_id), username, False

    dup = _b().one("SELECT id FROM users WHERE LOWER(username) = :u", u=username.lower())
    if dup:
        raise InventoryError("That username is already used.")
    row = _b().one(
        "INSERT INTO users (username, full_name, email, password_hash, role_id, location_id, is_active) "
        "VALUES (:u, :f, :e, :p, :r, :l, :a) RETURNING id",
        u=username, f=full_name, e=email or None, p=generate_password_hash(password),
        r=role["id"], l=location["id"] if location else None, a=is_active)
    inv.write_audit(actor["id"], "create", "users", row["id"],
                    new={"username": username, "full_name": full_name, "email": email or None,
                         "role": role["code"], "location": location["code"] if location else None,
                         "active": is_active})
    return row["id"], username, True


# ---------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------

def list_locations_page(q="", page=1):
    where, p = " WHERE 1 = 1", {}
    if q.strip():
        where += " AND (LOWER(code) LIKE :q OR LOWER(name) LIKE :q OR LOWER(COALESCE(address, '')) LIKE :q)"
        p["q"] = _like(q)
    frm = "FROM locations" + where
    cols = ("SELECT id, code, name, loc_type, address, is_active, "
            "(SELECT COUNT(*) FROM users u WHERE u.location_id = locations.id AND u.is_active) AS n_users, "
            "(SELECT COALESCE(SUM(b.on_hand), 0) FROM stock_balances b "
            " WHERE b.location_id = locations.id) AS qty_on_hand ")
    return _paged("SELECT COUNT(*) AS n " + frm, cols + frm + " ORDER BY code", page, **p)


def get_location(location_id):
    return _b().one("SELECT * FROM locations WHERE id = :i", i=location_id)


def _location_open_documents(location_id):
    """Open paperwork that would be stranded if this location were switched off."""
    b, out = _b(), []
    rf = b.all("SELECT rf_no FROM requisitions WHERE (shop_id = :i OR warehouse_id = :i) "
               "AND status NOT IN ('closed', 'cancelled') ORDER BY rf_no", i=location_id)
    if rf:
        out.append("%d open RF%s (%s)" % (len(rf), "" if len(rf) == 1 else "s",
                                          inv.capped_list([r["rf_no"] for r in rf])))
    ts = b.all("SELECT ts_no FROM transfer_slips WHERE (from_location_id = :i OR to_location_id = :i) "
               "AND status IN ('draft', 'assigned', 'loaded', 'in_transit') ORDER BY ts_no", i=location_id)
    if ts:
        out.append("%d active transfer slip%s (%s)" % (len(ts), "" if len(ts) == 1 else "s",
                                                       inv.capped_list([r["ts_no"] for r in ts])))
    po = b.all("SELECT po.po_no FROM purchase_orders po JOIN replenishments r ON r.id = po.ref_id "
               "WHERE r.warehouse_id = :i AND po.status IN ('draft', 'sent', 'partially_received') "
               "ORDER BY po.po_no", i=location_id)
    if po:
        out.append("%d open purchase order%s (%s)" % (len(po), "" if len(po) == 1 else "s",
                                                     inv.capped_list([r["po_no"] for r in po])))
    adj = b.all("SELECT adj_no FROM stock_adjustments WHERE location_id = :i AND status = 'pending' "
                "ORDER BY adj_no", i=location_id)
    if adj:
        out.append("%d pending stock adjustment%s (%s)" % (len(adj), "" if len(adj) == 1 else "s",
                                                           inv.capped_list([r["adj_no"] for r in adj])))
    issues = b.all("SELECT issue_no FROM stock_issues WHERE location_id = :i AND status = 'void_requested' "
                   "ORDER BY issue_no", i=location_id)
    if issues:
        out.append("%d void request%s waiting (%s)" % (len(issues), "" if len(issues) == 1 else "s",
                                                        inv.capped_list([r["issue_no"] for r in issues])))
    return out


def save_location(actor, location_id, data):
    """Create or update a shop / warehouse. Returns (id, code, created)."""
    code = (data.get("code") or "").strip().upper()
    name = (data.get("name") or "").strip()
    loc_type = (data.get("loc_type") or "").strip().lower()
    address = (data.get("address") or "").strip()
    is_active = bool(data.get("is_active"))
    if not code:
        raise InventoryError("Location code is required.")
    if len(code) > 20:
        raise InventoryError("Location code can be at most 20 characters.")
    if not name:
        raise InventoryError("Location name is required.")
    if len(name) > 100:
        raise InventoryError("Location name can be at most 100 characters.")
    if loc_type not in ("shop", "warehouse"):
        raise InventoryError("Choose Shop or Warehouse.")
    if len(address) > 200:
        raise InventoryError("Address can be at most 200 characters.")

    if location_id:
        old = get_location(location_id)
        if old is None:
            raise InventoryError("Location not found.")
        if old["is_active"] and not is_active:
            open_docs = _location_open_documents(location_id)
            if open_docs:
                raise InventoryError("Cannot deactivate: %s." % "; ".join(open_docs))
            users = _b().one("SELECT COUNT(*) AS n FROM users WHERE location_id = :i AND is_active",
                             i=location_id)["n"]
            qty = _b().one("SELECT COALESCE(SUM(on_hand), 0) AS n FROM stock_balances "
                           "WHERE location_id = :i", i=location_id)["n"]
            if users or qty:
                raise InventoryError(
                    "Cannot deactivate: %d active user(s) and %d unit(s) of stock still use this location."
                    % (users, qty))
        if old["loc_type"] != loc_type:
            used = _b().one("SELECT COUNT(*) AS n FROM requisitions WHERE shop_id = :i OR warehouse_id = :i",
                            i=location_id)["n"]
            if used:
                raise InventoryError("This location is already used on requisitions, so its type cannot change.")
        dup = _b().one("SELECT id FROM locations WHERE LOWER(code) = :c AND id <> :i",
                       c=code.lower(), i=location_id)
        if dup:
            raise InventoryError("That location code is already used.")
        _b().execute("UPDATE locations SET code = :c, name = :n, loc_type = :t, address = :a, "
                     "is_active = :act WHERE id = :i",
                     c=code, n=name, t=loc_type, a=address or None, act=is_active, i=location_id)
        inv.write_audit(actor["id"], "update", "locations", location_id,
                        old={"code": old["code"], "name": old["name"], "type": old["loc_type"],
                             "active": bool(old["is_active"])},
                        new={"code": code, "name": name, "type": loc_type, "active": is_active})
        return int(location_id), code, False

    dup = _b().one("SELECT id FROM locations WHERE LOWER(code) = :c", c=code.lower())
    if dup:
        raise InventoryError("That location code is already used.")
    row = _b().one(
        "INSERT INTO locations (code, name, loc_type, address, is_active) "
        "VALUES (:c, :n, :t, :a, :act) RETURNING id",
        c=code, n=name, t=loc_type, a=address or None, act=is_active)
    inv.write_audit(actor["id"], "create", "locations", row["id"],
                    new={"code": code, "name": name, "type": loc_type, "active": is_active})
    return row["id"], code, True


# ---------------------------------------------------------------------
# Audit log: who did what, and when
# ---------------------------------------------------------------------

TABLE_LABELS = {
    "users": "User", "locations": "Location", "items": "Item", "suppliers": "Supplier",
    "replenishments": "REF", "rfqs": "RFQ", "quotations": "Quotation", "purchase_approvals": "Supplier choice",
    "purchase_orders": "PO", "requisitions": "RF", "stock_transfers": "Transfer", "stock_adjustments": "Adjustment",
    "supplier_receipts": "Supplier receipt", "delivery_receipts": "Delivery receipt", "document_signatures": "Signature",
}


def table_label(name):
    return TABLE_LABELS.get(name) or (name or "").replace("_", " ").capitalize()


def action_label(name):
    return (name or "").replace("_", " ").capitalize()


def _as_dict(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _short(value, n=80):
    text = "–" if value is None else str(value)
    return text if len(text) <= n else text[:n - 1] + "…"


def describe_changes(old, new):
    """[(field, before, after)] for one audit row: only what changed, secrets never shown."""
    old, new = _as_dict(old), _as_dict(new)
    out = []
    for key in list(new) + [k for k in old if k not in new]:
        before, after = old.get(key), new.get(key)
        if key in old and key in new and before == after:
            continue
        if "password" in key.lower() or "hash" in key.lower():
            before = after = "hidden"
        out.append((key.replace("_", " "), None if key not in old else _short(before), _short(after) if key in new else None))
    return out


def list_audit(user_id=None, action="", table_name="", q="", date_from="", date_to="", page=1):
    where, p = " WHERE 1 = 1", {}
    if user_id:
        where += " AND a.user_id = :uid"
        p["uid"] = user_id
    if action:
        where += " AND a.action = :act"
        p["act"] = action
    if table_name:
        where += " AND a.table_name = :tbl"
        p["tbl"] = table_name
    if q.strip():
        where += (" AND (LOWER(COALESCE(u.full_name, '')) LIKE :q OR LOWER(COALESCE(u.username, '')) LIKE :q "
                  "OR LOWER(a.action) LIKE :q OR LOWER(a.table_name) LIKE :q OR LOWER(COALESCE(a.ip_address, '')) LIKE :q)")
        p["q"] = _like(q)
    if date_from:
        where += " AND a.created_at >= :d1"
        p["d1"] = date_from
    if date_to:
        try:
            p["d2"] = (dt.date.fromisoformat(date_to) + dt.timedelta(days=1)).isoformat()
            where += " AND a.created_at < :d2"
        except ValueError:
            pass
    frm = " FROM audit_log a LEFT JOIN users u ON u.id = a.user_id" + where
    cols = ("SELECT a.id, a.created_at, a.action, a.table_name, a.record_id, a.old_values, a.new_values, a.ip_address, "
            "u.full_name, u.username ")
    res = _paged("SELECT COUNT(*) AS n" + frm, cols + frm + " ORDER BY a.id DESC", page, **p)
    for r in res["rows"]:
        r["changes"] = describe_changes(r["old_values"], r["new_values"])
        r["table_label"] = table_label(r["table_name"])
        r["action_label"] = action_label(r["action"])
    return res


def audit_choices():
    """What the filters can pick from."""
    return {
        "users": _b().all("SELECT id, full_name FROM users ORDER BY full_name"),
        "actions": [r["action"] for r in _b().all("SELECT DISTINCT action FROM audit_log ORDER BY action")],
        "tables": [r["table_name"] for r in _b().all("SELECT DISTINCT table_name FROM audit_log ORDER BY table_name")],
    }
