"""Click-through tests for Module 3 (Purchasing): alerts, REF, RFQ, quotations, approvals,
purchase orders and suppliers. Uses the same in-memory SQLite copy as the other tests.
"""
import datetime as dt
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from app import create_app
from app import inventory_service as inv
from sqlite_schema import SqliteBackend

WH, SHOP = 1, 2
A, B = 1, 2
SUP_A, SUP_B = 1, 2          # Sup A is a regular supplier with agreed prices



def _read_template(name):
    with open(os.path.join(os.path.dirname(__file__), "..", "app", "templates", name), encoding="utf-8") as f:
        return f.read()

class Base(unittest.TestCase):
    def setUp(self):
        self.be = SqliteBackend()
        inv.set_backend(self.be)
        inv._backend_supports_locking = False
        b = self.be
        for code in ("owner", "shop_manager", "shop_staff", "warehouse_manager", "warehouse_staff"):
            b.execute("INSERT INTO roles (code, name) VALUES (:c, :c)", c=code)
        b.execute("INSERT INTO locations (code, name, loc_type) VALUES ('WH', 'Warehouse', 'warehouse')")
        b.execute("INSERT INTO locations (code, name, loc_type) VALUES ('SHOP', 'Shop', 'shop')")
        for name, role, loc in (("owner", "owner", None), ("whmgr", "warehouse_manager", WH),
                                ("whstaff", "warehouse_staff", WH), ("shopmgr", "shop_manager", SHOP),
                                ("shopstaff", "shop_staff", SHOP)):
            b.execute("INSERT INTO users (username, full_name, role_id, location_id) VALUES (:u, :u, "
                      "(SELECT id FROM roles WHERE code = :r), :l)", u=name, r=role, l=loc)
        self.uid = {r["username"]: r["id"] for r in b.all("SELECT id, username FROM users")}
        b.execute("INSERT INTO items (item_code, item_name, brand) VALUES ('TIR-0001', 'ANSU 12R22.5 18PR AL505', 'ANSU')")
        b.execute("INSERT INTO items (item_code, item_name, brand) VALUES ('TIR-0002', 'RODEO 1200R20 20PR RT201', 'RODEO')")
        b.execute("INSERT INTO item_location_settings (item_id, location_id, rop, max_level, lead_time_days) VALUES (1, 1, 8, 33, 20)")
        b.execute("INSERT INTO item_location_settings (item_id, location_id, rop, max_level, lead_time_days) VALUES (2, 1, 5, 17, 20)")
        inv.change_stock(A, WH, 3, "opening")          # below ROP 8 -> suggested 30
        # B has no stock -> shortage, suggested 17
        b.commit()

        b.execute("INSERT INTO suppliers (supplier_name, contact_person, email, is_regular) "
                  "VALUES ('Sup A', 'Ana', 'ana@supa.test', 1)")
        b.execute("INSERT INTO suppliers (supplier_name, contact_person, email, is_regular) "
                  "VALUES ('Sup B', 'Ben', 'ben@supb.test', 0)")
        b.execute("INSERT INTO supplier_items (supplier_id, item_id, agreed_price, valid_from, valid_to) "
                  "VALUES (1, 1, 10.00, '2026-01-01', NULL)")
        b.execute("INSERT INTO supplier_items (supplier_id, item_id, agreed_price, valid_from, valid_to) "
                  "VALUES (1, 2, 20.00, '2026-01-01', NULL)")

        # a shop RF still waiting for B, so a shortage line can point at it
        b.execute("INSERT INTO requisitions (rf_no, shop_id, warehouse_id, status, requested_by) "
                  "VALUES ('RF-2026-9001', 2, 1, 'open', (SELECT id FROM users WHERE username = 'shopmgr'))")
        b.execute("INSERT INTO requisition_items (rf_id, item_id, qty_requested) VALUES (1, 2, 4)")

        b.execute("INSERT INTO notifications (notif_type, location_id, status) VALUES ('restock', 1, 'active')")
        b.execute("INSERT INTO notification_items (notification_id, item_id, current_qty, rop, suggested_qty, reason) "
                  "VALUES (1, 1, 3, 8, 30, 'below_rop')")
        b.execute("INSERT INTO notification_items (notification_id, item_id, current_qty, rop, suggested_qty, reason) "
                  "VALUES (1, 2, 0, 5, 17, 'shortage')")
        b.commit()

        self.app = create_app()
        self.app.config["TESTING"] = True
        self.app.config["DEV_LOGIN"] = True
        self.app.config["MASK_SUPPLIERS"] = False   # most tests read supplier names; masking has its own tests
        self.c = self.app.test_client()

    def login(self, name):
        self.c.get("/dev/user/%d" % self.uid[name])
        self.who = name

    def flashes(self, resp):
        return re.findall(r'class="flash [a-z]+">([^<]*)<', resp.get_data(as_text=True))

    def make_ref(self, submit=True, item=A, qty=5, reason="below_rop", alert_id=1, approved=True):
        """A submitted REF. By default the owner has approved it too (the usual starting point for
        everything after the REF); pass approved=False for a REF still waiting for the owner."""
        data = {"remarks": "test", "item_id[]": [str(item)], "qty_requested[]": [str(qty)],
                "reason[]": [reason], "action": "submit_ref" if submit else "save_draft"}
        if alert_id:
            data["alert_id"] = str(alert_id)
        self.login("whmgr")
        r = self.c.post("/purchasing/ref/new", data=data)
        if submit and approved:
            self.owner_approves_ref(self.ref_id())
            self.login("whmgr")
        return r

    def ref_id(self):
        return self.be.one("SELECT id FROM replenishments ORDER BY id DESC LIMIT 1")["id"]

    def line_ids(self, ref_id):
        return {r["item_id"]: r["id"] for r in
                self.be.all("SELECT id, item_id FROM replenishment_items WHERE ref_id = :r", r=ref_id)}

    def qid(self, supplier):
        return self.be.one("SELECT id FROM quotations WHERE supplier_id = :s ORDER BY id DESC LIMIT 1", s=supplier)["id"]

    def compare_get(self, ref_id):
        """The compare screen is the owner's. Whoever was logged in carries on afterwards."""
        who = getattr(self, "who", "whmgr")
        self.login("owner")
        r = self.c.get("/purchasing/ref/%d/compare" % ref_id)
        self.login(who)
        return r

    def compare_post(self, ref_id, **kw):
        who = getattr(self, "who", "whmgr")
        self.login("owner")
        r = self.c.post("/purchasing/ref/%d/compare" % ref_id, **kw)
        self.login(who)
        return r

    def choose(self, ref_id, **choices):
        """The owner picks a supplier per item; every supplier picked gets its PO straight away."""
        ids = self.line_ids(ref_id)
        data = {"choice_%d" % ids[int(item)]: c for item, c in choices.items()}
        return self.compare_post(ref_id, data=data, follow_redirects=True)

    def pending_choice(self, ref_id, **choices):
        """An older-style submission still waiting for a decision (made before the owner chose directly)."""
        from app import purchasing_ops as pur
        ids = self.line_ids(ref_id)
        owner = {"id": self.uid["owner"], "role": "owner", "location_id": None}
        pur.submit_choices(owner, ref_id, {ids[int(i)]: (c if isinstance(c, tuple) else (c, "")) for i, c in choices.items()})
        self.be.commit()

    def pending_data(self, ref_id, data):
        """Like pending_choice, from posted form data ({"choice_<line id>": choice})."""
        from app import purchasing_ops as pur
        owner = {"id": self.uid["owner"], "role": "owner", "location_id": None}
        pur.submit_choices(owner, ref_id, {int(k[len("choice_"):]): (v, "") for k, v in data.items()})
        self.be.commit()

    def page_as(self, who, url):
        """GET a page as someone else; whoever was logged in carries on afterwards."""
        was = getattr(self, "who", "whmgr")
        self.login(who)
        page = self.c.get(url).get_data(as_text=True)
        self.login(was)
        return page

    def approve(self, decision="approve", remarks="ok"):
        """Decide the latest approval if it is still waiting; otherwise it was decided when the owner chose."""
        row = self.be.one("SELECT id, decision FROM purchase_approvals ORDER BY id DESC LIMIT 1")
        if row is None or row["decision"] != "pending":
            return None
        who = getattr(self, "who", "whmgr")
        self.login("owner")
        r = self.c.post("/purchasing/approvals/%d" % row["id"], data={"decision": decision, "remarks": remarks})
        self.login(who)
        return r

    def owner_approves_ref(self, ref_id, remarks=""):
        self.login("owner")
        return self.c.post("/purchasing/ref/%d" % ref_id, data={"action": "approve_ref", "remarks": remarks})

    def send_rfq(self, ref_id, suppliers=(SUP_A, SUP_B)):
        # The owner approves the REF before any RFQ goes out; most tests are about what happens next.
        if self.be.one("SELECT status FROM replenishments WHERE id = :i", i=ref_id)["status"] == "pending_owner":
            self.owner_approves_ref(ref_id)
        self.login("whmgr")
        return self.c.post("/purchasing/ref/%d/rfq/new" % ref_id,
                           data={"supplier_ids[]": [str(s) for s in suppliers],
                                 "reply_deadline": (dt.date.today() + dt.timedelta(days=14)).isoformat(),
                                 "terms": "30 days"})

    def quote(self, ref_id, supplier=SUP_A, lines=None, **extra):
        """lines: list of (item_id, qty, price, lead). Defaults to the REF's own items."""
        ids = self.line_ids(ref_id)
        if lines is None:
            lines = []
            for item_id in ids:
                lines.append((item_id, 5, "10.00", 7) if item_id == A else (item_id, 2, "20.00", 7))
        data = {"supplier_id": str(supplier), "quotation_date": "2026-11-01",
                "ref_item_id[]": [str(ids[i]) for i, _q, _p, _l in lines],
                "qty_offered[]": [str(q) for _i, q, _p, _l in lines],
                "unit_price[]": [p for _i, _q, p, _l in lines],
                "lead_time_days[]": [str(lead) for _i, _q, _p, lead in lines]}
        data.update(extra)
        self.login("whmgr")
        return self.c.post("/purchasing/ref/%d/quotation/new" % ref_id, data=data)

    def choose_offer(self, ref_id, supplier=SUP_A, basis="quotation", pending=False):
        """Per-item choices: everything this supplier offers, other lines keep open. The owner chooses and the
        PO is created, or with pending=True an older-style submission is left waiting for a decision."""
        if basis == "quotation":
            q = self.be.one("SELECT id FROM quotations WHERE supplier_id = :s ORDER BY id DESC LIMIT 1", s=supplier)
            offered = {r["replenishment_item_id"] for r in self.be.all(
                "SELECT replenishment_item_id FROM quotation_items WHERE quotation_id = :q AND qty_offered > 0",
                q=q["id"])}
            key = "q:%d" % q["id"]
        else:
            offered = None
            key = "a:%d" % supplier
        data = {}
        for r in self.be.all("SELECT id FROM replenishment_items WHERE ref_id = :r", r=ref_id):
            if offered is None or r["id"] in offered:
                data["choice_%d" % r["id"]] = key
            else:
                data["choice_%d" % r["id"]] = "open"
        if pending:
            from app import purchasing_ops as pur
            owner = {"id": self.uid["owner"], "role": "owner", "location_id": None}
            pur.submit_choices(owner, ref_id, {int(k[len("choice_"):]): (v, "") for k, v in data.items()})
            self.be.commit()
            return None
        return self.compare_post(ref_id, data=data)

    def compare_quote(self, ref_id, supplier=SUP_A, pending=False):
        return self.choose_offer(ref_id, supplier, "quotation", pending)

    def compare_agreed(self, ref_id, supplier=SUP_A, pending=False):
        return self.choose_offer(ref_id, supplier, "agreed_price", pending)

    def approval_id(self):
        return self.be.one("SELECT id FROM purchase_approvals ORDER BY id DESC LIMIT 1")["id"]


class AlertTests(Base):
    def test_a_manual_reason_is_kept_on_the_ref_line(self):
        self.make_ref(reason="manual", approved=False)
        self.assertEqual(self.be.one("SELECT reason FROM replenishment_items")["reason"], "manual")
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/new").get_data(as_text=True)
        self.assertIn('value="manual"', page)


    def test_restock_alert_pages_and_scope(self):
        self.login("whmgr")
        page = self.c.get("/purchasing/alerts").get_data(as_text=True)
        self.assertIn("ALT-0001", page)
        detail = self.c.get("/purchasing/alerts/1").get_data(as_text=True)
        self.assertIn("ANSU 12R22.5 18PR AL505", detail)
        self.assertIn("30", detail)                  # 3 available, ROP 8, suggested 30
        for who in ("owner", "shopmgr", "whstaff"):
            self.login(who)
            self.assertEqual(self.c.get("/purchasing/alerts").status_code, 403)
            self.assertEqual(self.c.get("/purchasing/alerts/1").status_code, 403)

    def test_ref_from_alert_is_prefilled_and_submitting_removes_only_its_items(self):
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/new?alert_id=1").get_data(as_text=True)
        self.assertIn("ANSU 12R22.5 18PR AL505", page)
        self.assertIn('value="30"', page)
        r = self.make_ref(qty=30, approved=False)
        self.assertEqual(r.status_code, 302)
        ref = self.be.one("SELECT * FROM replenishments")
        self.assertEqual((ref["status"], ref["warehouse_id"], ref["notification_id"]), ("pending_owner", WH, 1))
        self.assertIsNotNone(ref["submitted_at"])
        # B is not on this REF, so it stays on the alert for the next order
        alert = self.be.one("SELECT status, closed_by FROM notifications WHERE id = 1")
        self.assertEqual((alert["status"], alert["closed_by"]), ("active", None))
        left = self.be.all("SELECT item_id FROM notification_items WHERE notification_id = 1")
        self.assertEqual([r["item_id"] for r in left], [B])
        self.assertEqual(ref["ref_no"], "REF-%d-0001" % __import__("datetime").date.today().year)

    def test_ref_covering_every_alert_item_completes_the_alert(self):
        self.login("whmgr")
        r = self.c.post("/purchasing/ref/new", data={
            "remarks": "both lines", "alert_id": "1",
            "item_id[]": [str(A), str(B)], "qty_requested[]": ["30", "17"],
            "reason[]": ["below_rop", "shortage"], "action": "submit_ref"})
        self.assertEqual(r.status_code, 302)
        alert = self.be.one("SELECT status, closed_by FROM notifications WHERE id = 1")
        self.assertEqual((alert["status"], alert["closed_by"]), ("completed", self.uid["whmgr"]))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM notification_items WHERE notification_id = 1")["n"], 0)

    def test_draft_keeps_alert_active_until_submitted(self):
        r = self.make_ref(submit=False)
        self.assertEqual(r.status_code, 302)
        ref = self.be.one("SELECT * FROM replenishments")
        self.assertEqual((ref["status"], ref["submitted_at"]), ("draft", None))
        self.assertEqual(self.be.one("SELECT status FROM notifications WHERE id = 1")["status"], "active")
        self.login("whmgr")
        detail = self.c.get("/purchasing/ref/%d" % ref["id"]).get_data(as_text=True)
        self.assertIn("Sign &amp; submit REF", detail)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM document_signatures")["n"], 0)    # draft: unsigned
        self.c.post("/purchasing/ref/%d" % ref["id"], data={"action": "submit_ref"})
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "pending_owner")
        sig = self.be.one("SELECT * FROM document_signatures")
        self.assertEqual((sig["doc_type"], sig["slot"], sig["signer_name"]), ("REF", "prepared_by", "whmgr"))
        self.assertEqual(self.be.one("SELECT status FROM notifications WHERE id = 1")["status"], "active")
        left = self.be.all("SELECT item_id FROM notification_items WHERE notification_id = 1")
        self.assertEqual([r["item_id"] for r in left], [B])

    def test_ref_progress_is_one_items_table_not_boxes(self):
        self.make_ref()
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/1").get_data(as_text=True)
        progress = page[page.index("<h2>Progress</h2>"):page.index("<h2>RFQs and quotations</h2>")]
        self.assertIn('<table class="data">', progress)
        for heading in ("Item", "Requested", "Still open", "Ordered", "Received", "For RF"):
            self.assertIn(">%s<" % heading, progress)
        self.assertIn("TIR-0001", progress)
        self.assertNotIn('class="side-item"', page)

    def test_shortage_line_links_the_waiting_rf(self):
        self.make_ref(item=B, qty=4, reason="shortage")
        line = self.be.one("SELECT * FROM replenishment_items")
        self.assertEqual((line["reason"], line["rf_id"]), ("shortage", 1))

    def test_cancel_needs_reason_and_is_blocked_later(self):
        self.make_ref(submit=True)
        ref_id = self.ref_id()
        self.login("whmgr")
        r = self.c.post("/purchasing/ref/%d/cancel" % ref_id, data={"cancel_reason": ""})
        self.assertEqual(r.status_code, 200)
        self.assertIn("reason is required", " ".join(self.flashes(r)))
        r = self.c.post("/purchasing/ref/%d/cancel" % ref_id, data={"cancel_reason": "raised twice"})
        self.assertEqual(r.status_code, 302)
        row = self.be.one("SELECT * FROM replenishments WHERE id = :r", r=ref_id)
        self.assertEqual((row["status"], row["cancel_reason"]), ("cancelled", "raised twice"))

    def test_cancelling_a_ref_returns_its_items_to_the_restock_alert(self):
        """An RF-shortage line goes back on the alert while its RF waits, so the need is not lost."""
        self.make_ref(item=B, qty=4, reason="shortage")
        ref_id = self.ref_id()
        self.login("whmgr")
        r = self.c.post("/purchasing/ref/%d/cancel" % ref_id, data={"cancel_reason": "shop changed the order"})
        self.assertEqual(r.status_code, 302)
        rows = self.be.all("SELECT item_id, reason FROM notification_items WHERE notification_id = 1 "
                           "ORDER BY item_id")
        self.assertEqual([(x["item_id"], x["reason"]) for x in rows],
                         [(A, "below_rop"), (B, "shortage")])
        self.assertEqual(self.be.one("SELECT status FROM notifications WHERE id = 1")["status"], "active")

    def test_owner_cannot_create_and_shop_cannot_see(self):
        self.login("owner")
        self.assertEqual(self.c.get("/purchasing/ref/new").status_code, 403)
        self.login("shopmgr")
        self.assertEqual(self.c.get("/purchasing/ref").status_code, 403)
        self.assertEqual(self.c.get("/purchasing/ref/new").status_code, 403)


