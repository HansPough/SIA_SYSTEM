"""Account management: everyone changes their own password; the owner reads the audit log."""
import json
import unittest

from werkzeug.security import generate_password_hash

from test_purchasing_screens import Base, SUP_A
from app import account_ops, admin_ops


class AccountTests(Base):
    def setUp(self):
        super().setUp()
        for name in ("owner", "whmgr", "shopmgr"):
            self.be.execute("UPDATE users SET password_hash = :h WHERE id = :i",
                            h=generate_password_hash("old-password-1"), i=self.uid[name])
        self.be.commit()

    def change(self, who, current="old-password-1", new="new-password-2", confirm=None):
        self.login(who)
        return self.c.post("/account", data={"current_password": current, "new_password": new,
                                             "confirm_password": new if confirm is None else confirm},
                           follow_redirects=True)

    def audit(self, action):
        return self.be.all("SELECT * FROM audit_log WHERE action = :a ORDER BY id", a=action)

    # ---- my account --------------------------------------------------------------------------------

    def test_every_role_has_an_account_page_and_a_menu_link(self):
        for who in ("owner", "whmgr", "whstaff", "shopmgr", "shopstaff"):
            self.login(who)
            page = self.c.get("/account").get_data(as_text=True)
            self.assertIn("Change password", page, who)
            self.assertIn('href="/account"', self.c.get("/").get_data(as_text=True), who)
        self.assertEqual(self.c.get("/account").status_code, 200)

    def test_the_page_shows_who_you_are_but_not_the_password_hash(self):
        self.login("whmgr")
        page = self.c.get("/account").get_data(as_text=True)
        self.assertIn("whmgr", page)
        self.assertIn("<dt>Role</dt><dd>Warehouse Manager</dd>", page)        # the readable role, not the code
        self.assertNotIn("pbkdf2", page)
        self.assertNotIn("scrypt", page)

    def test_changing_the_password_works_and_the_old_one_stops_working(self):
        r = self.change("whmgr")
        self.assertIn("Password changed.", r.get_data(as_text=True))
        self.c.get("/logout")
        bad = self.c.post("/login", data={"username": "whmgr", "password": "old-password-1"})
        self.assertIn("Invalid username or password", bad.get_data(as_text=True))
        good = self.c.post("/login", data={"username": "whmgr", "password": "new-password-2"})
        self.assertEqual(good.status_code, 302)

    def test_the_wrong_current_password_a_short_one_a_mismatch_and_a_repeat_are_refused(self):
        cases = [({"current": "nope-nope-1"}, "current password is not correct"),
                 ({"new": "short"}, "at least 8 characters"),
                 ({"confirm": "different-pass-3"}, "do not match"),
                 ({"new": "old-password-1"}, "same as the current one")]
        for kw, message in cases:
            r = self.change("shopmgr", **kw)
            self.assertIn(message, r.get_data(as_text=True), kw)
        self.assertEqual(self.audit("password_change"), [])
        self.c.get("/logout")
        self.assertEqual(self.c.post("/login", data={"username": "shopmgr", "password": "old-password-1"}).status_code, 302)

    def test_the_change_is_logged_without_the_password(self):
        self.change("whmgr")
        row = self.audit("password_change")[0]
        self.assertEqual((row["user_id"], row["table_name"], row["record_id"]), (self.uid["whmgr"], "users", self.uid["whmgr"]))
        self.assertIsNone(row["new_values"])
        self.assertNotIn("new-password-2", json.dumps([dict(r) for r in self.be.all("SELECT * FROM audit_log")], default=str))

    def test_someone_else_cannot_change_my_password(self):
        self.change("owner")
        self.login("whmgr")
        self.assertEqual(self.c.get("/account").status_code, 200)             # only ever their own
        with self.assertRaises(Exception):
            account_ops.change_password(self.uid["whmgr"], "new-password-2", "x" * 9, "x" * 9)

    # ---- sign-in is logged -------------------------------------------------------------------------

    def test_a_failed_sign_in_is_logged_with_the_username_and_a_good_one_with_the_ip(self):
        self.c.get("/logout")
        self.c.post("/login", data={"username": "whmgr", "password": "wrong"})
        self.c.post("/login", data={"username": "nobody", "password": "wrong"})
        failed = self.audit("login_failed")
        self.assertEqual([json.loads(r["new_values"])["username"] for r in failed], ["whmgr", "nobody"])
        self.assertEqual(failed[0]["user_id"], self.uid["whmgr"])
        self.assertIsNone(failed[1]["user_id"])
        self.c.post("/login", data={"username": "whmgr", "password": "old-password-1"})
        ok = self.audit("login")[-1]
        self.assertTrue(ok["ip_address"])


