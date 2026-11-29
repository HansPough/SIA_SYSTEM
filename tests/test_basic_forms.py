"""Guards for the plain-forms clean-up: optional notes and remarks boxes stay out of the creation forms,
and buttons stay text-only. Rules that need a reason (reject, void, cancel, dismiss, drop, a short line)
are not in this list on purpose."""
import os
import re
import unittest

TEMPLATES = os.path.join(os.path.dirname(__file__), "..", "app", "templates")

NO_REMARKS_BOX = [
    "requisition/rf_new.html", "purchasing/ref_new.html", "inventory/count_sheet.html",
    "inventory/adjustment_new.html", "inventory/issue_new.html", "delivery/transfer_assign.html",
    "delivery/receiving_check.html", "delivery/delivery_receive.html",
]


def read(name):
    with open(os.path.join(TEMPLATES, name), encoding="utf-8") as f:
        return f.read()


class PlainFormTests(unittest.TestCase):
    def test_creation_forms_have_no_optional_remarks_box(self):
        for name in NO_REMARKS_BOX:
            self.assertNotIn("'remarks'", read(name), name)
            self.assertNotIn('name="remarks"', read(name), name)

    def test_the_count_sheet_and_the_adjustment_form_have_no_per_row_note(self):
        self.assertNotIn("item_note", read("inventory/count_sheet.html"))
        self.assertNotIn("item_remarks", read("inventory/adjustment_new.html"))

    def test_a_sale_has_no_optional_customer_name(self):
        self.assertNotIn("customer_name", read("inventory/issue_new.html"))
        self.assertIn("document_ref", read("inventory/issue_new.html"))     # the e-invoice number stays

    def test_the_fields_a_rule_needs_are_still_there(self):
        self.assertIn("void_reason", read("inventory/issue_detail.html"))
        self.assertIn("remarks", read("inventory/adjustment_review.html"))   # review remarks
        self.assertIn("dispatch_note", read("delivery/transfer_new.html"))   # why a line is short
        self.assertIn("reason", read("purchasing/ref_cancel.html"))
        self.assertIn("reason", read("purchasing/alert_dismiss.html"))

    def test_no_template_puts_an_icon_in_a_button(self):
        for root, _dirs, files in os.walk(TEMPLATES):
            for f in files:
                if f.endswith(".html"):
                    path = os.path.join(root, f)
                    with open(path, encoding="utf-8") as fh:
                        text = fh.read()
                    self.assertIsNone(re.search(r"icon\(['\"]", text), path)


if __name__ == "__main__":
    unittest.main()