class RfqQuotationTests(Base):
    def test_reply_deadline_cannot_be_before_today(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.login("whmgr")
        past = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        r = self.c.post("/purchasing/ref/%d/rfq/new" % ref_id,
                        data={"supplier_ids[]": [str(SUP_A)], "reply_deadline": past, "terms": ""})
        self.assertEqual(r.status_code, 200)
        self.assertIn("cannot be in the past", " ".join(self.flashes(r)))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM rfqs")["n"], 0)


    def test_rfq_goes_to_chosen_suppliers_once(self):
        self.make_ref()
        ref_id = self.ref_id()
        r = self.send_rfq(ref_id)
        self.assertEqual(r.status_code, 302)
        rfq = self.be.one("SELECT * FROM rfqs")
        self.assertEqual(rfq["status"], "sent")
        self.assertIsNotNone(rfq["sent_at"])
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM rfq_suppliers")["n"], 2)
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "rfq_sent")
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        # one block for the RFQ with both suppliers inside it, each fact in its own column
        self.assertEqual(page.count('<span class="rr-no">%s</span>' % rfq["rfq_no"]), 1)
        for column in ("Supplier", "Status", "Sent", "Replied", "Items", "Quote", "Actions"):
            self.assertIn('scope="col"', page)
            self.assertIn(">%s</th>" % column, page)
        self.assertIn("Sup A", page)
        self.assertIn("Sup B", page)
        # a second round is allowed while items still have no supplier (see SplitOrderingTests); once
        # nothing is left to ask about, it is refused (legacy dropped rows still count)
        self.be.execute("UPDATE replenishment_items SET qty_dropped = qty_requested, dropped_reason = 'no longer needed'")
        self.be.commit()
        r = self.send_rfq(ref_id)
        self.assertEqual(r.status_code, 200)
        self.assertIn("nothing left to ask suppliers about", " ".join(self.flashes(r)))

    def test_rfq_page_shows_the_round_progress_and_the_reply_tax_terms(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d/rfq/1" % ref_id).get_data(as_text=True)
        for step in ("Sent", "Replies", "Supplier choice"):
            self.assertIn("<span>%s</span>" % step, page)
        self.assertIn("0 of 2 suppliers have replied", page)
        self.assertIn("30 days", self.c.get("/documents/RFQ/1").get_data(as_text=True))
        quote = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).get_data(as_text=True)
        self.assertIn("data-quote-summary", quote)
        self.assertIn("Prices are VAT-exclusive", quote)
        self.assertIn("data-quote-vat-label", quote)
        self.assertIn('name="vat_mode"', quote)
        self.assertIn(">12%</strong>", quote)

    def test_quotation_total_and_replacement(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        r = self.quote(ref_id)
        self.assertEqual(r.status_code, 302)
        q = self.be.one("SELECT * FROM quotations")
        self.assertAlmostEqual(float(q["total_amount"]), 50.0, places=2)     # 5*10 (REF has item A only)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotation_items")["n"], 1)
        self.assertIsNotNone(self.be.one("SELECT replied_at FROM rfq_suppliers WHERE supplier_id = 1")["replied_at"])
        # same supplier again replaces the quotation
        self.quote(ref_id, lines=[(A, 3, "10.00", 5)])
        self.assertAlmostEqual(float(self.be.one("SELECT total_amount FROM quotations")["total_amount"]), 30.0, places=2)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotation_items")["n"], 1)

    def test_quotation_page_lists_every_supplier_and_fills_agreed_prices(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id, suppliers=(SUP_B,))          # only B was recorded as sent
        self.login("whmgr")
        html = self.c.get("/purchasing/ref/%d/quotation/new" % ref_id).get_data(as_text=True)
        self.assertIn("Sup A", html)                        # every active supplier is listed
        self.assertIn("Sup B", html)
        self.assertIn("Sent this RFQ", html)
        # B has no agreed prices, so A (the regular supplier) is not selected; asking
        # for A explicitly fills its agreed price for item A into the form.
        html = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).get_data(as_text=True)
        self.assertRegex(html, r'name="unit_price\[\]"[^>]*value="10\.00"')
        # a saved reply is shown as the supplier's own answer in the same box
        self.quote(ref_id, supplier=SUP_A, lines=[(A, 5, "11.00", 2)])
        html = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).get_data(as_text=True)
        self.assertIn('value="11.00"', html)
        self.assertNotIn('value="10.00"', html)

    def test_a_later_round_loads_the_last_reply_and_replaces_its_price(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, lines=[(A, 5, "12.00", 7)])
        first_q = self.be.one("SELECT id FROM quotations")["id"]
        self.send_rfq(ref_id, suppliers=(SUP_A,))                 # round 2 for the still-open item
        round2 = self.be.one("SELECT rfq_no FROM rfqs ORDER BY id DESC LIMIT 1")["rfq_no"]
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d"
                          % (ref_id, SUP_A)).get_data(as_text=True)
        self.assertIn('value="12.00"', page)                      # the round-1 reply is loaded
        self.assertIn(round2, page)
        # re-quoting the item supersedes the older line and its price
        self.quote(ref_id, lines=[(A, 5, "9.50", 3)])
        second_q = self.be.one("SELECT id FROM quotations ORDER BY id DESC LIMIT 1")["id"]
        self.assertNotEqual(first_q, second_q)
        old = self.be.one("SELECT superseded_at FROM quotation_items WHERE quotation_id = :q", q=first_q)
        new = self.be.one("SELECT superseded_at FROM quotation_items WHERE quotation_id = :q", q=second_q)
        self.assertIsNotNone(old["superseded_at"])
        self.assertIsNone(new["superseded_at"])
        self.assertAlmostEqual(float(self.be.one("SELECT total_amount FROM quotations WHERE id = :q",
                                                 q=first_q)["total_amount"]), 0.0, places=2)
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertIn('rr-state is-muted">Replaced', page)
        self.login("whmgr")
        compare = self.compare_get(ref_id).get_data(as_text=True)
        self.assertIn("9.50", compare)
        self.assertNotIn("12.00", compare)

    def test_a_stale_rfq_id_is_rejected_before_saving_a_reply(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id, suppliers=(SUP_A,))
        first_rfq_id = self.be.one("SELECT id FROM rfqs ORDER BY id DESC LIMIT 1")["id"]
        self.send_rfq(ref_id, suppliers=(SUP_B,))
        ids = self.line_ids(ref_id)
        self.login("whmgr")

        response = self.c.post("/purchasing/ref/%d/quotation/new" % ref_id, data={
            "rfq_id": str(first_rfq_id), "supplier_id": str(SUP_B),
            "quotation_date": "2026-11-01", "ref_item_id[]": [str(ids[A])],
            "qty_offered[]": ["5"], "unit_price[]": ["10.00"], "lead_time_days[]": ["3"],
            "action": "save_quotation"})

        self.assertIn("This RFQ is no longer available", response.get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotations")["n"], 0)
        self.assertIsNone(self.be.one(
            "SELECT supplier_id FROM rfq_suppliers WHERE rfq_id = :r AND supplier_id = :s",
            r=first_rfq_id, s=SUP_B))

    def test_quotation_reloads_a_saved_reply(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, lines=[(A, 3, "12.34", 4)])
        self.login("whmgr")
        html = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).get_data(as_text=True)
        self.assertIn('value="12.34"', html)
        self.assertIn('value="3"', html)

    def test_quotation_accepts_a_reply_from_a_supplier_not_on_the_rfq(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.login("whmgr")
        r = self.c.get("/purchasing/ref/%d/quotation/new" % ref_id)
        self.assertEqual(r.status_code, 302)                      # no RFQ yet
        self.send_rfq(ref_id, suppliers=(SUP_B,))
        r = self.quote(ref_id, supplier=SUP_A)                    # replied, but not recorded as sent
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotations")["n"], 1)
        row = self.be.one("SELECT sent_at, replied_at FROM rfq_suppliers WHERE supplier_id = 1")
        self.assertIsNone(row["sent_at"])
        self.assertIsNotNone(row["replied_at"])

    def test_quotation_rejects_zero_or_negative_price(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        for bad in ("-5", "0", "0.00"):
            r = self.quote(ref_id, lines=[(A, 2, bad, 3)])
            self.assertEqual(r.status_code, 200, bad)
            self.assertIn("enter the unit price", " ".join(self.flashes(r)), bad)
            self.assertIn("set its quantity to 0", " ".join(self.flashes(r)), bad)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotations")["n"], 0)

    def test_an_expired_quotation_falls_back_to_the_agreed_price(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, lines=[(A, 5, "12.00", 7)], valid_until="2026-11-02")
        self.be.execute("UPDATE quotations SET valid_until = '2020-01-01'")
        self.be.commit()
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        qid = self.be.one("SELECT id FROM quotations")["id"]
        self.assertNotIn('value="q:%d"' % qid, page)         # expired: replaced by the agreed price
        self.assertIn('value="a:%d"' % SUP_A, page)
        self.assertIn("10.00", page)
        self.assertIn("Sup A (agreed price)", page)          # the summary keeps the tag
        r = self.compare_agreed(ref_id)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.be.one("SELECT basis FROM purchase_approvals")["basis"], "agreed_price")

    def test_choose_suppliers_puts_one_offer_per_supplier_and_takes_the_qty_from_the_ref(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id)
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        rid = self.line_ids(ref_id)[A]
        qid = self.be.one("SELECT id FROM quotations")["id"]
        self.assertNotIn("One offer for every item", page)
        self.assertNotIn('id="bulk-offer"', page)
        self.assertNotIn('value="a:%d"' % SUP_A, page)       # quoted it: no second agreed-price radio
        self.assertEqual(page.count('value="q:%d"' % qid), 1)
        self.assertNotIn('name="qty_%d"' % rid, page)        # the REF already fixes the quantity: no box to retype it
        self.assertIn('data-qty="5"', page)                  # the 5 still needed is what gets ordered
        self.assertIn("50.00", page)                         # 5 x 10.00 line subtotal
        self.assertIn("data-subtotal>50.00", page)           # the collapsed item summary keeps the total
        self.assertNotIn(">Record quotation</a>", page)      # the extra button is gone
        self.assertIn(">Create PO</button>", page)
        self.assertIn(">Back</a>", page)

    def test_the_ref_page_shows_each_next_step_once(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id)
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        head = page[page.index('<div class="page-head no-print">'):page.index("<h2>Progress</h2>")]
        self.assertNotIn('class="btn', head.split('<div class="doc-split">')[0])   # no buttons above the document
        bar = page[page.rindex('<div class="actions">'):]
        self.assertIn(">Ask more suppliers</a>", bar)
        self.assertNotIn(">Record quotation</a>", page)                          # the per-supplier button is the way in
        self.assertIn("Record reply", page)
        self.assertNotIn("Choose suppliers", page)                                # that one is the owner's
        owner = self.page_as("owner", "/purchasing/ref/%d" % ref_id)
        self.assertNotIn(">Choose suppliers</a>", owner)                          # replies are still open
        self.login("whmgr")
        rfq_id = self.be.one("SELECT id FROM rfqs ORDER BY id DESC LIMIT 1")["id"]
        self.c.post("/purchasing/ref/%d/rfq/%d/close" % (ref_id, rfq_id))
        owner = self.page_as("owner", "/purchasing/ref/%d" % ref_id)
        self.assertEqual(owner.count(">Choose suppliers</a>"), 1)
        self.assertNotIn("Record quotation", owner)

    def test_closing_replies_ends_the_reply_part_for_everyone(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        rfq_id = self.be.one("SELECT id FROM rfqs ORDER BY id DESC LIMIT 1")["id"]
        self.login("whmgr")
        r = self.c.post("/purchasing/ref/%d/rfq/%d/close" % (ref_id, rfq_id))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.be.one("SELECT status FROM rfqs WHERE id = :i", i=rfq_id)["status"], "closed")
        page = self.c.get("/purchasing/ref/%d/rfq/%d" % (ref_id, rfq_id)).get_data(as_text=True)
        self.assertIn("Replies closed", page)
        self.assertNotIn(">Record reply</a>", page)
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertNotIn(">Record quotation</a>", page)
        self.assertNotIn(">Close replies</button>", page)

    def test_the_reply_deadline_closes_the_reply_part_by_itself(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.be.execute("UPDATE rfqs SET reply_deadline = :d",
                        d=(dt.date.today() - dt.timedelta(days=1)).isoformat())
        self.be.commit()
        self.login("whmgr")
        r = self.c.get("/purchasing/ref/%d/quotation/new" % ref_id, follow_redirects=True)
        self.assertIn("Replies on this RFQ are closed", " ".join(self.flashes(r)))
        rfq_id = self.be.one("SELECT id FROM rfqs ORDER BY id DESC LIMIT 1")["id"]
        page = self.c.get("/purchasing/ref/%d/rfq/%d" % (ref_id, rfq_id)).get_data(as_text=True)
        self.assertIn("Replies closed", page)
        self.assertIsNone(self.be.one("SELECT id FROM quotations"))


class RfqDocumentTests(Base):
    """The RFQ is a real document: items, signature, PDF, one copy per supplier."""

    def rfq_id(self):
        return self.be.one("SELECT id FROM rfqs ORDER BY id DESC LIMIT 1")["id"]

    def two_item_ref(self, qa=20, qb=10):
        self.login("whmgr")
        self.c.post("/purchasing/ref/new", data={
            "remarks": "split", "item_id[]": [str(A), str(B)], "qty_requested[]": [str(qa), str(qb)],
            "reason[]": ["below_rop", "below_rop"], "action": "submit_ref"})
        self.send_rfq(self.ref_id())
        return self.ref_id()

    def setup_rfq(self, suppliers=(SUP_A, SUP_B)):
        self.make_ref()
        ref_id = self.ref_id()
        r = self.send_rfq(ref_id, suppliers=suppliers)
        return ref_id, self.rfq_id(), r

    def test_creating_an_rfq_signs_it_freezes_its_items_and_opens_its_page(self):
        ref_id, rfq_id, r = self.setup_rfq()
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/purchasing/ref/%d/rfq/%d" % (ref_id, rfq_id)))
        sig = self.be.one("SELECT * FROM document_signatures WHERE doc_type = 'RFQ'")
        self.assertEqual((sig["slot"], sig["signer_name"], sig["signer_role"]),
                         ("prepared_by", "whmgr", "warehouse_manager"))
        items = self.be.all("SELECT * FROM rfq_items WHERE rfq_id = :r", r=rfq_id)
        self.assertEqual([(i["item_id"], i["qty_requested"]) for i in items], [(A, 5)])
        page = self.c.get(r.headers["Location"]).get_data(as_text=True)
        self.assertIn("Request for Quotation", page)
        self.assertIn("ANSU 12R22.5", page)
        self.assertIn("Unit price", page)                           # laid out like the PO
        self.assertIn("Amount", page)
        self.assertNotIn('class="fill"', page)                      # no blank boxes
        self.assertNotIn("Lead time (days)", page)
        self.assertNotIn('class="doc-status"', page)                # no status badge on the document
        self.assertIn("/documents/RFQ/%d.pdf" % rfq_id, page)
        self.assertIn("Prepared by (Warehouse)", page)
        self.assertNotIn("Changed after signing", page)

    def test_the_rfq_pdf_is_a_pdf_and_a_supplier_copy_hides_the_other_suppliers(self):
        ref_id, rfq_id, _r = self.setup_rfq()
        r = self.c.get("/documents/RFQ/%d.pdf" % rfq_id)
        self.assertEqual(r.mimetype, "application/pdf")
        self.assertTrue(r.get_data().startswith(b"%PDF"))
        r = self.c.get("/documents/RFQ/%d.pdf?supplier=%d" % (rfq_id, SUP_B))
        self.assertEqual(r.mimetype, "application/pdf")
        self.assertIn("Sup-B", r.headers["Content-Disposition"])
        internal = self.c.get("/documents/RFQ/%d" % rfq_id).get_data(as_text=True)
        self.assertIn("Sup A, Sup B", internal)                      # internal copy lists everyone
        copy = self.c.get("/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_B)).get_data(as_text=True)
        self.assertIn("Sup B", copy)
        self.assertIn("Attn: Ben", copy)
        self.assertNotIn("Sup A", copy)                              # competitors are not named
        self.assertNotIn("Changed after signing", copy)             # a new addressee is not a change

    def test_the_rfq_page_tracks_replies_and_links_each_supplier_copy(self):
        ref_id, rfq_id, r = self.setup_rfq()
        url = r.headers["Location"]
        page = self.c.get(url).get_data(as_text=True)
        self.assertIn("0 of 2 suppliers have replied", page)
        self.assertIn("supplier=%d" % SUP_A, page)
        self.assertIn("Record reply", page)
        self.quote(ref_id, SUP_A)
        self.login("whmgr")
        page = self.c.get(url).get_data(as_text=True)
        self.assertIn("1 of 2 suppliers have replied", page)
        self.assertIn("Edit reply", page)
        self.assertIn("50.00", page)                                 # what Sup A quoted

    def test_only_this_warehouse_and_the_owner_can_see_an_rfq(self):
        ref_id, rfq_id, _r = self.setup_rfq()
        self.login("owner")
        self.assertEqual(self.c.get("/documents/RFQ/%d" % rfq_id).status_code, 200)
        self.assertEqual(self.c.get("/purchasing/ref/%d/rfq/%d" % (ref_id, rfq_id)).status_code, 200)
        self.login("shopmgr")
        self.assertEqual(self.c.get("/documents/RFQ/%d" % rfq_id).status_code, 404)
        self.assertIn(self.c.get("/purchasing/ref/%d/rfq/%d" % (ref_id, rfq_id)).status_code, (302, 403))
        self.login("whmgr")
        self.assertEqual(self.c.get("/purchasing/ref/%d/rfq/%d" % (ref_id + 50, rfq_id)).status_code, 404)

    def test_a_later_round_lists_only_the_items_that_were_still_open(self):
        ref_id = self.two_item_ref()
        first = self.rfq_id()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        self.choose(ref_id, **{str(A): "open", str(B): "q:%d" % self.qid(SUP_A)})
        self.approve()
        self.login("whmgr")
        self.c.post("/purchasing/ref/%d/rfq/new" % ref_id, data={"supplier_ids[]": [str(SUP_B)]})
        second = self.rfq_id()
        self.assertNotEqual(first, second)
        got = lambda rid: sorted(r["item_id"] for r in self.be.all(
            "SELECT item_id FROM rfq_items WHERE rfq_id = :r", r=rid))
        self.assertEqual(got(first), [A, B])
        self.assertEqual(got(second), [A])
        page = self.c.get("/documents/RFQ/%d" % second).get_data(as_text=True)
        self.assertIn("ANSU", page)
        self.assertNotIn("RODEO", page)

    def test_a_suppliers_copy_shows_the_unit_price_amount_and_total_they_quoted(self):
        ref_id = self.two_item_ref()
        rfq_id = self.rfq_id()
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 7), (B, 10, "20.00", 7)])
        self.login("whmgr")
        page = self.c.get("/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_A)).get_data(as_text=True)
        self.assertIn("10.00", page)
        self.assertIn("200.00", page)                                # amount: 20 x 10.00
        self.assertIn("400.00", page)                                # total: 200.00 + 10 x 20.00
        self.assertNotIn('class="doc-status"', page)
        self.assertNotIn("Offers ", page)
        r = self.c.get("/documents/RFQ/%d.pdf?supplier=%d" % (rfq_id, SUP_A))
        self.assertTrue(r.get_data().startswith(b"%PDF"))

    def test_a_copy_with_no_reply_and_the_internal_copy_show_dashes_not_zero_prices(self):
        ref_id, rfq_id, _r = self.setup_rfq()
        self.login("whmgr")
        for url in ("/documents/RFQ/%d" % rfq_id, "/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_A)):
            page = self.c.get(url).get_data(as_text=True)
            body = page[page.index('class="doc-items'):page.index("</table>")] if 'class="doc-items' in page else page
            self.assertNotIn("0.00", body, url)                      # nothing quoted yet: no fake 0.00
            self.assertIn("–", body, url)
            self.assertEqual(self.c.get(url.replace("/documents/RFQ/%d" % rfq_id, "/documents/RFQ/%d.pdf" % rfq_id)).mimetype,
                             "application/pdf")

    def test_a_short_offer_and_a_not_offered_item_are_labelled_on_the_copy(self):
        ref_id = self.two_item_ref()
        rfq_id = self.rfq_id()
        self.quote(ref_id, SUP_B, lines=[(A, 8, "12.00", 3)])        # offers 8 of 20 of A, nothing for B
        self.login("whmgr")
        page = self.c.get("/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_B)).get_data(as_text=True)
        self.assertIn("Offers 8 of 20", page)
        self.assertIn("Not offered", page)
        self.assertIn("96.00", page)                                 # amount for what is offered: 8 x 12.00

    def test_editing_a_reply_does_not_make_the_signed_rfq_look_changed(self):
        ref_id, rfq_id, _r = self.setup_rfq()
        self.quote(ref_id, SUP_A, lines=[(A, 5, "10.00", 7)])
        self.login("whmgr")
        before = self.c.get("/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_A)).get_data(as_text=True)
        self.quote(ref_id, SUP_A, lines=[(A, 5, "11.50", 7)])
        self.login("whmgr")
        after = self.c.get("/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_A)).get_data(as_text=True)
        self.assertIn("50.00", before)
        self.assertIn("57.50", after)
        self.assertNotIn("Changed after signing", after)             # the signature covers what was asked, not the price

    def test_an_rfq_from_before_rfq_items_existed_still_opens_and_can_be_signed(self):
        ref_id, rfq_id, _r = self.setup_rfq()
        self.be.execute("DELETE FROM rfq_items")
        self.be.execute("DELETE FROM document_signatures")
        self.be.commit()
        self.login("whmgr")
        page = self.c.get("/documents/RFQ/%d" % rfq_id).get_data(as_text=True)
        self.assertIn("ANSU", page)                                  # falls back to the REF's items
        self.assertIn("Not signed yet", page)
        r = self.c.post("/documents/RFQ/%d/sign" % rfq_id, data={"slot": "prepared_by"}, follow_redirects=True)
        self.assertIn("Signed: Prepared by (Warehouse)", r.get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM document_signatures")["n"], 1)

    def test_the_ref_page_has_a_stepper_and_links_to_the_rfq_document(self):
        ref_id, rfq_id, _r = self.setup_rfq()
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertIn('class="stepper"', page)
        self.assertIn('<li class="step current" aria-current="step"><span>Quotes</span></li>', page)
        self.assertIn("/purchasing/ref/%d/rfq/%d" % (ref_id, rfq_id), page)
        self.assertIn(">Open RFQ</a>", page)
        self.assertNotIn("/documents/RFQ/%d.pdf" % rfq_id, page)       # the PDF is on the RFQ page, not here
        self.assertEqual(page.count("Next:"), 1)

    def test_flow_steps_follow_the_ref_status(self):
        from app import purchasing_ops as pur
        base = {"pos": [], "rfq": None, "rfq_rows": [], "has_open": True}
        state = lambda status, **kw: [s["state"] for s in pur.ref_flow(dict(base, status=status, **kw))["steps"]]
        self.assertEqual(len(pur.FLOW_STEPS), 7)
        self.assertEqual(state("draft")[0], "current")
        self.assertEqual(state("pending_owner")[:3], ["done", "current", "todo"])        # owner approves the REF
        self.assertEqual(state("submitted")[:4], ["done", "done", "current", "todo"])    # then the RFQ
        self.assertEqual(state("rfq_sent", rfq={"id": 1})[:4], ["done", "done", "done", "current"])
        self.assertEqual(state("for_approval", rfq={"id": 1}, has_open=False)[4], "current")   # owner picks the PO
        self.assertEqual(set(state("closed")), {"done"})
        owner = pur.ref_flow(dict(base, status="pending_owner"), "owner")["next"]
        manager = pur.ref_flow(dict(base, status="pending_owner"), "warehouse_manager")["next"]
        self.assertIn("Approve or reject", owner)
        self.assertIn("Waiting for approval", manager)
        self.assertIsNone(pur.ref_flow(dict(base, status="cancelled")))

    def test_a_pressed_button_cannot_be_pressed_twice(self):
        js = self.c.get("/static/js/app.js").get_data(as_text=True)
        self.assertIn("is-loading", js)
        self.assertIn("data-submitting", js)
        self.assertNotIn("disabled = true", js)       # a disabled button would drop name=action from the request


class OwnerApprovesRefTests(Base):
    """Order of work: warehouse manager submits the REF -> owner approves it -> RFQ -> quotes ->
    owner decides the supplier (PO)."""

    def status(self):
        return self.be.one("SELECT status FROM replenishments ORDER BY id DESC LIMIT 1")["status"]

    def waiting_ref(self):
        self.make_ref(approved=False)
        return self.ref_id()

    def test_a_submitted_ref_waits_for_the_owner_and_cannot_get_an_rfq_yet(self):
        ref_id = self.waiting_ref()
        self.assertEqual(self.status(), "pending_owner")
        self.login("whmgr")
        r = self.c.post("/purchasing/ref/%d/rfq/new" % ref_id, data={"supplier_ids[]": [str(SUP_A)]})
        self.assertEqual(r.status_code, 200)
        self.assertIn("owner has not approved", " ".join(self.flashes(r)))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM rfqs")["n"], 0)
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertIn("Waiting for approval", page)
        self.assertNotIn("Create RFQ", page)                          # no RFQ button before approval
        self.assertNotIn("Choose suppliers", page)
        self.assertIn("Cancel REF", page)                             # but the manager can still withdraw it
        self.assertEqual(self.compare_get(ref_id).status_code, 302)   # sent back to the list

    def test_the_owner_approves_signs_and_the_manager_can_then_send_the_rfq(self):
        ref_id = self.waiting_ref()
        self.login("owner")
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertIn("Your decision", page)
        self.assertIn(">Approve &amp; sign</button>", page)
        r = self.c.post("/purchasing/ref/%d" % ref_id, data={"action": "approve_ref", "remarks": "go ahead"})
        self.assertEqual(r.status_code, 302)
        row = self.be.one("SELECT * FROM replenishments WHERE id = :i", i=ref_id)
        self.assertEqual((row["status"], row["owner_decided_by"], row["owner_remarks"]),
                         ("submitted", self.uid["owner"], "go ahead"))
        slots = {s["slot"]: s["signer_name"] for s in
                 self.be.all("SELECT slot, signer_name FROM document_signatures WHERE doc_type = 'REF'")}
        self.assertEqual(slots, {"prepared_by": "whmgr", "approved_by": "owner"})
        self.login("whmgr")
        self.assertIn("Create RFQ", self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True))
        self.assertEqual(self.send_rfq(ref_id).status_code, 302)
        self.assertEqual(self.status(), "rfq_sent")

    def test_rejecting_cancels_the_ref_and_a_reason_is_optional(self):
        ref_id = self.waiting_ref()
        self.login("owner")
        self.c.post("/purchasing/ref/%d" % ref_id, data={"action": "reject_ref", "remarks": ""})
        row = self.be.one("SELECT * FROM replenishments WHERE id = :i", i=ref_id)
        self.assertEqual((row["status"], row["cancel_reason"], row["owner_remarks"]), ("cancelled", "Rejected by the owner", None))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM document_signatures WHERE slot = 'approved_by'")["n"], 0)
        self.make_ref(approved=False, item=B, qty=2, alert_id=0)
        second = self.be.one("SELECT id FROM replenishments ORDER BY id DESC LIMIT 1")["id"]
        self.login("owner")
        self.c.post("/purchasing/ref/%d" % second, data={"action": "reject_ref", "remarks": "Too much stock"})
        self.assertIn("Too much stock", self.be.one("SELECT cancel_reason FROM replenishments WHERE id = :i", i=second)["cancel_reason"])

    def test_only_the_owner_decides_and_only_once(self):
        ref_id = self.waiting_ref()
        self.login("whmgr")
        self.c.post("/purchasing/ref/%d" % ref_id, data={"action": "approve_ref"})
        self.assertEqual(self.status(), "pending_owner")             # the manager cannot approve their own REF
        self.owner_approves_ref(ref_id)
        r = self.c.post("/purchasing/ref/%d" % ref_id, data={"action": "reject_ref", "remarks": "changed my mind"},
                        follow_redirects=True)
        self.assertIn("not waiting for your approval", r.get_data(as_text=True))
        self.assertEqual(self.status(), "submitted")

    def test_the_owner_finds_waiting_refs_in_approvals_the_badge_and_the_tile(self):
        ref_id = self.waiting_ref()
        self.login("owner")
        page = self.c.get("/purchasing/approvals").get_data(as_text=True)
        self.assertIn("Replenishment forms waiting for your approval", page)
        self.assertIn("/purchasing/ref/%d" % ref_id, page)
        home = self.c.get("/").get_data(as_text=True)
        approvals = re.search(r'<a href="/purchasing/approvals"[^>]*>.*?</a>', home, re.S).group(0)
        self.assertIn('class="nav-badge">1</span>', approvals)
        self.owner_approves_ref(ref_id)
        page = self.c.get("/purchasing/approvals").get_data(as_text=True)
        self.assertNotIn("Replenishment forms waiting for your approval", page)
        home = self.c.get("/").get_data(as_text=True)
        approvals = re.search(r'<a href="/purchasing/approvals"[^>]*>.*?</a>', home, re.S).group(0)
        self.assertNotIn('class="nav-badge"', approvals)

    def test_refs_that_were_already_submitted_before_this_rule_keep_working(self):
        self.make_ref(approved=False)
        ref_id = self.ref_id()
        # A REF submitted before this rule is already 'submitted' with nobody recorded as approving it.
        self.be.execute("UPDATE replenishments SET status = 'submitted' WHERE id = :i", i=ref_id)
        self.be.commit()
        self.assertIsNone(self.be.one("SELECT owner_decided_by FROM replenishments")["owner_decided_by"])
        self.assertEqual(self.send_rfq(ref_id).status_code, 302)      # nothing in flight is blocked
        self.assertEqual(self.status(), "rfq_sent")


class SupplierComparisonTests(Base):

    """Choosing suppliers: offers side by side with medals, and the owner sees what was passed over."""

    def two_offers(self):
        """Item A x20: Sup A quotes 10.00 (7 days), Sup B quotes 12.00 (3 days)."""
        self.make_ref(qty=20)
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 7)])
        self.quote(ref_id, SUP_B, lines=[(A, 20, "12.00", 3)])
        return ref_id

    def test_offers_are_laid_out_in_columns_with_a_lowest_price_and_a_fastest_label(self):
        ref_id = self.two_offers()
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertEqual(page.count("Lowest price"), 1)              # one label, on the cheapest offer only
        self.assertNotIn("2nd lowest", page)                         # no ranking beyond that
        self.assertNotIn("3rd lowest", page)
        self.assertIn("Fastest", page)                               # Sup B: 3 days against 7
        self.assertIn("+2.00", page)                                 # Sup B is 2.00 above the lowest
        self.assertIn('class="offers-head"', page)
        for heading in ("Unit price", "Above lowest", "Can supply", "Lead time", "Valid until", "Amount"):
            self.assertIn(">%s<" % heading, page)
        for heading in ("Requested", "Still needed"):                # the item's own numbers sit apart from the offers
            self.assertIn("<dt>%s</dt>" % heading, page)
        self.assertIn("Selected", page)                              # footer: what is chosen and its subtotal
        self.assertNotIn("Keep open", page)                          # offered lines have no open option
        self.assertNotIn("Full quantity", page)                      # said by the Can supply column already
        self.assertNotIn("Regular supplier", page)
        self.assertLess(page.index("Sup A"), page.index("Sup B"))    # cheapest first

    def test_a_single_offer_gets_no_medal(self):
        from app import purchasing_ops as pur
        opts = [{"unit_price": "12.00", "lead": 3, "max_qty": 20, "expired": False, "supplier_name": "Only"}]
        pur._annotate_offers(opts, 20)
        self.assertIsNone(opts[0]["rank"])                           # nothing to be lowest of
        self.assertTrue(opts[0]["only_offer"])
        self.assertFalse(opts[0]["fastest"])

    def test_a_short_offer_says_by_how_much(self):
        self.make_ref(qty=20)
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_B, lines=[(A, 8, "12.00", 3)])
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertIn("Short by 12", page)

    def test_equal_prices_share_a_medal_and_nothing_is_fastest_when_lead_times_match(self):
        from app import purchasing_ops as pur
        opts = [{"unit_price": "10.00", "lead": 5, "max_qty": 20, "expired": False, "supplier_name": "X"},
                {"unit_price": "10.00", "lead": 5, "max_qty": 20, "expired": False, "supplier_name": "Y"},
                {"unit_price": "15.00", "lead": 5, "max_qty": 20, "expired": False, "supplier_name": "Z"}]
        pur._annotate_offers(opts, 20)
        self.assertEqual([o["rank"] for o in opts], [1, 1, None])    # only the lowest price is marked
        self.assertFalse(any(o["fastest"] for o in opts))
        self.assertEqual(opts[2]["above"], "5.00")
        self.assertEqual(opts[2]["above_pct"], 50)

    def test_an_expired_offer_is_listed_last_with_no_medal(self):
        from app import purchasing_ops as pur
        opts = [{"unit_price": "5.00", "lead": 1, "max_qty": 20, "expired": True, "supplier_name": "Old"},
                {"unit_price": "9.00", "lead": 4, "max_qty": 20, "expired": False, "supplier_name": "New"}]
        pur._annotate_offers(opts, 20)
        self.assertEqual([o["supplier_name"] for o in opts], ["New", "Old"])
        self.assertIsNone(opts[1]["rank"])
        self.assertTrue(opts[0]["only_offer"])

    def test_there_is_no_order_quantity_box_and_the_whole_need_is_ordered(self):
        ref_id = self.two_offers()
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        rid = self.line_ids(ref_id)[A]
        self.assertNotIn('name="qty_%d"' % rid, page)
        self.assertNotIn(">Order<", page)
        qa = self.be.one("SELECT id FROM quotations WHERE supplier_id = :s", s=SUP_A)["id"]
        self.compare_post(ref_id, data={"choice_%d" % rid: "q:%d" % qa})
        appr = self.be.one("SELECT * FROM purchase_approvals ORDER BY id LIMIT 1")
        self.login("owner")
        shown = self.c.get("/purchasing/approvals/%d" % appr["id"]).get_data(as_text=True)
        self.assertIn(">20<", shown)                                 # the full 20 that the REF asked for

    def test_the_owner_chooses_and_the_button_creates_the_po(self):
        ref_id = self.two_offers()
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertIn(">Create PO</button>", page)
        self.assertNotIn("Send for approval", page)
        self.assertNotIn("Supplier names are hidden", page)            # masking is off in this class

    def test_expected_delivery_is_prefilled_and_used_on_the_po(self):
        self.make_ref(qty=20)
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        quotation_date = dt.date.today() - dt.timedelta(days=2)
        self.quote(ref_id, SUP_A, quotation_date=quotation_date.isoformat(), lines=[(A, 20, "10.00", 7)])
        page = self.compare_get(ref_id).get_data(as_text=True)
        expected = (dt.date.today() + dt.timedelta(days=7)).isoformat()
        self.assertRegex(page, r'name="expected_date"[^>]*value="%s"' % expected)
        rid = self.line_ids(ref_id)[A]
        chosen = (dt.date.today() + dt.timedelta(days=10)).isoformat()
        self.compare_post(ref_id, data={"choice_%d" % rid: "q:%d" % self.qid(SUP_A),
                                        "expected_date": chosen})
        self.assertEqual(self.be.one("SELECT expected_date FROM purchase_orders")["expected_date"], chosen)

    def test_a_past_expected_delivery_creates_no_po(self):
        ref_id = self.two_offers()
        rid = self.line_ids(ref_id)[A]
        r = self.compare_post(ref_id, data={"choice_%d" % rid: "q:%d" % self.qid(SUP_A),
                                            "expected_date": "2020-01-01"}, follow_redirects=True)
        self.assertIn("cannot be in the past", r.get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 0)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 0)

    def owner_page(self, ref_id, chosen_supplier):
        ids = self.line_ids(ref_id)
        qid = self.be.one("SELECT id FROM quotations WHERE supplier_id = :s", s=chosen_supplier)["id"]
        self.login("whmgr")
        self.compare_post(ref_id, data={"choice_%d" % ids[A]: "q:%d" % qid})
        self.login("owner")
        aid = self.be.one("SELECT id FROM purchase_approvals ORDER BY id LIMIT 1")["id"]
        return self.c.get("/purchasing/approvals/%d" % aid).get_data(as_text=True)

    def test_a_dearer_choice_opens_a_table_with_every_offer_in_its_own_columns(self):
        page = self.owner_page(self.two_offers(), SUP_B)             # the manager recommends the dearer, faster supplier
        self.assertIn("1 cheaper offer not chosen", page)
        self.assertIn('<details class="cmp" open>', page)             # a passed-over cheaper offer is not hidden
        table = page[page.index('class="rr-table cmp-table"'):]
        table = table[:table.index("</table>")]
        for column in ("Supplier", "Basis", "Unit price", "Lead time", "Total for 20", "Against chosen"):
            self.assertIn(">%s</th>" % column, table)
        a = table[table.index('<th scope="row">Sup A'):]
        a = a[:a.index("</tr>")]
        self.assertIn("<strong>\u20b110.00</strong>", a)
        self.assertIn("7 days", a)
        self.assertIn("\u20b1200.00", a)                             # what 20 units would cost there
        self.assertIn("&minus;\u20b12.00", a)                        # 2.00 less per unit than what was chosen
        self.assertIn("(17%)", a)
        b = table[table.index('<th scope="row">Sup B'):]
        b = b[:b.index("</tr>")]
        self.assertIn("Chosen", b)
        self.assertIn('is-chosen', table)
        self.assertIn("<strong>\u20b112.00</strong>", b)
        # nothing is run together into one sentence any more
        self.assertNotIn("Cheaper offers not chosen", page)
        self.assertEqual(len(re.findall(r'<th scope="row">Sup [AB]', table)), 2)

    def test_choosing_the_lowest_says_so_and_folds_the_table(self):
        page = self.owner_page(self.two_offers(), SUP_A)
        self.assertIn("Lowest of 2 offers", page)
        self.assertNotIn("cheaper offer not chosen", page)
        self.assertNotIn("cheaper offers not chosen", page)
        self.assertIn('<details class="cmp">', page)                  # folded: nothing was passed over
        self.assertIn("+\u20b12.00", page)                           # Sup B would have cost 2.00 more

    def test_a_cheaper_offer_that_cannot_cover_the_quantity_says_by_how_much(self):
        self.make_ref(qty=20)
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 7)])
        self.quote(ref_id, SUP_B, lines=[(A, 8, "6.00", 3)])         # cheaper, but only 8 of 20
        page = self.owner_page(ref_id, SUP_A)
        self.assertIn("Can supply 8, short by 12", page)
        self.assertIn("&minus;\u20b14.00", page)

    def test_an_only_offer_has_no_comparison_table(self):
        from app import purchasing_ops as pur
        line = {"qty": 20, "unit_price": "10.00"}
        only = pur._offer_vs_chosen("Sup A", False, "10.00", 7, 20, 20, pur._dec("10.00"), True)
        self.assertTrue(only["chosen"])
        self.assertFalse(only["cheaper"] or only["dearer"])
        self.assertIsNone(only["diff"])
        other = pur._offer_vs_chosen("Sup B", True, "12.50", None, 20, 20, pur._dec("10.00"), False)
        self.assertEqual((other["diff"], other["diff_pct"], other["dearer"]), ("2.50", 25, True))

