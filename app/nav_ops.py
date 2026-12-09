"""Attention counts for the sidebar badges and the bell.

Each number means "something is waiting for THIS user". They reuse the dashboard counts, so the sidebar,
the bell and the dashboard tiles always agree. Snoozed alerts are not counted. Read-only.
"""
from . import dashboard_ops
from . import delivery_ops as dop
from . import document_ops as docs
from . import inventory_service as inv


# What the bell says when the menu label alone would not tell you what is waiting.
BELL_WORDS = {
    ("warehouse_manager", "purchasing.ref_list"): "REFs ready for RFQ",
    ("owner", "purchasing.choose_suppliers"): "REFs ready for supplier choice",
    ("warehouse_manager", "purchasing.po_list"): "POs ready to send",
}


def _count(sql, **p):
    return inv.backend().one(sql, **p)["n"]


def _open_variances(user):
    """Shop-side variances still open for this user (their shop, their warehouse, or all for the owner)."""
    return dop.list_shop_variances(user, "open")["total"]


def ongoing(user):
    """Processes already under way for this user, for the bell only.

    The sidebar badges keep meaning "a click is waiting", so a REF that simply waits for supplier
    replies does not light up the menu. Older work still needs watching, though, and that is what
    these rows are for. Empty when nothing is in motion.
    """
    role, loc = user.get("role"), user.get("location_id")
    s = dashboard_ops.summary(user)
    out = []

    def add(label, endpoint, n):
        if n and n > 0:
            out.append((label, endpoint, int(n)))

    if role == "owner":
        add("Requisitions in progress", "requisition.rf_list", s["open_rfs"])
        add("REFs in progress", "purchasing.ref_list", s["open_refs"])
        add("POs awaiting delivery", "purchasing.po_list", _count(
            "SELECT COUNT(*) AS n FROM purchase_orders WHERE status IN ('sent', 'partially_received')"))
        add("Transfers in progress", "delivery.transfer_list", _count(
            "SELECT COUNT(*) AS n FROM transfer_slips "
            "WHERE status IN ('draft', 'assigned', 'loaded', 'in_transit')"))
    elif role == "shop_manager":
        add("Requisitions in progress", "requisition.rf_list", s["open_rfs"])
    elif role == "warehouse_manager" and loc:
        add("REFs awaiting supplier replies", "purchasing.ref_list", _count(
            "SELECT COUNT(*) AS n FROM replenishments WHERE warehouse_id = :l AND status = 'rfq_sent'", l=loc))
    elif role in ("shop_staff", "warehouse_staff"):
        add("Your adjustments awaiting review", "inventory.adjustment_list", s["my_pending_adjustments"])
    return out


def counts(user):
    """{menu endpoint: number waiting}, only entries above zero."""
    role, loc = user.get("role"), user.get("location_id")
    s = dashboard_ops.summary(user)
    out = {}

    def put(endpoint, n):
        if n and n > 0:
            out[endpoint] = int(n)

    if role == "owner":
        put("purchasing.approval_list", s["pending_approvals"])
        put("purchasing.choose_suppliers", s["refs_to_choose"])
        put("documents.to_sign", len(docs.pending_signatures(user)))
        put("delivery.discrepancy_list", s["open_discrepancies"] + _open_variances(user))
    elif role == "shop_manager":
        put("requisition.alert_list", s["active_alerts"])
        put("delivery.delivery_list", s["incoming_deliveries"])
        put("delivery.variance_list", _open_variances(user))
        if loc:
            put("inventory.adjustment_list", _count(
                "SELECT COUNT(*) AS n FROM stock_adjustments WHERE status = 'pending' AND location_id = :l", l=loc))
            put("inventory.issue_list", _count(
                "SELECT COUNT(*) AS n FROM stock_issues WHERE status = 'void_requested' AND location_id = :l", l=loc))
    elif role == "warehouse_manager":
        put("inventory.rfqueue_list", s["rf_queue"])
        put("documents.to_sign", len(docs.pending_signatures(user)))
        put("purchasing.alert_list", s["active_restock_alerts"])
        put("purchasing.ref_list", s["refs_ready_for_rfq"])
        put("purchasing.po_list", s["pos_ready_to_send"])
        put("delivery.transfer_list", s["transfers_to_move"])
        put("delivery.receiving_list", s["pos_waiting_delivery"])
        put("delivery.discrepancy_list", s["open_discrepancies"] + _open_variances(user))
        if loc:
            put("inventory.adjustment_list", _count(
                "SELECT COUNT(*) AS n FROM stock_adjustments WHERE status = 'pending' AND location_id = :l", l=loc))
    elif role == "warehouse_staff":
        put("delivery.receiving_list", s["pos_waiting_delivery"])
        put("delivery.transfer_list", s["assigned_transfers"])
    elif role == "shop_staff":
        put("delivery.delivery_list", s["incoming_deliveries"])
    return out