class AuditLogTests(Base):
    def setUp(self):
        super().setUp()
        self.make_ref()
        self.owner_sees = lambda url="/admin/audit": self.page_as("owner", url)

    def test_only_the_owner_reads_the_audit_log_and_it_is_in_the_admin_menu(self):
        for who in ("whmgr", "whstaff", "shopmgr", "shopstaff"):
            self.login(who)
            self.assertEqual(self.c.get("/admin/audit").status_code, 403, who)
        page = self.owner_sees("/")
        self.assertIn("/admin/audit", page)
        self.assertIn(">Audit log<", page)

    def test_it_lists_who_did_what_to_which_record_newest_first(self):
        page = self.owner_sees()
        for heading in ("When", "Who", "Action", "Record", "Changes", "IP"):
            self.assertIn(">%s</th>" % heading, page)
        self.assertIn("whmgr", page)
        self.assertIn("REF", page)
        self.assertIn('href="/purchasing/ref/1"', page)                       # the record opens
        rows = admin_ops.list_audit()["rows"]
        self.assertEqual([r["id"] for r in rows], sorted((r["id"] for r in rows), reverse=True))

    def test_filters_narrow_it_down_by_person_action_record_and_date(self):
        by = lambda **kw: admin_ops.list_audit(**kw)["total"]
        everything = by()
        self.assertGreater(everything, 1)
        self.assertEqual(by(user_id=self.uid["whstaff"]), 0)
        self.assertEqual(by(action="no_such_action"), 0)
        self.assertGreater(by(table_name="replenishments"), 0)
        self.assertLess(by(table_name="replenishments"), everything)
        self.assertEqual(by(date_from="2999-01-01"), 0)
        self.assertEqual(by(date_to="2000-01-01"), 0)
        self.assertEqual(by(date_from="2000-01-01", date_to="2999-01-01"), everything)
        self.assertGreater(by(q="whmgr"), 0)
        self.assertEqual(by(q="zzzz-nothing"), 0)
        page = self.owner_sees("/admin/audit?action=no_such_action")
        self.assertIn("Nothing logged for these filters.", page)

    def test_the_filter_choices_come_from_what_was_logged(self):
        choices = admin_ops.audit_choices()
        self.assertIn("create", choices["actions"])
        self.assertIn("replenishments", choices["tables"])
        whmgr_name = self.be.one("SELECT full_name FROM users WHERE id = :i", i=self.uid["whmgr"])["full_name"]
        self.assertIn(whmgr_name, [u["full_name"] for u in choices["users"]])

    def test_changes_show_only_what_changed_and_never_a_secret(self):
        d = admin_ops.describe_changes({"status": "draft", "qty": 5}, {"status": "submitted", "qty": 5, "ref_no": "R-1"})
        self.assertEqual(d, [("status", "draft", "submitted"), ("ref no", None, "R-1")])
        hidden = admin_ops.describe_changes({"password_hash": "abc"}, {"password_hash": "xyz"})
        self.assertEqual(hidden, [("password hash", "hidden", "hidden")])
        self.assertEqual(admin_ops.describe_changes(None, None), [])
        self.assertEqual(admin_ops.describe_changes('{"a": 1}', '{"a": 2}'), [("a", "1", "2")])      # text from SQLite
        self.assertEqual(admin_ops.describe_changes({"note": "x" * 200}, {})[0][1].endswith("…"), True)

    def test_audit_change_preview_can_expand_accessibly(self):
        self.be.execute(
            "INSERT INTO audit_log (user_id, action, table_name, record_id, old_values, new_values) "
            "VALUES (:u, 'update', 'users', :r, '{}', :n)",
            u=self.uid["owner"], r=self.uid["owner"],
            n=json.dumps({"field%d" % i: i for i in range(6)}))
        self.be.commit()
        self.login("owner")
        page = self.c.get("/admin/audit").get_data(as_text=True)
        self.assertIn("<details>", page)
        self.assertRegex(page, r"\+2 more\s+— show all changes")
        self.assertIn("field5", page)

    def test_a_user_edit_is_in_the_log_and_the_user_page_links_to_their_history(self):
        self.login("owner")
        user = self.be.one("SELECT * FROM users WHERE id = :i", i=self.uid["whstaff"])
        self.c.post("/admin/users/%d/edit" % user["id"], data={
            "username": user["username"], "full_name": "Renamed Person", "email": "", "role_id": user["role_id"],
            "location_id": user["location_id"] or "", "is_active": "on", "password": ""})
        page = self.owner_sees("/admin/audit?table=users&action=update")
        self.assertIn("Renamed Person", page)
        self.assertIn("full name", page)
        self.assertNotIn("password reset", page)                              # only when one was set
        row = self.be.one("SELECT old_values, new_values FROM audit_log WHERE table_name = 'users' AND action = 'update'")
        self.assertEqual(json.loads(row["new_values"])["full_name"], "Renamed Person")
        self.assertNotEqual(json.loads(row["old_values"])["full_name"], "Renamed Person")   # before and after are both kept
        edit = self.owner_sees("/admin/users/%d/edit" % user["id"])
        self.assertIn("/admin/audit?user_id=%d" % user["id"], edit)
        self.assertIn("Reset password", edit)

    def test_resetting_a_password_is_logged_but_never_the_password(self):
        self.login("owner")
        user = self.be.one("SELECT * FROM users WHERE id = :i", i=self.uid["whstaff"])
        self.c.post("/admin/users/%d/edit" % user["id"], data={
            "username": user["username"], "full_name": user["full_name"], "email": "", "role_id": user["role_id"],
            "location_id": user["location_id"] or "", "is_active": "on", "password": "brand-new-pass-7"})
        page = self.owner_sees("/admin/audit?table=users&action=update")
        self.assertIn("password reset", page)
        self.assertNotIn("brand-new-pass-7", json.dumps([dict(r) for r in self.be.all("SELECT * FROM audit_log")], default=str))
        self.c.get("/logout")
        ok = self.c.post("/login", data={"username": user["username"], "password": "brand-new-pass-7"})
        self.assertEqual(ok.status_code, 302)                                   # and the reset really works

    def test_the_users_list_shows_the_last_login(self):
        page = self.owner_sees("/admin/users")
        self.assertIn(">Last login</th>", page)
        self.assertIn("Never", page)
        self.c.get("/logout")
        self.be.execute("UPDATE users SET password_hash = :h WHERE id = :i",
                        h=generate_password_hash("some-password-9"), i=self.uid["whmgr"])
        self.be.commit()
        self.c.post("/login", data={"username": "whmgr", "password": "some-password-9"})
        rows = {r["username"]: r["last_login"] for r in admin_ops.list_users()["rows"]}
        self.assertTrue(rows["whmgr"])
        self.assertIsNone(rows["owner"])


if __name__ == "__main__":
    unittest.main()