class NotOfferedLineTests(Base):
    """A supplier that does not offer an item: quantity 0, and no price needed."""

    def post_reply(self, ref_id, rows):
        """rows: [(item_id, qty, price)] posted in the order of the REF's lines."""
        ids = self.line_ids(ref_id)
        self.login("whmgr")
        return self.c.post("/purchasing/ref/%d/quotation/new" % ref_id, data={
            "supplier_id": str(SUP_B), "quotation_date": "2026-11-01", "action": "save_quotation",
            "ref_item_id[]": [str(ids[i]) for i, _q, _p in rows], "qty_offered[]": [str(q) for _i, q, _p in rows],
            "unit_price[]": [p for _i, _q, p in rows], "lead_time_days[]": ["5"] * len(rows)})

    def two_items(self):
        self.login("whmgr")
        self.c.post("/purchasing/ref/new", data={
            "remarks": "x", "item_id[]": [str(A), str(B)], "qty_requested[]": ["20", "10"],
            "reason[]": ["below_rop", "below_rop"], "action": "submit_ref"})
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        return ref_id

    def test_a_zero_quantity_line_is_skipped_whether_the_price_is_blank_or_zero(self):
        for blank_price in ("", "0", "0.00"):
            self.setUp()
            ref_id = self.two_items()
            r = self.post_reply(ref_id, [(A, 20, "12.50"), (B, 0, blank_price)])
            self.assertEqual(r.status_code, 302, blank_price)
            saved = self.be.all("SELECT item_id, qty_offered FROM quotation_items")
            self.assertEqual([(s["item_id"], s["qty_offered"]) for s in saved], [(A, 20)], blank_price)

    def test_a_positive_quantity_still_needs_a_price(self):
        ref_id = self.two_items()
        r = self.post_reply(ref_id, [(A, 20, ""), (B, 0, "")])
        self.assertEqual(r.status_code, 200)
        self.assertIn("enter the unit price", " ".join(self.flashes(r)))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotation_items")["n"], 0)

    def test_a_zero_quantity_line_does_not_ask_for_a_price(self):
        ref_id = self.two_items()
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_B)).get_data(as_text=True)
        self.assertIn('name="unit_price[]"', page)
        self.assertNotIn("disabled", page.split('id="quote-lines"')[1].split("</table>")[0])   # parallel lists stay aligned
        self.assertNotIn("not-offered", page)
        js = self.c.get("/static/js/app.js").get_data(as_text=True)
        self.assertIn('removeAttribute("min")', js)
        self.assertIn("line-off", js)


