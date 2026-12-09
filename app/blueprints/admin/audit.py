# Admin: the audit log
from flask import render_template, request, url_for

from ...roles import roles_required
from ... import admin_ops as ops
from . import bp

RECORD_PAGES = {            # table -> (endpoint, url argument); only where one page shows the record
    "users": ("admin.user_edit", "user_id"),
    "replenishments": ("purchasing.ref_detail", "ref_id"),
    "purchase_orders": ("purchasing.po_detail", "po_id"),
}


def record_url(table_name, record_id):
    page = RECORD_PAGES.get(table_name)
    if page is None or not record_id:
        return None
    return url_for(page[0], **{page[1]: record_id})


@bp.route("/audit")
@roles_required("owner")
def audit_log():
    f = request.args
    try:
        page = max(1, int(f.get("page", 1)))
        user_id = int(f["user_id"]) if f.get("user_id") else None
    except ValueError:
        page, user_id = 1, None
    res = ops.list_audit(user_id, f.get("action", ""), f.get("table", ""), f.get("q", ""),
                         f.get("date_from", ""), f.get("date_to", ""), page)
    return render_template("admin/audit_log.html", res=res, f=f, choices=ops.audit_choices(),
                           record_url=record_url, table_label=ops.table_label, action_label=ops.action_label)
