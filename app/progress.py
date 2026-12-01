"""Where a document is on its way: the steps, which are done, which one is current.

The REF has its own, richer version (purchasing_ops.ref_flow). Every other process uses the steps below,
worked out from the status alone. A cancelled or rejected document has no path any more, so it has no strip.
"""

# step labels, and for each status the index of the current step (len(steps) means everything is done)
FLOWS = {
    "RF": (("RF", "Open", "Delivering", "Closed"),
           {"draft": 0, "open": 1, "partially_delivered": 2, "closed": 4}),
    "PO": (("Approved", "Sent", "Receiving", "Received"),
           {"draft": 1, "sent": 2, "partially_received": 2, "received": 4}),
    "TS": (("Draft", "Assigned", "Loaded", "In transit", "Delivered"),
           {"draft": 0, "assigned": 1, "loaded": 2, "in_transit": 3, "delivered": 5, "delivered_with_variance": 5}),
    "ADJ": (("Submitted", "Review", "Done"),
            {"pending": 1, "approved": 3}),
    "DR": (("Open", "Follow-up", "Resolved"),
           {"open": 0, "follow_up": 1, "resolved": 3}),
}

NEXT = {
    ("RF", "draft"): "Not submitted yet.",
    ("RF", "open"): "Waiting for the warehouse.",
    ("RF", "partially_delivered"): "Part of it has been delivered.",
    ("RF", "closed"): "Delivered.",
    ("PO", "draft"): "Ready to send to the supplier.",
    ("PO", "sent"): "Waiting for the delivery.",
    ("PO", "partially_received"): "Part of it has arrived.",
    ("PO", "received"): "Everything has arrived.",
    ("TS", "draft"): "Waiting for a driver and vehicle.",
    ("TS", "assigned"): "Waiting to be loaded.",
    ("TS", "loaded"): "Waiting to be released.",
    ("TS", "in_transit"): "On the way to the shop.",
    ("TS", "delivered"): "Delivered.",
    ("TS", "delivered_with_variance"): "Delivered. Some items did not match.",
    ("ADJ", "pending"): "Waiting for the manager's decision.",
    ("ADJ", "approved"): "Stock has been adjusted.",
    ("DR", "open"): "Waiting to be looked at.",
    ("DR", "follow_up"): "Being followed up.",
    ("DR", "resolved"): "Resolved.",
}


def flow(doc_type, status):
    """{"steps": [{"label", "state"}], "next": str} or None when the status has no path (cancelled, rejected)."""
    spec = FLOWS.get(doc_type)
    if spec is None or status not in spec[1]:
        return None
    labels, current = spec
    cur = current[status]
    steps = [{"label": label, "state": "done" if i < cur else "current" if i == cur else "todo"}
             for i, label in enumerate(labels)]
    return {"steps": steps, "next": NEXT.get((doc_type, status)), "plain": True}    # a status, not an instruction