class RfqRepliesTests(Base):
    """The replies area: a summary line per RFQ, and one aligned row per supplier."""

    def rfq_with_replies(self):
        self.make_ref(qty=20)
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 7)])
        return ref_id

    def ref_page(self, ref_id):
        self.login("whmgr")
        return self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)

    @staticmethod
    def replies_area(page):
        return page.split("RFQs and quotations")[1].split('<details class="card')[0].split("<h2>")[0]

    def rfq_id(self):
        return self.be.one("SELECT id FROM rfqs ORDER BY id DESC LIMIT 1")["id"]

    def two_item_ref(self):
        self.login("whmgr")
        self.c.post("/purchasing/ref/new", data={
            "remarks": "x", "item_id[]": [str(A), str(B)], "qty_requested[]": ["20", "10"],
            "reason[]": ["below_rop", "below_rop"], "action": "submit_ref"})
        self.send_rfq(self.ref_id())
        return self.ref_id()

    def test_the_summary_line_counts_replies_and_names_the_lowest_quote(self):
        page = self.ref_page(self.rfq_with_replies())
        self.assertIn("<strong>1</strong> of 2 replied", page)
        self.assertIn("Lowest <strong>\u20b1200.00</strong>", page)
        self.assertIn('<span class="rr-by">Sup A</span>', page)

    def test_every_fact_has_its_own_cell_and_the_quote_carries_the_currency(self):
        page = self.ref_page(self.rfq_with_replies())
        a = page[page.index("<th scope=\"row\"><span class=\"rr-name\">Sup A"):]
        a = a[:a.index("</tr>")]
        self.assertIn('rr-state is-replied">Replied', a)
        self.assertIn('data-label="Sent"', a)
        self.assertIn('data-label="Replied"', a)
        self.assertIn("<strong>\u20b1200.00</strong>", a)                   # bold, with the peso sign
        self.assertIn("1 of 1", a)
        b = page[page.index("<th scope=\"row\"><span class=\"rr-name\">Sup B"):]
        b = b[:b.index("</tr>")]
        self.assertIn('rr-state is-waiting">No reply', b)                    # the one who has not answered
        self.assertIn('class="rr-none">&ndash;', b)                          # no quote to show
        self.assertNotIn("\u20b1", b)
        self.assertNotIn(" &middot; ", self.replies_area(page))                  # no more text blob

    def test_dates_are_short_and_a_waiting_supplier_has_no_reply_date(self):
        from datetime import datetime, timezone
        page = self.ref_page(self.rfq_with_replies())
        # The test database stamps rows with CURRENT_TIMESTAMP, which is UTC (Postgres renders
        # it in the session zone). Compare against the same clock so a Manila evening still matches.
        today = datetime.now(timezone.utc).date()
        short = today.strftime("%b ") + str(today.day)
        area = self.replies_area(page)
        replied_row = page[page.index('<th scope="row"><span class="rr-name">Sup A'):]
        replied_row = replied_row[:replied_row.index("</tr>")]
        waiting_row = page[page.index('<th scope="row"><span class="rr-name">Sup B'):]
        waiting_row = waiting_row[:waiting_row.index("</tr>")]
        replied_cell = re.search(r'<td[^>]*data-label="Replied"[^>]*>(.*?)</td>', replied_row, re.S).group(1)
        waiting_cell = re.search(r'<td[^>]*data-label="Replied"[^>]*>(.*?)</td>', waiting_row, re.S).group(1)
        self.assertIn(short, replied_cell)
        self.assertNotIn(today.isoformat(), waiting_cell)
        self.assertNotIn(today.isoformat(), area)

    def test_a_quote_that_covers_only_some_items_is_flagged_and_never_called_lowest(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 7)])               # 1 of 2 items: a small total
        self.quote(ref_id, SUP_B, lines=[(A, 20, "12.00", 3), (B, 10, "20.00", 3)])
        page = self.ref_page(ref_id)
        self.assertIn("is-partial", page)
        self.assertIn("1 of 2", page)
        self.assertIn("Lowest <strong>\u20b1440.00</strong>", page)              # Sup B: the only full quote
        self.assertIn('<span class="rr-by">Sup B</span>', page)
        a = page[page.index('rr-name">Sup A'):]
        self.assertNotIn("Lowest</span>", a[:a.index("</tr>")])

    def test_a_round_with_many_suppliers_starts_folded_and_a_small_one_starts_open(self):
        ref_id = self.rfq_with_replies()
        self.assertIn('<details class="rr-round" open>', self.ref_page(ref_id))
        from app import purchasing_ops as pur
        many = [{"supplier_id": i, "supplier_name": "S%d" % i, "sent_at": None, "replied_at": None, "total_quoted": None,
                 "quotation_id": None, "n_live_lines": 0} for i in range(6)]
        rd = pur._rfq_round({"rfq_id": 1, "rfq_no": "RFQ-X"}, many, 1)
        self.assertEqual((rd["n_total"], rd["n_replied"], rd["lowest"]), (6, 0, None))
        rfq_id = self.rfq_id()
        for n in range(4):
            self.be.execute("INSERT INTO suppliers (supplier_name, is_active, is_regular) "
                            "VALUES (:name, 1, 0)", name="Extra %d" % n)
            sid = self.be.one("SELECT id FROM suppliers WHERE supplier_name = :name", name="Extra %d" % n)["id"]
            self.be.execute("INSERT INTO rfq_suppliers (rfq_id, supplier_id, sent_at) "
                            "VALUES (:r, :s, CURRENT_TIMESTAMP)", r=rfq_id, s=sid)
        self.be.commit()
        page = self.ref_page(ref_id)
        round_markup = re.search(r'<details class="rr-round"[^>]*>', page).group(0)
        self.assertNotIn(" open", round_markup)

    def test_the_table_is_labelled_for_screen_readers_and_the_rfq_page_shares_it(self):
        ref_id = self.rfq_with_replies()
        page = self.ref_page(ref_id)
        self.assertIn('<caption class="sr-only">Suppliers asked to quote on', page)
        self.assertIn('scope="row"', page)
        rfq_id = self.rfq_id()
        self.login("whmgr")
        rfq_page = self.c.get("/purchasing/ref/%d/rfq/%d" % (ref_id, rfq_id)).get_data(as_text=True)
        self.assertIn('class="rr-table"', rfq_page)
        self.assertIn(">Actions</th>", rfq_page)
        self.assertIn("Record reply", rfq_page)
        self.assertIn("<strong>\u20b1200.00</strong>", rfq_page)

    def test_peso_and_day_filters(self):
        app = self.app
        peso, day = app.jinja_env.filters["peso"], app.jinja_env.filters["day"]
        self.assertEqual(peso("130216"), "\u20b1130,216.00")
        self.assertEqual(peso(None), "\u2013")
        self.assertEqual(day(None), "\u2013")
        self.assertEqual(day("2020-01-05"), "Jan 5, 2020")


class ReadyForActionAlertTests(Base):
    """After the owner approves, the next move is the warehouse manager's: they get a badge and a bell line."""

    def bell(self, who="whmgr"):
        self.login(who)
        page = self.c.get("/").get_data(as_text=True)
        rows = page[page.index('id="bell-panel"'):]
        rows = rows[:rows.index("</details>")]
        return {label.strip(): int(n) for label, n in re.findall(r'<span>([^<]+)</span><span class="attn-n">(\d+)</span>', rows)}

    def test_an_approved_ref_alerts_the_manager_until_the_rfq_goes_out(self):
        self.make_ref(approved=False)
        ref_id = self.ref_id()
        self.assertNotIn("REFs ready for RFQ", self.bell())      # still the owner's move
        self.owner_approves_ref(ref_id)
        self.assertEqual(self.bell()["REFs ready for RFQ"], 1)
        self.send_rfq(ref_id)
        self.assertNotIn("REFs ready for RFQ", self.bell())

    def test_a_draft_po_alerts_the_manager_until_it_is_sent(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A)
        self.assertNotIn("POs ready to send", self.bell("whmgr"))          # nothing chosen yet
        self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_A)})          # the owner chooses: the PO exists
        self.assertEqual(self.bell("whmgr")["POs ready to send"], 1)
        self.assertNotIn("POs ready to send", self.bell("owner"))          # the manager sends it
        po_id = self.be.one("SELECT id FROM purchase_orders")["id"]
        self.login("whmgr")
        self.c.post("/purchasing/po/%d" % po_id, data={"action": "mark_sent"})
        self.assertEqual(self.be.one("SELECT status FROM purchase_orders")["status"], "sent")
        self.assertNotIn("POs ready to send", self.bell("whmgr"))

    def test_the_sidebar_shows_the_same_count_on_the_menu_item(self):
        from app import nav_ops
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A)
        self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_A)})
        self.approve()
        with self.app.test_request_context():
            owner = nav_ops.counts({"role": "owner", "location_id": None, "id": self.uid["owner"]})
            manager = nav_ops.counts({"role": "warehouse_manager", "location_id": WH, "id": self.uid["whmgr"]})
        self.assertNotIn("purchasing.po_list", owner)
        self.assertEqual(manager.get("purchasing.po_list"), 1)

    def test_the_manager_is_told_the_shop_and_owner_are_not(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A)
        self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_A)})
        self.approve()
        self.assertEqual(self.bell("whmgr")["POs ready to send"], 1)
        self.assertNotIn("POs ready to send", self.bell("owner"))
        self.assertNotIn("POs ready to send", self.bell("shopmgr"))


class SupplierCannotQuoteTests(Base):
    """Saving a reply with every line "Not offered" records a supplier that will not quote."""

    def setup_rfq(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        return ref_id

    def save(self, ref_id, supplier, qty="0", price="", notes="", decline=False):
        ids = self.line_ids(ref_id)
        self.login("whmgr")
        data = {
            "supplier_id": str(supplier), "quotation_date": "2026-11-01",
            "action": "decline" if decline else "save_quotation", "notes": notes,
            "ref_item_id[]": [str(i) for i in ids.values()], "qty_offered[]": [qty] * len(ids),
            "unit_price[]": [price] * len(ids), "lead_time_days[]": [""] * len(ids)}
        rfq = self.be.one("SELECT id FROM rfqs WHERE ref_id = :r ORDER BY id DESC LIMIT 1", r=ref_id)
        if rfq:
            data["rfq_id"] = str(rfq["id"])
        return self.c.post("/purchasing/ref/%d/quotation/new" % ref_id, data=data)

    def row(self, supplier):
        return self.be.one("SELECT * FROM rfq_suppliers WHERE supplier_id = :s", s=supplier)

    def test_an_explicit_decline_records_no_offered_lines(self):
        ref_id = self.setup_rfq()
        r = self.save(ref_id, SUP_B, qty="5", price="", decline=True)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/purchasing/ref/%d/rfq/%d" % (ref_id, self.be.one("SELECT id FROM rfqs")["id"])))
        row = self.row(SUP_B)
        self.assertTrue(row["replied_at"] and row["declined_at"])
        self.assertIsNone(self.row(SUP_A)["declined_at"])
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotation_items")["n"], 0)
        page = self.c.get(r.headers["Location"]).get_data(as_text=True)
        self.assertIn('rr-state is-muted">Declined', page)
        self.assertIn("1 of 2 suppliers have replied", page)             # a decline is an answer
        self.assertNotIn("Enter at least one item", page)

    def test_the_flash_says_the_supplier_will_not_quote(self):
        ref_id = self.setup_rfq()
        r = self.save(ref_id, SUP_B, decline=True)
        self.assertIn("Sup B will not quote.", self.c.get(r.headers["Location"]).get_data(as_text=True))
        r = self.save(ref_id, SUP_A, qty="5", price="10.00")
        self.assertIn("Quotation from Sup A saved.", self.c.get(r.headers["Location"]).get_data(as_text=True))

    def test_a_real_quotation_later_replaces_the_decline(self):
        ref_id = self.setup_rfq()
        self.save(ref_id, SUP_B, decline=True)
        self.save(ref_id, SUP_B, qty="5", price="12.00")
        self.assertIsNone(self.row(SUP_B)["declined_at"])
        self.login("whmgr")
        self.assertNotIn("Declined", self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True))

    def test_declining_after_giving_prices_clears_them(self):
        ref_id = self.setup_rfq()
        self.save(ref_id, SUP_A, qty="5", price="11.37")
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotation_items")["n"], 1)
        self.save(ref_id, SUP_A, decline=True)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotation_items")["n"], 0)
        self.assertEqual(float(self.be.one("SELECT total_amount AS t FROM quotations")["t"]), 0.0)
        self.assertTrue(self.row(SUP_A)["declined_at"])
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertNotIn('data-price="11.37"', page)                     # the cleared price is no longer an option

    def test_empty_ordinary_submission_preserves_the_existing_quotation(self):
        ref_id = self.setup_rfq()
        self.save(ref_id, SUP_A, qty="5", price="11.37")
        before = self.be.one(
            "SELECT q.id, qi.unit_price FROM quotations q JOIN quotation_items qi ON qi.quotation_id = q.id "
            "WHERE q.supplier_id = :s", s=SUP_A)

        response = self.save(ref_id, SUP_A, qty="5", price="")

        self.assertEqual(response.status_code, 200)
        self.assertIn("enter the unit price", response.get_data(as_text=True))
        after = self.be.one(
            "SELECT q.id, qi.unit_price FROM quotations q JOIN quotation_items qi ON qi.quotation_id = q.id "
            "WHERE q.supplier_id = :s", s=SUP_A)
        self.assertEqual((after["id"], after["unit_price"]), (before["id"], before["unit_price"]))
        self.assertIsNone(self.row(SUP_A)["declined_at"])

    def test_quotation_date_plus_lead_overflow_is_rejected_before_writing(self):
        ref_id = self.setup_rfq()
        response = self.quote(ref_id, lines=[(A, 5, "10.00", 1)], quotation_date="9999-12-31")
        self.assertIn("outside the supported date range", response.get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM quotations")["n"], 0)

    def test_a_decline_is_refused_before_the_owner_approves_the_ref(self):
        self.make_ref(approved=False)
        ref_id = self.ref_id()
        r = self.save(ref_id, SUP_A, qty="5", price="", decline=True)
        self.assertEqual(r.status_code, 302)                             # sent back, not a server error
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM rfq_suppliers WHERE declined_at IS NOT NULL")["n"], 0)

    def test_a_zero_quantity_omits_the_line_from_the_saved_reply(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.be.execute("INSERT INTO replenishment_items (ref_id, item_id, qty_requested, reason) "
                        "VALUES (:r, :i, 5, 'below_rop')", r=ref_id, i=B)
        self.be.commit()
        self.send_rfq(ref_id)
        ids = self.line_ids(ref_id)
        self.login("whmgr")
        response = self.c.post("/purchasing/ref/%d/quotation/new" % ref_id, data={
            "supplier_id": str(SUP_A), "quotation_date": "2026-11-01", "rfq_id": str(self.be.one(
                "SELECT id FROM rfqs WHERE ref_id = :r", r=ref_id)["id"]),
            "ref_item_id[]": [str(ids[A]), str(ids[B])], "qty_offered[]": ["0", "5"],
            "unit_price[]": ["", "20.00"], "lead_time_days[]": ["", ""],
            "action": "save_quotation"})
        self.assertEqual(response.status_code, 302)
        saved = self.be.all("SELECT replenishment_item_id, qty_offered FROM quotation_items")
        self.assertEqual([(row["replenishment_item_id"], row["qty_offered"]) for row in saved], [(ids[B], 5)])

    def test_the_form_has_one_save_button_and_no_none_text(self):
        ref_id = self.setup_rfq()
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).get_data(as_text=True)
        bar = page[page.rindex('<div class="actions">'):page.rindex("</form>")]
        self.assertEqual(bar.count("<button"), 1)
        self.assertIn(">Save quotation</button>", bar)
        self.assertNotIn("Supplier declined", bar)
        self.assertNotRegex(bar, r'value="save_quotation"[^>]*formnovalidate')
        self.assertNotIn("Save &amp; next", page)
        self.assertNotIn("not-offered", page)
        self.save(ref_id, SUP_A, qty="5", price="10.00")                 # a saved reply with no ref and no notes
        self.login("whmgr")
        again = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).get_data(as_text=True)
        self.assertNotIn(">None<", again)
        self.assertNotIn('value="None"', again)
        js = self.c.get("/static/js/app.js").get_data(as_text=True)
        self.assertIn("Enter the price, or set the quantity to 0.", js)
        self.assertNotIn("disabled = true", js)

    def test_saving_a_quotation_returns_to_the_rfq_page(self):
        ref_id = self.setup_rfq()
        r = self.save(ref_id, SUP_A, qty="5", price="10.00")
        self.assertIn("/rfq/", r.headers["Location"])


