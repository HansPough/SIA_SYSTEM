"""The progress strip: every process shows the same kind of strip, worked out from its status."""
import unittest

from app import progress


def states(doc_type, status):
    f = progress.flow(doc_type, status)
    return None if f is None else [s["state"] for s in f["steps"]]


class ProgressStripTests(unittest.TestCase):
    def test_a_requisition_moves_from_draft_to_closed(self):
        self.assertEqual(states("RF", "draft"), ["current", "todo", "todo", "todo"])
        self.assertEqual(states("RF", "open"), ["done", "current", "todo", "todo"])
        self.assertEqual(states("RF", "partially_delivered"), ["done", "done", "current", "todo"])
        self.assertEqual(set(states("RF", "closed")), {"done"})

    def test_a_po_starts_approved_and_waits_to_be_sent(self):
        self.assertEqual(states("PO", "draft"), ["done", "current", "todo", "todo"])
        self.assertEqual(states("PO", "sent"), ["done", "done", "current", "todo"])
        self.assertEqual(states("PO", "partially_received"), ["done", "done", "current", "todo"])
        self.assertEqual(set(states("PO", "received")), {"done"})

    def test_a_transfer_goes_through_five_steps(self):
        self.assertEqual([s["label"] for s in progress.flow("TS", "draft")["steps"]],
                         ["Draft", "Assigned", "Loaded", "In transit", "Delivered"])
        self.assertEqual(states("TS", "in_transit"), ["done", "done", "done", "current", "todo"])
        self.assertEqual(set(states("TS", "delivered")), {"done"})
        self.assertEqual(set(states("TS", "delivered_with_variance")), {"done"})

    def test_adjustments_and_discrepancies(self):
        self.assertEqual(states("ADJ", "pending"), ["done", "current", "todo"])
        self.assertEqual(set(states("ADJ", "approved")), {"done"})
        self.assertEqual(states("DR", "open"), ["current", "todo", "todo"])
        self.assertEqual(states("DR", "follow_up"), ["done", "current", "todo"])
        self.assertEqual(set(states("DR", "resolved")), {"done"})

    def test_a_cancelled_or_rejected_document_has_no_strip(self):
        for doc, status in (("RF", "cancelled"), ("PO", "cancelled"), ("TS", "cancelled"), ("ADJ", "rejected")):
            self.assertIsNone(progress.flow(doc, status), (doc, status))
        self.assertIsNone(progress.flow("NOPE", "open"))

    def test_the_line_under_the_strip_is_a_status_not_an_instruction(self):
        f = progress.flow("PO", "draft")
        self.assertTrue(f["plain"])
        self.assertEqual(f["next"], "Ready to send to the supplier.")

    def test_every_status_has_a_line(self):
        for doc, (_labels, current) in progress.FLOWS.items():
            for status in current:
                self.assertTrue(progress.flow(doc, status)["next"], (doc, status))


if __name__ == "__main__":
    unittest.main()