class RfqDocumentLayoutTests(Base):
    """The RFQ carries only what a supplier needs, and no status."""

    def setup_rfq(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        return ref_id, self.be.one("SELECT id FROM rfqs")["id"]

    def test_the_buyer_sets_the_basis_and_the_supplier_reply_records_vat(self):
        self.make_ref()
        ref_id = self.ref_id()
        if self.be.one("SELECT status FROM replenishments WHERE id = :i", i=ref_id)["status"] == "pending_owner":
            self.owner_approves_ref(ref_id)
        self.login("whmgr")
        form = self.c.get("/purchasing/ref/%d/rfq/new" % ref_id).get_data(as_text=True)
        self.assertNotIn('name="vat_mode"', form)
        self.assertIn('name="price_basis"', form)
        self.assertNotIn("supplier states the actual VAT treatment", form)   # no coaching text
        self.c.post("/purchasing/ref/%d/rfq/new" % ref_id, data={
            "supplier_ids[]": [str(SUP_A)],
            "reply_deadline": (dt.date.today() + dt.timedelta(days=7)).isoformat(),
            "price_basis": "inclusive"})
        row = self.be.one("SELECT vat_mode, price_basis FROM rfqs")
        self.assertEqual((row["vat_mode"], row["price_basis"]), ("standard", "inclusive"))
        rfq_id = self.be.one("SELECT id FROM rfqs")["id"]
        page = self.c.get("/documents/RFQ/%d" % rfq_id).get_data(as_text=True)
        self.assertIn("To be stated", page)
        self.assertIn("VAT-inclusive", page)
        self.quote(ref_id, SUP_A, vat_mode="zero_rated")
        saved = self.be.one("SELECT vat_mode FROM quotations")
        self.assertEqual(saved["vat_mode"], "zero_rated")
        form = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).get_data(as_text=True)
        self.assertIn('<option value="zero_rated" selected>', form)
        page = self.c.get("/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_A)).get_data(as_text=True)
        self.assertIn("0% (zero-rated)", page)
        self.assertIn("VAT-inclusive", page)

    def test_an_inclusive_quote_is_split_into_net_and_vat(self):
        """A supplier quoting 112.00 VAT-inclusive means 100.00 net plus 12.00 VAT."""
        self.make_ref()
        ref_id = self.ref_id()
        self.login("whmgr")
        self.c.post("/purchasing/ref/%d/rfq/new" % ref_id, data={
            "supplier_ids[]": [str(SUP_A)],
            "reply_deadline": (dt.date.today() + dt.timedelta(days=7)).isoformat(),
            "price_basis": "inclusive"})
        rfq_id = self.be.one("SELECT id FROM rfqs")["id"]
        form = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).get_data(as_text=True)
        self.assertIn('data-price-basis="inclusive"', form)
        self.assertIn("Prices include VAT", form)
        self.quote(ref_id, SUP_A, lines=[(A, 1, "112.00", 7)])
        page = self.c.get("/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_A)).get_data(as_text=True)
        self.assertIn("VAT-inclusive", page)
        self.assertIn("100.00", page)
        self.assertIn("12.00", page)

    def test_the_rfq_shows_the_reply_date_and_nothing_the_supplier_does_not_need(self):
        _ref_id, rfq_id = self.setup_rfq()
        self.login("whmgr")
        page = self.c.get("/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_A)).get_data(as_text=True)
        self.assertIn("Reply by", page)                                  # the date the supplier answers by
        for gone in ("REF no.", "Deliver to", "Created by"):
            self.assertNotIn(gone, page)
        self.assertNotIn("Please quote", page)                           # no covering paragraph
        self.assertNotIn('class="doc-status"', page)                     # no status on the RFQ

    def test_without_a_reply_date_there_is_no_reply_line_on_a_supplier_copy(self):
        _ref_id, rfq_id = self.setup_rfq()
        self.be.execute("UPDATE rfqs SET reply_deadline = NULL")
        self.be.commit()
        self.login("whmgr")
        page = self.c.get("/documents/RFQ/%d?supplier=%d" % (rfq_id, SUP_A)).get_data(as_text=True)
        self.assertNotIn("Reply by", page)

    def test_the_status_is_off_the_paper_but_shown_in_the_screen_toolbar_and_pdf(self):
        self.make_ref()
        self.login("owner")
        self.be.execute("UPDATE replenishments SET status = 'cancelled', cancel_reason = 'test cancellation' "
                        "WHERE id = :i", i=self.ref_id())
        self.be.commit()
        r = self.c.get("/documents/REF/%d" % self.ref_id())
        page = r.get_data(as_text=True)
        tools = page[page.index('class="doc-tools no-print"'):]
        tools = tools[:tools.index('<div class="doc-head">')]
        self.assertIn("doc-status", tools)                               # on screen, above the document
        paper = page[page.index('<div class="doc-head">'):]
        self.assertNotIn("doc-status", paper)                            # not on the document itself
        from app import pdf_service, document_ops as docs
        with self.app.test_request_context():
            data = docs.load("REF", self.ref_id(), {"id": self.uid["owner"], "role": "owner", "location_id": None,
                                                    "full_name": "owner", "username": "owner"})
        from reportlab import rl_config
        was, rl_config.pageCompression = rl_config.pageCompression, 0       # keep the page text searchable
        try:
            pdf = pdf_service.build_pdf(data, "3T Tire Supply")
        finally:
            rl_config.pageCompression = was
        self.assertIn(b"Replenishment Form", pdf)                            # the text is there to search...
        self.assertIn(b"Status: Cancelled", pdf)

    def test_the_action_cells_are_buttons_and_copy_is_called_view(self):
        ref_id, rfq_id = self.setup_rfq()
        self.login("whmgr")
        rfq_page = self.c.get("/purchasing/ref/%d/rfq/%d" % (ref_id, rfq_id)).get_data(as_text=True)
        cell = rfq_page[rfq_page.index('class="rr-actions"'):]
        cell = cell[:cell.index("</td>")]
        self.assertIn('class="btn small" href', cell)
        self.assertIn(">View</a>", cell)
        self.assertNotIn(">Copy</a>", rfq_page)
        self.assertNotIn("rr-link", rfq_page)
        self.assertIn("btn small primary", cell)                         # Record reply stands out for a supplier still waiting
        ref_page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertNotIn(".pdf", ref_page.split("RFQs and quotations")[1].split('<details class="card')[0])


class BasicFormTests(Base):
    """Optional free-text boxes are gone from the purchasing forms; the fields a rule needs are still there."""

    def get(self, url, who="whmgr"):
        self.login(who)
        return self.c.get(url).get_data(as_text=True)

    def test_new_ref_has_no_remarks_box(self):
        page = self.get("/purchasing/ref/new?alert_id=1")
        self.assertIn('name="qty_requested[]"', page)
        self.assertNotIn('name="remarks"', page)

    def test_the_rfq_form_has_a_terms_box_and_the_quotation_form_has_no_notes_box(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.assertIn('name="terms"', self.get("/purchasing/ref/%d/rfq/new" % ref_id))
        self.send_rfq(ref_id)
        page = self.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A))
        self.assertIn('name="quotation_date"', page)
        self.assertNotIn('name="notes"', page)

    def test_the_approval_screen_keeps_remarks_for_a_rejection_but_has_no_po_terms(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A)
        self.pending_choice(ref_id, **{str(A): "q:%d" % self.qid(SUP_A)})
        aid = self.be.one("SELECT id FROM purchase_approvals ORDER BY id LIMIT 1")["id"]
        page = self.get("/purchasing/approvals/%d" % aid, "owner")
        self.assertIn('name="remarks"', page)                    # needed when rejecting
        self.assertNotIn('name="terms"', page)
        self.assertIn('name="expected_date"', page)

    def test_the_po_edit_screen_still_edits_terms(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A)
        self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_A)})
        self.approve()
        po_id = self.be.one("SELECT id FROM purchase_orders")["id"]
        self.assertIn('name="terms"', self.get("/purchasing/po/%d/edit" % po_id, "owner"))

    def test_ref_and_rfq_pages_show_the_status_once_and_a_history_not_a_copy_of_the_document(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        rfq_id = self.be.one("SELECT id FROM rfqs")["id"]
        ref = self.get("/purchasing/ref/%d" % ref_id)
        head = ref[ref.index('<div class="page-head'):]
        self.assertNotIn("badge", head[:head.index("</div>")])        # not repeated next to the title...
        self.assertEqual(ref.count('class="doc-status"'), 1)           # ...it is shown once, above the document
        self.assertIn("<summary>History</summary>", ref)
        self.assertNotIn("Form details", ref)
        rfq = self.get("/purchasing/ref/%d/rfq/%d" % (ref_id, rfq_id))
        self.assertIn("<summary>History</summary>", rfq)
        self.assertNotIn("RFQ details", rfq)

    def test_buttons_carry_text_only(self):
        self.make_ref()
        ref_id = self.ref_id()
        page = self.get("/purchasing/ref/%d" % ref_id)
        self.assertNotIn('<svg class="ico" aria-hidden="true"><use href="#i-', page.split("RFQs and quotations")[0].split('<div class="actions">')[-1])
        self.assertNotIn("m.icon", _read_template("_macros.html"))


class OwnerChoosesTests(Base):
    """The owner picks the supplier from the RFQ replies; the warehouse manager records the replies."""

    def setup_replies(self):
        self.make_ref(qty=20)
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.50", 7)])
        self.quote(ref_id, SUP_B, lines=[(A, 20, "12.00", 3)])
        return ref_id

    def bell(self, who):
        self.login(who)
        page = self.c.get("/").get_data(as_text=True)
        rows = page[page.index('id="bell-panel"'):]
        rows = rows[:rows.index("</details>")]
        return {l.strip(): int(n) for l, n in re.findall(r'<span>([^<]+)</span><span class="attn-n">(\d+)</span>', rows)}

    def test_only_the_owner_chooses_and_the_manager_only_records(self):
        ref_id = self.setup_replies()
        self.login("whmgr")
        self.assertEqual(self.c.get("/purchasing/ref/%d/compare" % ref_id).status_code, 403)
        self.assertEqual(self.c.post("/purchasing/ref/%d/compare" % ref_id, data={}).status_code, 403)
        self.assertEqual(self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).status_code, 200)
        self.login("owner")                                              # the owner reads the replies but does not type them
        self.assertEqual(self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d" % (ref_id, SUP_A)).status_code, 403)
        self.assertEqual(self.c.post("/purchasing/ref/%d/quotation/new" % ref_id, data={}).status_code, 403)

    def test_choosing_a_supplier_creates_that_pos_and_signs_it(self):
        ref_id = self.setup_replies()
        rid = self.line_ids(ref_id)[A]
        r = self.compare_post(ref_id, data={"choice_%d" % rid: "q:%d" % self.qid(SUP_B)}, follow_redirects=True)
        self.assertIn("created for Sup B", r.get_data(as_text=True))     # the real name shows once the PO exists
        po = self.be.one("SELECT * FROM purchase_orders")
        self.assertEqual((po["supplier_id"], po["status"]), (SUP_B, "draft"))
        self.assertAlmostEqual(float(po["total_amount"]), 240.0, places=2)
        appr = self.be.one("SELECT * FROM purchase_approvals")
        self.assertEqual((appr["decision"], appr["decided_by"], appr["submitted_by"]),
                         ("approved", self.uid["owner"], self.uid["owner"]))
        sigs = {(s["doc_type"], s["slot"]): s["signer_name"] for s in self.be.all("SELECT * FROM document_signatures")}
        self.assertEqual(sigs[("PO", "approved_by")], "owner")
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "approved")

    def test_each_supplier_picked_gets_its_own_po_and_the_rest_stays_open(self):
        self.login("whmgr")
        self.c.post("/purchasing/ref/new", data={"remarks": "x", "item_id[]": [str(A), str(B)],
                    "qty_requested[]": ["20", "10"], "reason[]": ["below_rop"] * 2, "action": "submit_ref"})
        ref_id = self.ref_id()
        self.owner_approves_ref(ref_id)
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        self.quote(ref_id, SUP_B, lines=[(A, 20, "10.00", 7)])
        ids = self.line_ids(ref_id)
        self.compare_post(ref_id, data={"choice_%d" % ids[A]: "q:%d" % self.qid(SUP_B), "choice_%d" % ids[B]: "open"})
        self.assertEqual([p["supplier_id"] for p in self.be.all("SELECT supplier_id FROM purchase_orders")], [SUP_B])
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "rfq_sent")   # B is still open

    def test_the_owner_is_told_after_the_replies_are_closed(self):
        self.make_ref(qty=20)
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 7)])
        self.assertNotIn("REFs ready for supplier choice", self.bell("owner"))     # Sup B has not answered
        self.quote(ref_id, SUP_B, lines=[(A, 20, "12.00", 3)])
        self.assertNotIn("REFs ready for supplier choice", self.bell("owner"))     # answered, but not closed
        rfq_id = self.be.one("SELECT id FROM rfqs ORDER BY id DESC LIMIT 1")["id"]
        self.login("whmgr")
        self.c.post("/purchasing/ref/%d/rfq/%d/close" % (ref_id, rfq_id))
        self.assertEqual(self.bell("owner")["REFs ready for supplier choice"], 1)
        self.assertNotIn("REFs ready for supplier choice", self.bell("whmgr"))     # not the manager's move
        self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_B)})
        self.assertNotIn("REFs ready for supplier choice", self.bell("owner"))
        self.assertEqual(self.bell("whmgr")["POs ready to send"], 1)               # and then to send it

    def test_closing_replies_tells_the_owner_even_when_a_supplier_never_answered(self):
        self.make_ref(qty=20)
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 7)])
        self.assertNotIn("REFs ready for supplier choice", self.bell("owner"))
        rfq_id = self.be.one("SELECT id FROM rfqs ORDER BY id DESC LIMIT 1")["id"]
        self.login("whmgr")
        self.c.post("/purchasing/ref/%d/rfq/%d/close" % (ref_id, rfq_id))
        self.assertEqual(self.bell("owner")["REFs ready for supplier choice"], 1)

    def test_the_progress_text_is_worded_for_who_is_looking(self):
        from app import purchasing_ops as pur
        base = {"pos": [], "rfq": {"id": 1}, "rfq_rows": [
                    {"rfq_id": 1, "replied_at": "x", "is_active": True, "has_usable_offer": True}],
                "has_open": True, "status": "rfq_sent", "id": 1,
                "lines": [{"ref_item_id": 1, "item_id": A, "open": 5}]}
        from unittest.mock import patch
        with patch.object(pur, "_line_options", return_value=[
                {"options": [{"expired": False, "kind": "agreed_price"}]}]) as line_options:
            self.assertIn("Choose a supplier", pur.ref_flow(base, "owner")["next"])
            self.assertIn("The owner chooses", pur.ref_flow(base, "warehouse_manager")["next"])
            self.assertEqual(line_options.call_count, 2)
            line_options.assert_called_with(1, [{"ref_item_id": 1, "item_id": A, "open": 5}])
        pending = dict(base, rfq_rows=[{"rfq_id": 1, "replied_at": None}])
        self.assertIn("waiting", pur.ref_flow(pending, "owner")["next"].lower())
        with patch.object(pur, "_line_options", return_value=[{"options": []}]):
            self.assertIn("More offers", pur.ref_flow(base, "owner")["next"])
        self.assertEqual(pur.FLOW_STEPS[4], "Supplier choice")


class MaskedSupplierTests(Base):
    """While choosing, the owner sees Supplier A, Supplier B... The warehouse manager always sees real names."""

    def setUp(self):
        super().setUp()
        self.app.config["MASK_SUPPLIERS"] = True
        self.make_ref(qty=20)
        self.ref = self.ref_id()
        self.send_rfq(self.ref)
        self.quote(self.ref, SUP_A, lines=[(A, 20, "10.50", 7)])
        self.quote(self.ref, SUP_B, lines=[(A, 20, "12.00", 3)])
        self.rfq = self.be.one("SELECT id FROM rfqs")["id"]

    def test_the_compare_screen_hides_the_names_and_says_so(self):
        page = self.compare_get(self.ref).get_data(as_text=True)
        self.assertIn("Supplier A", page)
        self.assertIn("Supplier B", page)
        self.assertNotIn("Sup A", page)
        self.assertNotIn("Sup B", page)
        self.assertIn("Supplier names are hidden until the PO is created.", page)
        self.assertIn('data-supplier="Supplier A"', page)                 # the selection summary uses the label too

    def test_labels_follow_the_order_the_suppliers_were_asked(self):
        from app import purchasing_ops as pur
        self.assertEqual(pur.supplier_labels(self.ref), {SUP_A: "Supplier A", SUP_B: "Supplier B"})
        self.assertEqual(pur._letters(0), "A")
        self.assertEqual(pur._letters(25), "Z")
        self.assertEqual(pur._letters(26), "AA")

    def test_the_ref_and_rfq_pages_hide_names_and_contacts_from_the_owner(self):
        for url in ("/purchasing/ref/%d" % self.ref, "/purchasing/ref/%d/rfq/%d" % (self.ref, self.rfq)):
            page = self.page_as("owner", url)
            self.assertIn("Supplier A", page)
            for name in ("Sup A", "Sup B", "ana@supa.test", "ben@supb.test"):
                self.assertNotIn(name, page, url)
        doc = self.page_as("owner", "/documents/RFQ/%d?supplier=%d" % (self.rfq, SUP_A))
        self.assertIn("Supplier A", doc)
        self.assertNotIn("Sup A", doc)
        self.assertNotIn("ana@supa.test", doc)
        internal = self.page_as("owner", "/documents/RFQ/%d" % self.rfq)
        self.assertNotIn("Sup B", internal)

    def test_the_warehouse_manager_always_sees_the_real_names(self):
        page = self.page_as("whmgr", "/purchasing/ref/%d" % self.ref)
        self.assertIn("Sup A", page)
        self.assertNotIn("Supplier A", page)
        self.assertIn("ana@supa.test", self.page_as("whmgr", "/purchasing/ref/%d/rfq/%d" % (self.ref, self.rfq)))

    def test_the_name_is_revealed_once_the_po_exists(self):
        rid = self.line_ids(self.ref)[A]
        r = self.compare_post(self.ref, data={"choice_%d" % rid: "q:%d" % self.qid(SUP_B)}, follow_redirects=True)
        self.assertIn("created for Sup B", r.get_data(as_text=True))
        po_id = self.be.one("SELECT id FROM purchase_orders")["id"]
        self.assertIn("Sup B", self.page_as("owner", "/purchasing/po/%d" % po_id))
        approval = self.be.one("SELECT id FROM purchase_approvals")["id"]
        self.assertIn("Sup B", self.page_as("owner", "/purchasing/approvals/%d" % approval))

    def test_owner_supplier_copy_filename_masks_the_name_until_a_po_exists(self):
        self.login("owner")
        owner_copy = self.c.get("/documents/RFQ/%d.pdf?supplier=%d" % (self.rfq, SUP_B))
        self.assertNotIn("Sup-B", owner_copy.headers["Content-Disposition"])
        self.assertIn("Supplier-B", owner_copy.headers["Content-Disposition"])

        self.login("whmgr")
        manager_copy = self.c.get("/documents/RFQ/%d.pdf?supplier=%d" % (self.rfq, SUP_B))
        self.assertIn("Sup-B", manager_copy.headers["Content-Disposition"])

    def test_masking_can_be_switched_off(self):
        self.app.config["MASK_SUPPLIERS"] = False
        page = self.compare_get(self.ref).get_data(as_text=True)
        self.assertIn("Sup A", page)
        self.assertNotIn("Supplier names are hidden", page)

    def test_the_setting_comes_from_the_environment(self):
        import importlib
        import os
        from unittest.mock import patch
        import app.config as config_module

        with patch.dict(os.environ, {"MASK_SUPPLIERS": "0"}):
            Config = importlib.reload(config_module).Config
            self.assertIs(Config.MASK_SUPPLIERS, False)
        with patch.dict(os.environ, {"MASK_SUPPLIERS": "1"}):
            Config = importlib.reload(config_module).Config
            self.assertIs(Config.MASK_SUPPLIERS, True)
        importlib.reload(config_module)

    def test_initialized_apps_keep_independent_supplier_masking_settings(self):
        from app import purchasing_ops as pur
        first = create_app()
        second = create_app()
        first.config["MASK_SUPPLIERS"] = False
        second.config["MASK_SUPPLIERS"] = True
        owner = {"id": self.uid["owner"], "role": "owner", "location_id": None}

        with second.app_context():
            masked = pur.compare_data(self.ref, owner)
            self.assertTrue(masked["masked"])
        with first.app_context():
            unmasked = pur.compare_data(self.ref, owner)
            self.assertFalse(unmasked["masked"])
        with second.app_context():
            self.assertTrue(pur.compare_data(self.ref, owner)["masked"])


class ProgressOnPagesTests(Base):
    def test_the_po_and_ref_pages_show_the_strip_and_the_owners_choice_moves_it_on(self):
        self.make_ref(qty=20)
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 7)])
        self.quote(ref_id, SUP_B, lines=[(A, 20, "12.00", 3)])
        page = self.page_as("owner", "/purchasing/ref/%d" % ref_id)
        self.assertIn('<li class="step current" aria-current="step"><span>Quotes</span></li>', page)
        self.assertIn("Choose a supplier for each item.", page)
        self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_A)})
        po_id = self.be.one("SELECT id FROM purchase_orders")["id"]
        self.assertIn('<li class="step current" aria-current="step"><span>Purchase order</span></li>',
                      self.page_as("whmgr", "/purchasing/ref/%d" % ref_id))
        po = self.page_as("whmgr", "/purchasing/po/%d" % po_id)
        self.assertIn('class="stepper"', po)
        self.assertIn('<li class="step current" aria-current="step"><span>Sent</span></li>', po)
        self.assertIn("Ready to send to the supplier.", po)
        self.assertNotIn("Next:", po.split('class="doc-split"')[0])


class ApprovalTests(Base):
    def full_quote_ref(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id)
        return ref_id

    def test_a_closed_rfq_puts_choose_suppliers_on_the_owners_todo(self):
        ref_id = self.full_quote_ref()
        rfq_id = self.be.one("SELECT id FROM rfqs ORDER BY id DESC LIMIT 1")["id"]
        self.login("whmgr")
        self.c.post("/purchasing/ref/%d/rfq/%d/close" % (ref_id, rfq_id))
        self.login("owner")
        page = self.c.get("/purchasing/choose-suppliers").get_data(as_text=True)
        self.assertIn("REF-2026-", page)
        self.assertIn('href="/purchasing/ref/%d/compare"' % ref_id, page)
        home = self.c.get("/").get_data(as_text=True)
        self.assertIn("REFs ready for supplier choice", home)
        self.assertRegex(home, r'href="/purchasing/choose-suppliers"[^>]*>.*?class="nav-badge"')

    def test_supplier_choices_is_its_own_history_page(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)                     # the owner chooses; the PO is created
        self.login("owner")
        page = self.c.get("/purchasing/supplier-choices").get_data(as_text=True)
        self.assertIn("Supplier choices", page)
        self.assertIn("Sup A", page)
        self.assertNotIn('<option value="pending"', page)
        approvals = self.c.get("/purchasing/approvals").get_data(as_text=True)
        self.assertNotIn("No supplier choices yet", approvals)

    def test_one_ref_per_restock_alert(self):
        self.make_ref(submit=False)
        ref = self.be.one("SELECT id, ref_no FROM replenishments")
        page = self.c.get("/purchasing/alerts/1").get_data(as_text=True)
        self.assertIn(ref["ref_no"], page)                       # listed in the RF table
        self.assertIn('href="/purchasing/ref/%d"' % ref["id"], page)
        before = self.be.one("SELECT COUNT(*) AS n FROM replenishments")["n"]
        self.login("whmgr")
        r = self.c.post("/purchasing/ref/new", data={
            "warehouse_id": "1", "remarks": "again", "item_id[]": [str(A)],
            "qty_requested[]": ["3"], "action": "save_draft", "alert_id": "1"}, follow_redirects=True)
        self.assertIn("already has", r.get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM replenishments")["n"], before)

    def test_an_approved_po_has_a_send_action_for_the_manager_only(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)
        po_id = self.be.one("SELECT id FROM purchase_orders ORDER BY id LIMIT 1")["id"]
        self.login("owner")
        self.c.post("/purchasing/po/%d" % po_id, data={"action": "mark_sent"})
        self.assertEqual(self.be.one("SELECT status FROM purchase_orders WHERE id = :i", i=po_id)["status"],
                         "draft")
        self.assertNotIn(">Send</a>", self.c.get("/purchasing/po").get_data(as_text=True))
        self.assertNotIn("Send PO", self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True))
        self.login("whmgr")
        self.assertIn(">Send</a>", self.c.get("/purchasing/po").get_data(as_text=True))
        self.assertIn("Send PO", self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True))

    def test_expected_delivery_defaults_to_the_lead_time_from_today(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        quotation_date = dt.date.today() - dt.timedelta(days=2)
        self.quote(ref_id, quotation_date=quotation_date.isoformat(), lines=[(A, 5, "10.00", 7)])
        self.compare_quote(ref_id, pending=True)
        self.login("owner")
        page = self.c.get("/purchasing/approvals/%d" % self.approval_id()).get_data(as_text=True)
        expected = (dt.date.today() + dt.timedelta(days=7)).isoformat()
        self.assertRegex(page, r'name="expected_date"[^>]*value="%s"' % expected)

    def test_an_overflowing_lead_time_omits_the_expected_date_suggestion(self):
        from app import purchasing_ops as pur
        suggestion = pur._suggested_expected([{"lines": [{
            "quotation_id": 1, "lead_time_days": 10 ** 9}]}])
        self.assertIsNone(suggestion)

    def test_the_owner_choosing_a_quotation_creates_the_po_at_once(self):
        ref_id = self.full_quote_ref()
        r = self.compare_quote(ref_id)
        self.assertEqual(r.status_code, 302)
        appr = self.be.one("SELECT * FROM purchase_approvals")
        self.assertEqual((appr["decision"], appr["basis"], appr["supplier_id"]), ("approved", "quotation", SUP_A))
        self.assertEqual(appr["decided_by"], self.uid["owner"])
        po = self.be.one("SELECT * FROM purchase_orders")
        self.assertEqual((po["status"], po["supplier_id"], po["approval_id"]), ("draft", SUP_A, appr["id"]))
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "approved")
        r = self.compare_quote(ref_id)                                    # nothing left to choose: refused
        self.assertEqual(r.status_code, 200)
        self.assertTrue(self.flashes(r))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 1)

    def test_regular_supplier_agreed_price(self):
        self.make_ref()
        ref_id = self.ref_id()
        # no RFQ was sent: a regular supplier's agreed price is enough
        self.assertIn("Choose suppliers", self.page_as("owner", "/purchasing/ref/%d" % ref_id))
        self.assertIn("Sup A (agreed price)",
                      self.compare_get(ref_id).get_data(as_text=True))
        r = self.compare_agreed(ref_id)
        self.assertEqual(r.status_code, 302)
        appr = self.be.one("SELECT * FROM purchase_approvals")
        self.assertEqual((appr["basis"], appr["quotation_id"]), ("agreed_price", None))
        # 5 units of A at 10.00 (B is not on this REF)
        self.assertTrue(self.be.one("SELECT 1 FROM purchase_approvals") is not None)

    def test_agreed_price_is_only_offered_for_regular_suppliers(self):
        self.make_ref()
        ref_id = self.ref_id()
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertIn("Sup A (agreed price)", page)
        self.assertNotIn("Sup B (agreed price)", page)
        r = self.compare_agreed(ref_id, supplier=SUP_B)        # not regular
        self.assertEqual(r.status_code, 200)
        self.assertIn("did not offer this item", " ".join(self.flashes(r)))
        # Sup A also has an agreed price for B, so a REF for B can be ordered the same way
        self.make_ref(item=B, qty=2)
        rid = self.ref_id()
        r = self.compare_agreed(rid, supplier=SUP_A)
        self.assertEqual(r.status_code, 302)

    def test_owner_sees_the_approval_and_others_do_not(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)
        aid = self.approval_id()
        self.login("owner")
        self.assertEqual(self.c.get("/purchasing/approvals").status_code, 200)
        page = self.c.get("/purchasing/approvals/%d" % aid).get_data(as_text=True)
        self.assertIn("Sup A", page)
        self.assertIn("50.00", page)
        self.login("whmgr")
        self.assertEqual(self.c.get("/purchasing/approvals").status_code, 200)
        self.assertEqual(self.c.get("/purchasing/approvals/%d" % aid).status_code, 403)

    def test_approve_creates_draft_po_and_po_can_be_sent(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)                                        # the owner chooses; the PO is created
        po = self.be.one("SELECT * FROM purchase_orders")
        self.assertEqual((po["status"], po["supplier_id"]), ("draft", SUP_A))
        self.assertAlmostEqual(float(po["total_amount"]), 50.0, places=2)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_order_items")["n"], 1)
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "approved")
        appr = self.be.one("SELECT * FROM purchase_approvals")
        self.assertEqual((appr["decision"], appr["decided_by"]), ("approved", self.uid["owner"]))
        self.assertEqual(self.c.get("/purchasing/po/%d" % po["id"]).status_code, 200)
        # the owner's approval signed the REF and the new PO, with the owner's account name
        owner_sigs = [(s["doc_type"], s["slot"], s["signer_name"], s["signer_role"]) for s in
                      self.be.all("SELECT * FROM document_signatures WHERE signer_role = 'owner' ORDER BY id")]
        self.assertEqual(owner_sigs, [("REF", "approved_by", "owner", "owner"),
                                      ("PO", "approved_by", "owner", "owner")])

        self.login("whmgr")
        self.c.post("/purchasing/po/%d" % po["id"], data={"action": "mark_sent"})
        self.assertEqual(self.be.one("SELECT status FROM purchase_orders")["status"], "sent")
        self.assertEqual(self.be.one("SELECT signer_name FROM document_signatures WHERE doc_type = 'PO' "
                                     "AND slot = 'prepared_by'")["signer_name"], "whmgr")
        self.assertIsNotNone(self.be.one("SELECT sent_at FROM purchase_orders")["sent_at"])

    def test_approve_records_expected_date_and_terms(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id, pending=True)
        self.login("owner")
        due = (dt.date.today() + dt.timedelta(days=7)).isoformat()   # the quote's 7-day lead
        r = self.c.post("/purchasing/approvals/%d" % self.approval_id(),
                        data={"decision": "approve", "remarks": "ok",
                              "expected_date": due, "terms": "30 days, delivered to warehouse"})
        self.assertEqual(r.status_code, 302)
        po = self.be.one("SELECT * FROM purchase_orders")
        self.assertEqual((po["expected_date"], po["terms"]), (due, "30 days, delivered to warehouse"))

    def test_due_date_must_cover_the_longest_lead_time(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id, pending=True)
        self.login("owner")
        too_early = (dt.date.today() + dt.timedelta(days=6)).isoformat()   # quote lead is 7 days
        r = self.c.post("/purchasing/approvals/%d" % self.approval_id(),
                        data={"decision": "approve", "remarks": "ok", "expected_date": too_early})
        self.assertEqual(r.status_code, 200)
        self.assertIn("cannot be earlier", " ".join(self.flashes(r)))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 0)

    def test_expired_quotation_cannot_be_chosen(self):
        self.make_ref()
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        self.quote(ref_id, supplier=SUP_B, lines=[(A, 5, "10.00", 7)],
                   quotation_date="2026-01-01", valid_until="2026-01-02")
        r = self.compare_quote(ref_id, supplier=SUP_B)   # no agreed price to fall back to
        self.assertEqual(r.status_code, 200)
        self.assertIn("expired", " ".join(self.flashes(r)))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 0)

    def test_cancel_a_sent_po_returns_the_ref(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)
        self.approve()
        po = self.be.one("SELECT * FROM purchase_orders")
        self.login("whmgr")
        self.c.post("/purchasing/po/%d" % po["id"], data={"action": "mark_sent"})
        self.login("owner")
        r = self.c.post("/purchasing/po/%d/cancel" % po["id"], data={"cancel_reason": "supplier cannot supply"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.be.one("SELECT status FROM purchase_orders")["status"], "cancelled")
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "rfq_sent")   # its RFQ is still open

    def received_po(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)
        self.approve()
        po = self.be.one("SELECT * FROM purchase_orders ORDER BY id DESC LIMIT 1")
        self.be.execute("UPDATE purchase_order_items SET qty_received = qty_ordered WHERE po_id = :p", p=po["id"])
        self.be.execute("UPDATE purchase_orders SET status = 'received' WHERE id = :p", p=po["id"])
        self.be.commit()
        return po

    def test_draft_po_can_be_edited_before_sending(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)
        self.approve()
        po = self.be.one("SELECT * FROM purchase_orders")
        self.login("owner")
        due = (dt.date.today() + dt.timedelta(days=7)).isoformat()
        r = self.c.post("/purchasing/po/%d/edit" % po["id"], data={
            "expected_date": due, "terms": "45 days"})
        self.assertEqual(r.status_code, 302)
        po = self.be.one("SELECT * FROM purchase_orders WHERE id = :i", i=po["id"])
        self.assertEqual((po["expected_date"], po["terms"]), (due, "45 days"))

    def test_whstaff_can_view_po_but_not_send_it(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)
        self.approve()
        po = self.be.one("SELECT * FROM purchase_orders")
        self.login("whstaff")
        self.assertEqual(self.c.get("/purchasing/po").status_code, 200)
        self.assertEqual(self.c.get("/purchasing/po/%d" % po["id"]).status_code, 200)
        r = self.c.post("/purchasing/po/%d" % po["id"], data={"action": "mark_sent"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.be.one("SELECT status FROM purchase_orders")["status"], "draft")

    def test_the_owner_rejecting_a_supplier_needs_no_reason_and_the_ref_goes_back_to_the_warehouse(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id, pending=True)
        r = self.approve(decision="reject", remarks="")                  # an owner's decision needs no explanation
        self.assertEqual(r.status_code, 302)
        appr = self.be.one("SELECT * FROM purchase_approvals")
        self.assertEqual((appr["decision"], appr["remarks"]), ("rejected", None))
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "rfq_sent")   # its RFQ is still open
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 0)

    def test_audit_rows_are_written(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)
        self.approve()
        actions = {r["action"] for r in self.be.all("SELECT action FROM audit_log")}
        self.assertTrue({"create", "submit", "approve"} <= actions)

    def test_the_manager_can_withdraw_a_pending_approval(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id, pending=True)
        aid = self.approval_id()
        self.be.execute("UPDATE purchase_approvals SET submitted_by = :u", u=self.uid["whmgr"])   # as it was made then
        self.be.commit()
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertIn('class="btn small danger">Withdraw</button>', page)
        self.assertIn("return confirm('Withdraw this approval?", page)
        self.assertNotIn(">decide</a>", page)                  # the owner decides, not the manager
        r = self.c.post("/purchasing/approvals/%d/withdraw" % aid)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 0)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approval_items")["n"], 0)
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "rfq_sent")
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM audit_log WHERE action = 'withdraw'")["n"], 1)
        page = self.c.get(r.headers["Location"]).get_data(as_text=True)
        self.assertIn("withdrawn", page)
        self.assertNotIn("Withdraw", page)
        # the lines are open again, so a supplier can be chosen once more
        self.assertEqual(self.compare_quote(ref_id).status_code, 302)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 1)

    def test_only_the_submitting_manager_can_withdraw_a_pending_approval(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id, pending=True)
        aid = self.approval_id()
        self.be.execute("UPDATE purchase_approvals SET submitted_by = :u WHERE id = :i",
                        u=self.uid["whmgr"], i=aid)
        self.be.commit()
        self.be.execute("INSERT INTO users (username, full_name, role_id, location_id) VALUES "
                        "('whmgr2', 'Second WM', (SELECT id FROM roles WHERE code = 'warehouse_manager'), 1)")
        self.be.commit()
        self.c.get("/dev/user/%d" % self.be.one("SELECT id FROM users WHERE username = 'whmgr2'")["id"])
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertNotIn("Withdraw", page)                      # not the one who submitted it
        self.c.post("/purchasing/approvals/%d/withdraw" % aid)
        self.assertEqual(self.be.one("SELECT decision FROM purchase_approvals WHERE id = :i", i=aid)["decision"],
                         "pending")

    def test_an_approved_approval_cannot_be_withdrawn(self):
        ref_id = self.full_quote_ref()
        self.compare_quote(ref_id)
        aid = self.approval_id()
        self.login("whmgr")
        r = self.c.post("/purchasing/approvals/%d/withdraw" % aid)
        self.assertEqual(r.status_code, 302)
        self.assertIn("already approved", self.c.get(r.headers["Location"]).get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT decision FROM purchase_approvals WHERE id = :i", i=aid)["decision"],
                         "approved")


class SupplierTests(Base):
    def test_create_supplier_with_agreed_price(self):
        self.login("whmgr")
        r = self.c.post("/purchasing/suppliers/new", data={
            "supplier_name": "Sup C", "email": "c@supc.test", "is_active": "on",
            "item_id[]": [str(A)], "agreed_price[]": ["12.50"],
            "valid_from[]": ["2026-01-01"], "valid_to[]": [""]})
        self.assertEqual(r.status_code, 302)
        s = self.be.one("SELECT * FROM suppliers WHERE supplier_name = 'Sup C'")
        self.assertEqual((bool(s["is_active"]), bool(s["is_regular"])), (True, False))
        price = self.be.one("SELECT * FROM supplier_items WHERE supplier_id = :s", s=s["id"])
        self.assertAlmostEqual(float(price["agreed_price"]), 12.5, places=2)

    def test_duplicate_name_and_bad_email_are_refused(self):
        self.login("whmgr")
        r = self.c.post("/purchasing/suppliers/new", data={"supplier_name": "Sup A", "email": "x@y.test"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("already exists", " ".join(self.flashes(r)))
        r = self.c.post("/purchasing/suppliers/new", data={"supplier_name": "New", "email": "nope"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("valid email", " ".join(self.flashes(r)))

    def test_edit_updates_the_same_valid_from_price(self):
        self.login("whmgr")
        self.c.post("/purchasing/suppliers/1/edit", data={
            "supplier_name": "Sup A", "email": "ana@supa.test", "is_regular": "on", "is_active": "on",
            "item_id[]": [str(A)], "agreed_price[]": ["15.00"], "valid_from[]": ["2026-01-01"]})
        rows = self.be.all("SELECT * FROM supplier_items WHERE supplier_id = 1 AND item_id = 1")
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(float(rows[0]["agreed_price"]), 15.0, places=2)

    def test_zero_agreed_price_is_refused(self):
        self.login("whmgr")
        r = self.c.post("/purchasing/suppliers/1/edit", data={
            "supplier_name": "Sup A", "email": "ana@supa.test", "is_regular": "on", "is_active": "on",
            "item_id[]": [str(A)], "agreed_price[]": ["0"], "valid_from[]": ["2026-06-01"]})
        self.assertEqual(r.status_code, 200)
        self.assertIn("must be more than zero", " ".join(self.flashes(r)))
        self.assertEqual(self.be.one(
            "SELECT COUNT(*) AS n FROM supplier_items WHERE valid_from = '2026-06-01'")["n"], 0)

    def test_owner_and_manager_manage_suppliers_but_staff_cannot_even_view(self):
        for who in ("owner", "whmgr"):
            self.login(who)
            self.assertEqual(self.c.get("/purchasing/suppliers").status_code, 200, who)
            self.assertEqual(self.c.get("/purchasing/suppliers/1/edit").status_code, 200, who)
        for who in ("whstaff", "shopmgr", "shopstaff"):
            self.login(who)
            self.assertEqual(self.c.get("/purchasing/suppliers").status_code, 403, who)
            self.assertEqual(self.c.get("/purchasing/suppliers/1/edit").status_code, 403, who)


class SplitOrderingTests(Base):
    """One REF, several suppliers: supplier 1 has item B but not A, supplier 2 has A but not B."""

    def two_item_ref(self, qa=20, qb=10):
        self.login("whmgr")
        self.c.post("/purchasing/ref/new", data={
            "remarks": "split", "item_id[]": [str(A), str(B)], "qty_requested[]": [str(qa), str(qb)],
            "reason[]": ["below_rop", "below_rop"], "action": "submit_ref"})
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        return ref_id

    def qid(self, supplier):
        return self.be.one("SELECT id FROM quotations WHERE supplier_id = :s ORDER BY id DESC LIMIT 1", s=supplier)["id"]

    def choose(self, ref_id, **choices):
        """choices: {item_id: 'q:<id>' | 'a:<id>' | 'open' | (choice, qty)}"""
        ids = self.line_ids(ref_id)
        data = {}
        for item, c in choices.items():
            choice, qty = c[:2] if isinstance(c, tuple) else (c, "")
            rid = ids[int(item)]
            data["choice_%d" % rid] = choice
            data["qty_%d" % rid] = qty
        self.login("whmgr")
        return self.compare_post(ref_id, data=data, follow_redirects=True)

    def owner_decides(self, **decisions):
        """decisions: {approval_id: 'approve'|'reject'}; none = approve everything."""
        aid = self.be.one("SELECT id FROM purchase_approvals ORDER BY id LIMIT 1")["id"]
        data = {"remarks": "ok", "expected_date": "2026-12-01", "terms": "30 days"}
        for k, v in decisions.items():
            data["decision_%d" % k] = v
        if not decisions:
            data["decision"] = "approve"
        self.login("owner")
        return self.c.post("/purchasing/approvals/%d" % aid, data=data, follow_redirects=True)

    def ref_status(self):
        return self.be.one("SELECT status FROM replenishments")["status"]

    def mixed_quotes(self, ref_id):
        # Sup A can only supply B; Sup B can only supply A
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        self.quote(ref_id, SUP_B, lines=[(A, 20, "10.00", 7)])

    # ---- the case you asked about ----
    def test_mixed_suppliers_make_one_po_each_from_one_ref(self):
        ref_id = self.two_item_ref()
        self.mixed_quotes(ref_id)
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertIn("Sup A", page); self.assertIn("Sup B", page)
        ids = self.line_ids(ref_id)
        self.login("whmgr")
        r = self.compare_post(ref_id, data={
            "choice_%d" % ids[A]: "q:%d" % self.qid(SUP_B), "choice_%d" % ids[B]: "q:%d" % self.qid(SUP_A)})
        self.assertEqual(r.status_code, 302)
        approvals = self.be.all("SELECT * FROM purchase_approvals ORDER BY id")
        self.assertEqual(sorted(a["supplier_id"] for a in approvals), [SUP_A, SUP_B])
        self.assertEqual(len({a["batch_id"] for a in approvals}), 1)          # one submission
        self.assertIsNotNone(approvals[0]["batch_id"])
        self.assertEqual(sorted(a["decision"] for a in approvals), ["approved", "approved"])   # choosing is the approval
        pos = self.be.all("SELECT * FROM purchase_orders ORDER BY id")
        self.assertEqual(sorted(p["supplier_id"] for p in pos), [SUP_A, SUP_B])
        by_sup = {p["supplier_id"]: p for p in pos}
        item_of = lambda po: [i["item_id"] for i in self.be.all("SELECT item_id FROM purchase_order_items WHERE po_id = :p", p=po["id"])]
        self.assertEqual(item_of(by_sup[SUP_A]), [B])
        self.assertEqual(item_of(by_sup[SUP_B]), [A])
        self.assertAlmostEqual(float(by_sup[SUP_B]["total_amount"]), 200.0, places=2)   # 20 x 10
        self.assertAlmostEqual(float(by_sup[SUP_A]["total_amount"]), 200.0, places=2)   # 10 x 20
        self.assertEqual(self.ref_status(), "approved")
        # the owner's one click signed the REF once and each PO
        sigs = [(x["doc_type"], x["slot"]) for x in self.be.all("SELECT * FROM document_signatures ORDER BY id")]
        self.assertEqual(sigs.count(("REF", "approved_by")), 1)
        self.assertEqual(sigs.count(("PO", "approved_by")), 2)

    def test_one_supplier_mixing_quotation_and_agreed_price_gets_one_approval_and_po(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "18.00", 5)])       # Sup A quotes B only
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertIn("Sup A (agreed price)", page)                  # agreed price for A, quotation for B
        ids = self.line_ids(ref_id)
        self.choose(ref_id, **{str(A): "a:%d" % SUP_A, str(B): "q:%d" % self.qid(SUP_A)})
        approvals = self.be.all("SELECT * FROM purchase_approvals")
        self.assertEqual(len(approvals), 1)                          # one supplier, one approval
        self.assertEqual((approvals[0]["supplier_id"], approvals[0]["basis"], approvals[0]["quotation_id"]),
                         (SUP_A, "mixed", None))
        lines = {r["replenishment_item_id"]: r for r in self.be.all("SELECT * FROM purchase_approval_items")}
        self.assertEqual(len(lines), 2)
        self.assertAlmostEqual(float(lines[ids[A]]["unit_price"]), 10.0, places=2)   # agreed price
        self.assertAlmostEqual(float(lines[ids[B]]["unit_price"]), 18.0, places=2)   # quotation
        self.assertEqual(approvals[0]["decision"], "approved")
        pos = self.be.all("SELECT * FROM purchase_orders")
        self.assertEqual(len(pos), 1)                                # one supplier, one PO
        self.assertEqual(pos[0]["supplier_id"], SUP_A)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_order_items WHERE po_id = :p",
                                     p=pos[0]["id"])["n"], 2)
        self.assertAlmostEqual(float(pos[0]["total_amount"]), 20 * 10.0 + 10 * 18.0, places=2)

    def test_quick_select_lists_cheapest_and_each_suppliers_coverage_and_total(self):
        ref_id = self.two_item_ref()                                  # A x20, B x10
        self.mixed_quotes(ref_id)                                     # Sup A has B, Sup B has A
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertLess(page.index("data-bulk-bar"), page.index('<section class="item-card"'))
        self.assertIn("data-bulk-cheapest", page)
        # Sup A covers everything once the agreed price for A is added to their quotation for B
        self.assertRegex(page, r'data-bulk-supplier="%d">\s*Sup A <span class="muted">'
                               r'\(2/2 &middot; 400\.00\)' % SUP_A)
        self.assertRegex(page, r'data-bulk-supplier="%d">\s*Sup B <span class="muted">'
                               r'\(1/2 &middot; 200\.00\)' % SUP_B)

    def test_quick_select_leaves_out_an_expired_offer(self):
        ref_id = self.two_item_ref()
        self.mixed_quotes(ref_id)
        self.be.execute("UPDATE quotations SET valid_until = '2020-01-01' WHERE supplier_id = :s", s=SUP_B)
        self.be.commit()
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        # Sup B has no agreed price behind the expired quotation, so they cannot be quick-selected
        self.assertNotIn('data-bulk-supplier="%d"' % SUP_B, page)
        self.assertRegex(page, r'data-bulk-supplier="%d">\s*Sup A <span class="muted">'
                               r'\(2/2 &middot; 400\.00\)' % SUP_A)

    def test_a_stored_zero_price_is_not_an_offer(self):
        """Old data with a 0 price must not become the 'cheapest' preselected supplier."""
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_B, lines=[(A, 20, "10.00", 7)])
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        qi = self.be.one("SELECT id FROM quotation_items WHERE quotation_id = :q", q=self.qid(SUP_A))
        self.be.execute("UPDATE quotation_items SET unit_price = 0 WHERE id = :i", i=qi["id"])
        self.be.commit()
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertNotIn('value="q:%d"' % self.qid(SUP_A), page)                 # not offered for B
        self.assertIn("replied without a price", page)                          # but not silently lost
        r = self.choose(ref_id, **{str(B): "q:%d" % self.qid(SUP_A), str(A): "q:%d" % self.qid(SUP_B)})
        self.assertIn("did not offer this item", r.get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 0)

    def test_a_supplier_who_quoted_one_item_is_not_offered_twice_for_it(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertEqual(page.count('value="q:%d"' % self.qid(SUP_A)), 1)   # B: the quotation
        self.assertIn('value="a:1"', page)                                  # A: agreed price, nobody quoted it

    def test_default_buys_the_whole_ref_from_one_supplier_when_one_can_cover_it(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(A, 20, "12.00", 5), (B, 10, "20.00", 5)])
        self.quote(ref_id, SUP_B, lines=[(A, 20, "9.00", 7), (B, 4, "5.00", 7)])       # cheaper A, but only 4 of B
        from app import purchasing_ops as pur
        with self.app.app_context():
            data = pur.compare_data(ref_id, {"id": self.uid["owner"], "role": "owner", "location_id": None})
        by_item = {l["item_id"]: l for l in data["lines"]}
        self.assertEqual(by_item[A]["default"], "q:%d" % self.qid(SUP_A))                # whole REF from Sup A
        self.assertEqual(by_item[B]["default"], "q:%d" % self.qid(SUP_A))                # Sup B cannot cover B

    def test_default_splits_only_when_no_supplier_covers_the_whole_ref(self):
        ref_id = self.two_item_ref()
        self.be.execute("DELETE FROM supplier_items WHERE item_id = :i", i=B)            # Sup A's agreed price for B
        self.be.commit()
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 5)])                           # Sup A: A only
        self.quote(ref_id, SUP_B, lines=[(B, 10, "20.00", 5)])                           # Sup B: B only
        from app import purchasing_ops as pur
        with self.app.app_context():
            data = pur.compare_data(ref_id, {"id": self.uid["owner"], "role": "owner", "location_id": None})
        by_item = {l["item_id"]: l for l in data["lines"]}
        self.assertEqual(by_item[A]["default"], "q:%d" % self.qid(SUP_A))
        self.assertEqual(by_item[B]["default"], "q:%d" % self.qid(SUP_B))

    def test_radio_choice_uses_the_offer_quantity_when_no_quantity_input_is_submitted(self):
        ref_id = self.two_item_ref(qa=10, qb=1)
        self.quote(ref_id, SUP_A, lines=[(A, 4, "10.00", 5)])
        self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_A), str(B): "open"})
        ordered = self.be.one("SELECT qty_ordered FROM purchase_order_items WHERE item_id = :i", i=A)
        self.assertEqual(ordered["qty_ordered"], 4)
        from app import ref_coverage as cov
        with self.app.app_context():
            self.assertEqual({line["item_id"]: line["open"] for line in cov.coverage(ref_id)}, {A: 6, B: 1})

    # ---- partly covered: keep the rest open ----
    def test_keep_open_then_order_the_rest_from_another_supplier(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])                            # nobody has A yet
        r = self.choose(ref_id, **{str(A): "open", str(B): "q:%d" % self.qid(SUP_A)})
        self.assertIn("Some items are still open", r.get_data(as_text=True))
        self.owner_decides()
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 1)
        self.assertEqual(self.ref_status(), "rfq_sent")                                   # NOT approved: A still open
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertIn("Partly ordered", page)
        # the RFQ is still taking replies, so the owner has no Choose button yet
        self.assertNotIn('href="/purchasing/ref/%d/compare"' % ref_id,
                         self.page_as("owner", "/purchasing/ref/%d" % ref_id))
        # later Sup B quotes A
        self.quote(ref_id, SUP_B, lines=[(A, 20, "10.00", 7)])
        r = self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_B)})
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 2)
        aid = self.be.one("SELECT id FROM purchase_approvals ORDER BY id DESC LIMIT 1")["id"]
        self.login("owner")
        self.c.post("/purchasing/approvals/%d" % aid, data={"decision": "approve", "remarks": "ok"})
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 2)
        self.assertEqual(self.ref_status(), "approved")

    def test_a_supplier_that_can_only_part_supply_leaves_the_balance_open(self):
        ref_id = self.two_item_ref(qa=20, qb=10)
        self.quote(ref_id, SUP_A, lines=[(A, 12, "10.00", 5), (B, 10, "20.00", 5)])       # only 12 of the 20 tires
        quotation_id = self.qid(SUP_A)
        self.be.execute("DELETE FROM supplier_items WHERE item_id = :i", i=A)
        self.be.commit()
        self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_A), str(B): "q:%d" % self.qid(SUP_A)})
        self.owner_decides()
        qty = self.be.one("SELECT qty_ordered FROM purchase_order_items WHERE item_id = :i", i=A)["qty_ordered"]
        self.assertEqual(qty, 12)
        self.assertEqual(self.ref_status(), "rfq_sent")                                   # 8 more still to order
        from app import ref_coverage as cov
        with self.app.app_context():
            self.assertEqual({l["item_id"]: l["open"] for l in cov.coverage(ref_id)}, {A: 8, B: 0})
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertNotIn('value="q:%d"' % quotation_id, page)
        rejected = self.choose(ref_id, **{str(A): "q:%d" % quotation_id, str(B): "open"})
        self.assertIn("did not offer this item", rejected.get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 1)

    # ---- owner decides each supplier ----
    def test_owner_can_approve_one_supplier_and_reject_the_other(self):
        ref_id = self.two_item_ref()
        self.mixed_quotes(ref_id)
        ids = self.line_ids(ref_id)
        self.login("whmgr")
        self.pending_data(ref_id, data={
            "choice_%d" % ids[A]: "q:%d" % self.qid(SUP_B), "choice_%d" % ids[B]: "q:%d" % self.qid(SUP_A)})
        a_sup_a = self.be.one("SELECT id FROM purchase_approvals WHERE supplier_id = :s", s=SUP_A)["id"]
        a_sup_b = self.be.one("SELECT id FROM purchase_approvals WHERE supplier_id = :s", s=SUP_B)["id"]
        # the owner has to decide every supplier on the screen, but needs no reason for any of them
        self.login("owner")
        r = self.c.post("/purchasing/approvals/%d" % a_sup_a, data={"decision_%d" % a_sup_a: "approve",
                        "remarks": ""}, follow_redirects=True)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 0)    # all or nothing
        self.c.post("/purchasing/approvals/%d" % a_sup_a, data={"decision_%d" % a_sup_a: "approve",
                    "decision_%d" % a_sup_b: "reject", "remarks": "Sup B price too high"})
        self.assertEqual([p["supplier_id"] for p in self.be.all("SELECT supplier_id FROM purchase_orders")], [SUP_A])
        self.assertEqual(self.ref_status(), "rfq_sent")                                    # A (Sup B's) is open again
        from app import ref_coverage as cov
        with self.app.app_context():
            self.assertEqual({l["item_id"]: l["open"] for l in cov.coverage(ref_id)}, {A: 20, B: 0})

    def test_owner_must_decide_every_supplier(self):
        ref_id = self.two_item_ref()
        self.mixed_quotes(ref_id)
        ids = self.line_ids(ref_id)
        self.login("whmgr")
        self.pending_data(ref_id, data={
            "choice_%d" % ids[A]: "q:%d" % self.qid(SUP_B), "choice_%d" % ids[B]: "q:%d" % self.qid(SUP_A)})
        a1 = self.be.one("SELECT id FROM purchase_approvals ORDER BY id")["id"]
        self.login("owner")
        r = self.c.post("/purchasing/approvals/%d" % a1, data={"decision_%d" % a1: "approve", "remarks": "ok"},
                        follow_redirects=True)
        self.assertIn("Choose approve or reject for", r.get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 0)

    # ---- cancelling ----
    def test_cancelling_a_po_frees_its_items_to_order_elsewhere(self):
        ref_id = self.two_item_ref()
        self.mixed_quotes(ref_id)
        ids = self.line_ids(ref_id)
        self.login("whmgr")
        self.compare_post(ref_id, data={
            "choice_%d" % ids[A]: "q:%d" % self.qid(SUP_B), "choice_%d" % ids[B]: "q:%d" % self.qid(SUP_A)})
        self.owner_decides()
        po = self.be.one("SELECT id FROM purchase_orders WHERE supplier_id = :s", s=SUP_B)
        self.login("owner")
        self.c.post("/purchasing/po/%d/cancel" % po["id"], data={"cancel_reason": "supplier cannot deliver"})
        self.assertEqual(self.ref_status(), "rfq_sent")
        from app import ref_coverage as cov
        with self.app.app_context():
            self.assertEqual({l["item_id"]: l["open"] for l in cov.coverage(ref_id)}, {A: 20, B: 0})

    def test_a_ref_with_active_purchase_orders_cannot_be_cancelled(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        self.choose(ref_id, **{str(A): "open", str(B): "q:%d" % self.qid(SUP_A)})
        self.owner_decides()
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertNotIn("Cancel REF", page)                                              # no button offered
        r = self.c.post("/purchasing/ref/%d/cancel" % ref_id, data={"cancel_reason": "oops"}, follow_redirects=True)
        self.assertIn("already has purchase orders", r.get_data(as_text=True))
        self.assertNotEqual(self.ref_status(), "cancelled")

    # ---- validation ----
    def test_choosing_rules(self):
        ref_id = self.two_item_ref()
        self.mixed_quotes(ref_id)
        ids = self.line_ids(ref_id)
        qa, qb = self.qid(SUP_A), self.qid(SUP_B)
        def attempt(**c):
            r = self.choose(ref_id, **c)
            return " ".join(self.flashes(r))
        # a line left without any choice
        self.login("whmgr")
        r = self.compare_post(ref_id, data={"choice_%d" % ids[B]: "q:%d" % qa,
                        "choice_%d" % ids[A]: ""}, follow_redirects=True)
        self.assertIn("choose a supplier", r.get_data(as_text=True))
        # a supplier that did not offer the item (Sup A never quoted A)
        self.assertIn("did not offer this item", attempt(**{str(A): "q:%d" % qa, str(B): "q:%d" % qa}))
        # more than the supplier offered
        self.assertIn("order between 1 and 10", attempt(**{str(A): "q:%d" % qb, str(B): ("q:%d" % qa, "11", "")}))
        # nothing assigned at all
        self.assertIn("at least one item", attempt(**{str(A): "open", str(B): "open"}))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 0)

    def test_nothing_is_saved_when_one_line_is_invalid(self):
        ref_id = self.two_item_ref()
        self.mixed_quotes(ref_id)
        qa, qb = self.qid(SUP_A), self.qid(SUP_B)
        r = self.choose(ref_id, **{str(A): "q:%d" % qb, str(B): ("q:%d" % qa, "99", "")})
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 0)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approval_items")["n"], 0)

    def test_cannot_submit_again_while_the_owner_is_deciding(self):
        ref_id = self.two_item_ref()
        self.mixed_quotes(ref_id)
        qa, qb = self.qid(SUP_A), self.qid(SUP_B)
        ids = self.line_ids(ref_id)
        self.pending_data(ref_id, {"choice_%d" % ids[A]: "q:%d" % qb,
                                   "choice_%d" % ids[B]: "open"})
        r = self.compare_post(ref_id, data={"choice_%d" % ids[A]: "open",
                                            "choice_%d" % ids[B]: "q:%d" % qa},
                              follow_redirects=True)
        self.assertIn("supplier waiting for a decision", r.get_data(as_text=True))
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 1)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 0)

    def test_expired_quotation_cannot_be_chosen(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)], valid_until="2026-11-02")
        self.be.execute("UPDATE quotations SET valid_until = '2020-01-01'")
        self.be.commit()
        r = self.choose(ref_id, **{str(A): "open", str(B): "q:%d" % self.qid(SUP_A)})
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approvals")["n"], 0)

    def test_regular_supplier_agreed_price_can_cover_one_item_only(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_B, lines=[(B, 10, "18.00", 5)])
        self.choose(ref_id, **{str(A): "a:%d" % SUP_A, str(B): "q:%d" % self.qid(SUP_B)})
        approvals = {a["supplier_id"]: a["basis"] for a in self.be.all("SELECT supplier_id, basis FROM purchase_approvals")}
        self.assertEqual(approvals, {SUP_A: "agreed_price", SUP_B: "quotation"})

    def test_unquoted_items_stay_open_when_choosing_one_supplier(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        r = self.compare_quote(ref_id)
        self.assertEqual(r.status_code, 302)
        self.owner_decides()
        self.assertEqual(self.ref_status(), "rfq_sent")                                   # A was not lost
        from app import ref_coverage as cov
        with self.app.app_context():
            self.assertEqual({l["item_id"]: l["open"] for l in cov.coverage(ref_id)}, {A: 20, B: 0})

    def test_the_choose_suppliers_page_is_the_owners(self):
        ref_id = self.two_item_ref()
        for who in ("whmgr", "shopmgr", "whstaff"):
            self.login(who)
            self.assertEqual(self.c.get("/purchasing/ref/%d/compare" % ref_id).status_code, 403, who)
            self.assertEqual(self.c.post("/purchasing/ref/%d/compare" % ref_id, data={}).status_code, 403, who)
        self.login("owner")
        self.assertEqual(self.c.get("/purchasing/ref/%d/compare" % ref_id).status_code, 200)


class MoreSuppliersTests(Base):
    """A supplier does not have an item: ask more suppliers, never silently lose the need."""

    def two_item_ref(self, qa=20, qb=10):
        self.login("whmgr")
        self.c.post("/purchasing/ref/new", data={
            "remarks": "split", "item_id[]": [str(A), str(B)], "qty_requested[]": [str(qa), str(qb)],
            "reason[]": ["below_rop", "below_rop"], "action": "submit_ref"})
        ref_id = self.ref_id()
        self.send_rfq(ref_id)
        return ref_id

    def qid(self, supplier):
        return self.be.one("SELECT id FROM quotations WHERE supplier_id = :s ORDER BY id DESC LIMIT 1", s=supplier)["id"]

    def choose(self, ref_id, **choices):
        ids = self.line_ids(ref_id)
        data = {}
        for item, c in choices.items():
            choice, qty = c[:2] if isinstance(c, tuple) else (c, "")
            rid = ids[int(item)]
            data["choice_%d" % rid], data["qty_%d" % rid] = choice, qty
        self.login("whmgr")
        return self.compare_post(ref_id, data=data, follow_redirects=True)

    def reset_alerts(self, item_stock):
        """No alerts yet, and the warehouse holds item_stock = {item: (on_hand, rop)}."""
        self.be.execute("DELETE FROM notification_items")
        self.be.execute("DELETE FROM notifications")
        for item, (on_hand, rop) in item_stock.items():
            self.be.execute("DELETE FROM stock_balances WHERE item_id = :i AND location_id = :l", i=item, l=WH)
            self.be.execute("INSERT INTO stock_balances (item_id, location_id, on_hand, reserved) VALUES (:i, :l, :q, 0)",
                            i=item, l=WH, q=on_hand)
            self.be.execute("DELETE FROM item_location_settings WHERE item_id = :i AND location_id = :l", i=item, l=WH)
            self.be.execute("INSERT INTO item_location_settings (item_id, location_id, rop, max_level, lead_time_days) "
                            "VALUES (:i, :l, :r, 30, 7)", i=item, l=WH, r=rop)
        self.be.commit()

    def active_alert_items(self):
        return [r["item_id"] for r in self.be.all(
            "SELECT ni.item_id FROM notification_items ni JOIN notifications n ON n.id = ni.notification_id "
            "WHERE n.status = 'active'")]

    # ---- a second RFQ for what is still open ----
    def test_a_second_rfq_covers_only_the_items_still_open_and_can_ask_new_suppliers(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])                 # nobody has A
        self.choose(ref_id, **{str(A): "open", str(B): "q:%d" % self.qid(SUP_A)})
        self.approve()
        self.login("whmgr")
        page = self.c.get("/purchasing/ref/%d" % ref_id).get_data(as_text=True)
        self.assertIn("Ask more suppliers", page)
        form = self.c.get("/purchasing/ref/%d/rfq/new" % ref_id).get_data(as_text=True)
        self.assertIn("Items still without a supplier", form)
        self.assertIn("ANSU", form)                                            # item A
        self.assertNotIn("RODEO", form)                                        # item B is already ordered
        self.assertIn("already asked in RFQ-", form)                           # Sup A / Sup B were on RFQ 1
        r = self.c.post("/purchasing/ref/%d/rfq/new" % ref_id, data={"supplier_ids[]": [str(SUP_B)], "reply_deadline": ""})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM rfqs")["n"], 2)
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "rfq_sent")
        # the quotation form now only offers the open item
        q = self.c.get("/purchasing/ref/%d/quotation/new" % ref_id).get_data(as_text=True)
        self.assertIn("ANSU", q)
        self.assertNotIn("RODEO", q)
        prior_supplier = self.c.get("/purchasing/ref/%d/quotation/new?supplier_id=%d"
                                    % (ref_id, SUP_A)).get_data(as_text=True)
        self.assertIn("ANSU", prior_supplier)
        self.assertNotIn("RODEO", prior_supplier)
        # Sup B quotes it under the new RFQ, and the owner can approve it as a second PO
        self.quote(ref_id, SUP_B, lines=[(A, 20, "10.00", 7)])
        self.choose(ref_id, **{str(A): "q:%d" % self.qid(SUP_B)})
        self.approve()
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_orders")["n"], 2)
        self.assertEqual(self.be.one("SELECT status FROM replenishments")["status"], "approved")

    def test_the_same_supplier_across_two_rounds_is_one_approval_and_one_po(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        first_q = self.qid(SUP_A)
        self.send_rfq(ref_id, suppliers=(SUP_A,))                              # round 2 for item A
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 7)])
        second_q = self.qid(SUP_A)
        self.assertNotEqual(first_q, second_q)
        # item B was not re-quoted, so the round-1 line stays valid
        old = self.be.all("SELECT replenishment_item_id, superseded_at FROM quotation_items WHERE quotation_id = :q",
                          q=first_q)
        self.assertEqual([r["replenishment_item_id"] for r in old],
                         [self.line_ids(ref_id)[B]])
        self.assertIsNone(old[0]["superseded_at"])
        self.choose(ref_id, **{str(A): "q:%d" % second_q, str(B): "q:%d" % first_q})
        approvals = self.be.all("SELECT * FROM purchase_approvals")
        self.assertEqual(len(approvals), 1)                                    # one supplier, one approval
        self.assertEqual((approvals[0]["supplier_id"], approvals[0]["basis"], approvals[0]["quotation_id"]),
                         (SUP_A, "quotation", None))                       # two quotations, so no single ref
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_approval_items")["n"], 2)
        self.approve()
        pos = self.be.all("SELECT * FROM purchase_orders")
        self.assertEqual(len(pos), 1)                                          # one supplier, one PO
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM purchase_order_items WHERE po_id = :p",
                                     p=pos[0]["id"])["n"], 2)

    def test_no_second_rfq_when_nothing_is_open_or_while_the_owner_decides(self):
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(A, 20, "10.00", 5), (B, 10, "20.00", 5)])
        self.pending_choice(ref_id, **{str(A): "q:%d" % self.qid(SUP_A), str(B): "q:%d" % self.qid(SUP_A)})
        self.login("whmgr")
        r = self.c.post("/purchasing/ref/%d/rfq/new" % ref_id, data={"supplier_ids[]": [str(SUP_B)]}, follow_redirects=True)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM rfqs")["n"], 1)
        self.assertIn("for approval, so another RFQ cannot be sent", r.get_data(as_text=True))   # owner is deciding
        self.approve()
        self.login("whmgr")
        r = self.c.post("/purchasing/ref/%d/rfq/new" % ref_id, data={"supplier_ids[]": [str(SUP_B)]}, follow_redirects=True)
        self.assertEqual(self.be.one("SELECT COUNT(*) AS n FROM rfqs")["n"], 1)                 # everything is ordered

    def test_choose_suppliers_screen_links_to_a_new_rfq_when_nobody_quoted(self):
        ref_id = self.two_item_ref()
        self.be.execute("DELETE FROM supplier_items")                          # no agreed prices either
        self.be.commit()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        self.login("whmgr")
        page = self.compare_get(ref_id).get_data(as_text=True)
        self.assertIn("No supplier has quoted this item yet", page)
        self.assertIn("/rfq/new", page)
        self.assertIn('name="choice_%d" value="open"' % self.line_ids(ref_id)[A], page)

    def test_a_rejected_approval_no_longer_leaves_an_item_given_up_by_accident(self):
        """Choosing suppliers keeps unsupplied items OPEN (not given up), so a rejection loses nothing."""
        ref_id = self.two_item_ref()
        self.quote(ref_id, SUP_A, lines=[(B, 10, "20.00", 5)])
        self.pending_choice(ref_id, **{str(A): "open", str(B): "q:%d" % self.qid(SUP_A)})
        aid = self.be.one("SELECT id FROM purchase_approvals")["id"]
        self.login("owner")
        self.c.post("/purchasing/approvals/%d" % aid, data={"decision": "reject", "remarks": "price too high"})
        self.assertEqual(self.be.one("SELECT SUM(qty_dropped) AS n FROM replenishment_items")["n"], 0)
        from app import ref_coverage as cov
        with self.app.app_context():
            self.assertEqual({l["item_id"]: l["open"] for l in cov.coverage(ref_id)}, {A: 20, B: 10})

    # ---- owner and warehouse manager manage suppliers and agreed prices ----
    def test_owner_and_warehouse_manager_can_both_manage_suppliers_and_agreed_prices(self):
        for who in ("owner", "whmgr"):
            self.login(who)
            page = self.c.get("/purchasing/suppliers").get_data(as_text=True)
            self.assertIn("+ New supplier", page, who)
            r = self.c.post("/purchasing/suppliers/new", data={
                "supplier_name": "Supplier by %s" % who, "email": "%s@example.com" % who, "is_active": "1", "is_regular": "1",
                "item_id[]": [str(A)], "agreed_price[]": ["99.50"], "valid_from[]": ["2026-01-01"], "valid_to[]": [""]})
            self.assertEqual(r.status_code, 302, who)
            sid = self.be.one("SELECT id FROM suppliers WHERE supplier_name = :n", n="Supplier by %s" % who)["id"]
            self.assertEqual(self.c.get("/purchasing/suppliers/%d/edit" % sid).status_code, 200, who)
            price = self.be.one("SELECT agreed_price FROM supplier_items WHERE supplier_id = :s", s=sid)
            self.assertAlmostEqual(float(price["agreed_price"]), 99.5, places=2)
        # another supplier edited by the other role
        self.login("owner")
        sid = self.be.one("SELECT id FROM suppliers WHERE supplier_name = 'Supplier by whmgr'")["id"]
        r = self.c.post("/purchasing/suppliers/%d/edit" % sid, data={
            "supplier_name": "Supplier by whmgr", "email": "whmgr@example.com", "is_active": "1", "is_regular": "1",
            "item_id[]": [str(A)], "agreed_price[]": ["88.00"], "valid_from[]": ["2026-01-01"], "valid_to[]": [""]})
        self.assertEqual(r.status_code, 302)
        self.assertAlmostEqual(float(self.be.one("SELECT agreed_price FROM supplier_items WHERE supplier_id = :s", s=sid)["agreed_price"]), 88.0, places=2)

    def test_staff_cannot_manage_suppliers(self):
        for who in ("shopmgr", "shopstaff", "whstaff"):
            self.login(who)
            self.assertEqual(self.c.get("/purchasing/suppliers/new").status_code, 403, who)


if __name__ == "__main__":
    unittest.main()
