# Module 3 — Purchasing (what was built)

The warehouse restocks through a **REF** (replenishment form). After the owner approves the
REF, the warehouse asks suppliers for quotations (**RFQ**) and records replies. The owner
chooses suppliers; each choice is approved and immediately creates a draft **purchase order
(PO)**. The warehouse manager sends the PO, and Delivery receives the goods later (Module 4).

Files:

- `app/purchasing_ops.py` — queries and save workflows (new).
- `app/blueprints/purchasing.py` — the 17 screens/actions, thin routes.
- `app/templates/purchasing/` — 17 templates with real data.
- `tests/test_purchasing_screens.py` — 68 click-through tests.

Nothing here changes stock. Receiving (Delivery) is what will call the Inventory stock
functions.

## Flow

```
restock alert ──► REF draft
                   │
                   ▼
             pending_owner
                   │ owner approves & signs
                   ▼
                submitted
                  /   \
     RFQ to suppliers   regular supplier's agreed price
          │                          │
   quotations (one per supplier)    │
          \                          /
           owner chooses an offer
                   │
             PO (draft) ─► sent ─► Delivery receives goods
```

## Screens

| Screen | Route | Who |
|---|---|---|
| Restock alert list / detail | `/purchasing/alerts`, `/<id>` | warehouse manager |
| REF list | `/purchasing/ref` | warehouse manager (own warehouse), owner (all) |
| REF new (from an alert or blank) | `/purchasing/ref/new` | warehouse manager |
| REF detail (+ submit a draft) | `/purchasing/ref/<id>` | same as the list |
| REF cancel | `/purchasing/ref/<id>/cancel` | warehouse manager |
| New RFQ | `/purchasing/ref/<id>/rfq/new` | warehouse manager |
| Record quotation | `/purchasing/ref/<id>/quotation/new` | warehouse manager |
| Choose suppliers (task list) | `/purchasing/choose-suppliers` | owner |
| Choose supplier (compare) | `/purchasing/ref/<id>/compare` | owner |
| Approval list (REFs waiting) | `/purchasing/approvals` | owner, warehouse manager (own warehouse) |
| Supplier choices (award history) | `/purchasing/supplier-choices` | owner, warehouse manager (own warehouse) |
| Approval detail (approve/reject) | `/purchasing/approvals/<id>` | owner |
| Withdraw a pending approval | `/purchasing/approvals/<id>/withdraw` (POST) | the warehouse manager who submitted it |
| PO list / detail (+ mark sent) | `/purchasing/po`, `/<id>` | warehouse manager, owner, warehouse staff |
| Suppliers list | `/purchasing/suppliers` | warehouse manager, owner |
| Supplier new / edit (with agreed prices) | `/purchasing/suppliers/new`, `/<id>/edit` | warehouse manager |

## Supplier names are hidden while the owner chooses

The owner sees **Supplier A, Supplier B...** (never the name, contact or email) on the compare screen, on the REF page's replies table and on the RFQ page and its documents, so the choice is made on price, quantity and lead time. The real name shows on the PO and its approval record once the PO exists. The warehouse manager always sees real names. Letters follow the order suppliers were first asked on the REF's RFQs, then regular suppliers with an agreed price. Set `MASK_SUPPLIERS=0` (environment or `.env`) to show names everywhere.

The owner gets a **To do → Choose suppliers** item (sidebar badge, bell row **REFs ready for supplier choice**, dashboard tile) when the latest RFQ's replies are **closed** or its deadline has passed, and an active supplier has at least one unexpired, priced quotation. The task page lists those REFs with a **Choose suppliers** button. The result is kept under **Purchasing → Supplier choices** as award history. Legacy pending decisions are no longer listed there; they stay reachable by their direct approval link.

## Progress strips

The shared numbered strip for REFs, requisitions, POs, transfers, adjustments and discrepancies is derived from document status (`app/progress.py`). The REF's separate seven-step workflow and its role-specific *Next:* instruction come from `purchasing_ops.ref_flow`; for `rfq_sent`, that instruction also depends on supplier replies and whether an open item has a selectable offer (including a valid agreed price).

## Who sends the PO

The owner chooses the supplier, which saves the approved choice and immediately creates a draft PO. The owner edits it before sending (expected date, terms) and cancels it. **The warehouse manager of that warehouse sends the PO** (Sign & send PO) and the manager's bell says *POs ready to send*; the owner is not alerted. The PO's second signature line is "Sent to supplier by (Warehouse)".

## Owner decisions need nothing from anyone else

The owner can review **any** adjustment, whoever raised it, and no owner decision asks for a written reason: approving or rejecting a REF, a supplier, an adjustment or a void request. Managers still have to give remarks when they review.

## Documents

No explanatory footer: each document ends with `Ref <12-character fingerprint>` only, on screen and in the PDF, and the "Generated automatically..." note is gone. The Note/Remarks column of an items table appears only when at least one line has a note.

## Accounts and the audit log

* **My account** (every role, from the top-right menu): shows the name, username, role, location and email, and changes the person's own password (current password, new password at least 8 characters, confirmation). The change is logged; the password never is.
* **Admin > Users** (owner): create and edit users, change a name, email, role or location, deactivate, and **Reset password** (blank keeps the current one). The list shows each person's **last login** and the edit page links to their history.
* **Admin > Audit log** (owner only): who, what, which record, what changed (old to new, secrets hidden), and the IP address. Filter by person, action, record type, date range or search text. Failed sign-ins are logged with the username that was tried.

## Plain forms

Optional free-text boxes were removed from the creation forms: remarks on a requisition, REF, stock count, adjustment, sale, transfer assignment and the two receiving forms; terms on the RFQ and the approval screen; notes on a quotation; the per-row notes on the count sheet and the adjustment form; the customer name on a sale. The database columns are unchanged, so older records still show what was written. A reason is still asked where a rule needs one: rejecting, voiding, cancelling, and a transfer line sent short. PO terms can still be set on the Edit PO screen.

Buttons are text only, the REF progress is a plain line of steps, and the REF and RFQ pages end with a History list instead of repeating the document's details.

## Supplier did not offer an item, or will not quote (migration 022)

* **One line:** tick **Not offered** on the quotation line. Quantity becomes 0, the price is cleared and the line is skipped when saved. A price of 0 on an offered line shows "Enter the price, or tick Not offered."
* **Whole supplier:** use **Supplier declined** to record an explicit decline. It shows as *Declined* and counts as a reply. Any prices that supplier gave earlier on this RFQ are cleared. A real quotation recorded later replaces the decline. An empty ordinary quotation submission is rejected and leaves the existing quotation unchanged.
* **Save quotation** returns to the RFQ page. The warehouse manager selects the next supplier from the RFQ's Suppliers table.
* Run `database/migrations/022_rfq_declined.sql` once.

## Documents

Documents show their status in the toolbar and in the PDF header beside the date, so cancelled documents retain an explicit cancellation label. The RFQ shows no status, and its details box holds only the reply-by date (plus the invited suppliers on the internal copy).

## RFQ replies and "waiting for you" alerts

* **Replies area** (REF page and RFQ page, `purchasing/_rfq_replies.html`): one block per RFQ. The summary line shows `n of m replied`, the **lowest comparable quote** (with the supplier's name), the reply-by date and a link to the RFQ. Open the RFQ page to access its PDF. Under it, one row per supplier with a column for each fact: **Supplier, Status, Sent, Replied, Items, Quote, Actions**. Quotes are right-aligned, bold, in tabular numbers with the peso sign (`peso` filter). Dates are short (`day` filter: "Nov 25"). A round with more than five suppliers starts folded; older rounds start folded too.
* **"Lowest" only counts quotes that cover every item of the RFQ.** A supplier that quoted 1 of 2 items has a smaller total that cannot be compared, so it is flagged ("1 of 2") and never called lowest. A quote replaced by a later one shows as *Replaced*.
* **Alerts:** the warehouse manager's bell shows **POs ready to send** (draft POs in that warehouse). The manager also sees **REFs ready for RFQ** (owner-approved REFs with no RFQ yet) on *Replenishments (REF)*. Each disappears as soon as its action is completed.

## Order of work: the owner decides twice (migration 021)

1. The warehouse manager signs and submits the **REF**. Its status is **Waiting for approval** (`pending_owner`).
2. The **owner approves the REF** (or rejects it; rejection remarks are optional, and rejection cancels it). Approving signs the REF's "Approved by (Owner)" line and sets it to **Ready for RFQ** (`submitted`). Until then there is no RFQ, no quotation and no supplier choice for that REF.
3. The warehouse manager sends the **RFQ** and **records each supplier's reply**. Only the manager types replies; the owner can read them but not enter them.
4. The **owner chooses the supplier** for each item from the replies. The system derives quantities from remaining need and each offer; **Create PO** saves the approved choice and immediately creates a draft PO for each supplier. The warehouse manager sends the PO. There is no second approval for this path; the approved choice is kept as history under **Purchasing → Supplier choices**.

* The owner finds REFs waiting in **Approvals** (the page lists only REFs), in the sidebar badge and in the dashboard "Approvals" tile. RFQs ready for a supplier choice appear separately under **To do → Choose suppliers**.
* REFs already past `draft` when migration 021 ran stay as they are and are treated as already approved. Nothing in flight stops.
* Who decided, when and what they wrote are kept in `replenishments.owner_decided_by / owner_decided_at / owner_remarks`.

## Choosing suppliers: how offers are compared

The screen shows one card per item with every offer in aligned columns: unit price, how far above the lowest, quantity it can supply, lead time, valid until, and the total for the quantity needed.

* **One flat "Lowest price" label** (`purchasing_ops._annotate_offers`) on every offer tied at the lowest price, given only when there are at least two different prices. There is no 2nd or 3rd place and no gradients.
* **Other labels** appear only when they tell you something the columns do not: *Fastest* (shortest stated lead time, only when lead times differ), *Agreed price*, *Short by N*, *Expired*.
* **No order-quantity box.** The system derives the order quantity from the REF's remaining need and the supplier's available quantity. A line left open stays open for another round.
* Each item card has three parts: its own numbers (requested, ordered, still needed), the offers table, and a footer with the selected supplier and subtotal.
* The labels are display only. They never change which offer is pre-selected (the cheapest offer that covers the full quantity).
* **Legacy pending approvals** show, under each item, the chosen price against every other offer in one table: Supplier, Basis, Unit price, Lead time, Total for the quantity, and *Against chosen* (the difference in ₱ and %). If a cheaper offer was passed over, the table opens by itself ("2 cheaper offers not chosen"); if the chosen price is the lowest it stays folded ("Lowest of 3 offers"). A cheaper offer that cannot cover the quantity says by how much it falls short.

## RFQ document and button standard (migration 020)

* **The RFQ is a document.** *Sign & create RFQ* signs it (Prepared by, warehouse manager), freezes the items it asks about in `rfq_items` (a later round lists only what was still open) and opens the RFQ page at `/purchasing/ref/<id>/rfq/<rfq_id>`. The document lists the items (with brand, size and part no. under each name), **Unit price**, **Amount** and total, with no status badge. A supplier's copy shows the prices that supplier quoted; the internal copy shows dashes. The page also has a **Suppliers** tracker (copy, PDF, record reply, replied or waiting) and the lifecycle. `/documents/RFQ/<id>` and `.pdf` work like every other document.
* **One copy per supplier.** `?supplier=<id>` addresses the copy to that supplier and does not name the others; without it the copy is internal and lists everyone invited. The addressee is not part of the content fingerprint, so a supplier copy never shows "changed after signing".
* **Older RFQs.** Run `database/migrations/020_rfq_document.sql` once (it also allows `RFQ` in the `document_signatures` check). For a single-round REF, it fills every REF item even when a partial quote already created rows. For ambiguous multi-round history, it keeps quote-derived rows and reconstructs every REF item only when a round has no rows. An RFQ with no `rfq_items` rows falls back to the REF's items, and a manager can sign it from its page.
* **REF page.** A seven-step strip (REF, initial owner decision, RFQ, Quotes, Supplier choice, Purchase order, Receiving) with one *Next:* sentence (`purchasing_ops.ref_flow`). Regular purchasing actions appear once, in the bottom bar; they are not duplicated as header buttons.
* **Quotations.** The single **Save quotation** button returns to the RFQ page. The manager selects the next supplier from the RFQ's supplier table.
* **Press once.** The script skips opted-out forms (`data-no-guard`) and forms whose target is not the current page. For an eligible submission, it shows a loading indicator when a matching button is found and suppresses repeat submissions only while the guard is active. The guard releases after 20 seconds even if the request has not returned. The button is deliberately not `disabled` (that would drop its `action` value).

## Decisions made while building it

| Topic | Decision |
|---|---|
| Prices | Purchasing **does** use prices: `quotation_items.unit_price`, `supplier_items.agreed_price`, `purchase_order_items.unit_price`. The handoff's "no unit prices" decision was about Inventory/sales; the purchasing schema and the owner's "approve supplier and price" role need them. |
| Money | Validated and rounded to 2 decimals here, passed to SQL as strings, so PostgreSQL `NUMERIC` and SQLite store the same value. Templates print with a `money` filter. |
| Completing the restock alert | Submitting the **REF** (not a draft) takes the REF's items off the alert. The alert is completed (status, `closed_by`, `closed_at`, audit row) only when no item rows are left, so items left out of that REF stay on the alert. |
| REF drafts | A draft can be submitted from the REF detail page. |
| RFQ email | The system does **not** send email. "Send RFQ" records the RFQ as sent (`sent_at`, `rfq_suppliers.sent_at`) and the warehouse emails the suppliers itself. The page says so. |
| RFQ rounds | One RFQ per round, each sent to any number of suppliers. **Ask more suppliers** sends a new round covering only the items still open; the REF page groups the suppliers and replies under their RFQ number, with the note "One RFQ per round". A second round is how you follow up on a supplier who had no stock. |
| Quotations | One per supplier per RFQ. Saving the same supplier again **replaces** their lines and totals. `qty_offered` can be less than requested (0 = not offered). |
| Quotation supplier list | Every **active** supplier is listed, with the ones the RFQ was sent to first. A supplier who replied but was not recorded as sent is accepted and added to `rfq_suppliers` (with `sent_at` left empty), instead of refusing the reply. |
| Quotation prices | Opening the page selects the RFQ supplier and fills the unit-price boxes from that supplier's valid `supplier_items.agreed_price` rows, so 40+ lines do not have to be typed. Opening a supplier who already has a quotation reloads that quotation's quantities and prices; the screen says the user must change a price to what the supplier actually quoted. A unit price must be more than zero: an item the supplier did not offer is entered with **quantity 0**, not price 0. A stored 0-price line is never offered on **Choose suppliers** (the screen names that supplier and asks for the quotation again), so it cannot become the "cheapest" preselected supplier. |
| Quotation expiry | A quotation whose `valid_until` is before today is never offered on **Choose suppliers**, and a stale choice is rejected before a PO can be created (record a fresh quotation first). When the same regular supplier has a valid agreed price for that item, their agreed price is offered in place of the expired quotation (labelled "agreed price"); an expired quotation only blocks the supplier when there is no agreed price to fall back to. |
| Quotation rounds | The Record quotation screen loads the supplier's **newest reply on the REF**, whichever RFQ round it came from, so a later round starts from their earlier quantities and prices. Saving records the reply under the current RFQ. A line re-quoted in a later round marks the older line `superseded_at`, and Choose suppliers ignores superseded lines, so a stale round-1 price can never win as "cheapest". Lines for items the supplier did not re-quote stay valid. A quotation whose lines were all replaced shows "replaced by a later quotation" on the REF page. |
| Agreed-price prefill | Prices filled from `supplier_items.agreed_price` are labelled "agreed price" in the row and explained above the items table, so they are not mistaken for the supplier's reply. The label clears when the user types the quoted price. |
| Reply deadline | Must be **today or later**; a past date is rejected. |
| Due date | The PO due date is **today + the longest lead time** on the selected quotation lines. It cannot be earlier than that; if left blank, the system fills it in. Agreed-price-only lines have no lead time, so a due date is optional there. |
| Partial quotation | A quotation does not have to cover every REF line: items it does not offer simply stay open, and can go to another supplier, a later RFQ round, or a regular supplier's agreed price. The approval page lists the lines still open for the REF so the owner knows what the PO does not cover. |
| ROP = 0 | A ROP of 0 is a real threshold, not "not set up": the item appears on the restock alert as soon as available stock reaches 0. Only an item with **no** `item_location_settings` row is treated as not configured. |
| Choosing a supplier | **Choose suppliers** splits an REF **item by item**: each open item is sent to exactly one supplier — a recorded quotation, or a regular supplier's valid agreed prices — or kept open. A supplier who quoted an item appears **once**, with the quotation; their agreed price is only offered for items they did not quote (or quoted with an expired or exhausted quotation). The initial preselection chooses the cheapest offer that can cover the full required quantity when such an offer exists; a cheaper offer with insufficient availability does not displace it. If no offer covers the full quantity, the system preselects an offer with the greatest available quantity. A **Quick select** bar is separate: **Cheapest per item** resets every row to its lowest-priced valid offer, or a supplier action picks that supplier everywhere they have a valid offer; each supplier pill shows their item coverage and grand total at max quantities (e.g. "Sup A (2/2 · 400.00)"), and items a supplier does not cover keep their current selection. The system derives each order quantity from remaining need and supplier availability. A **split preview** shows, per supplier, the item count, the lines and estimated PO total. **Create PO** saves the approved choice and immediately creates a draft PO for each supplier; the warehouse manager sends it. This path is distinct from legacy pending approvals, which still need a separate decision. Mixed quotation/agreed-price lines from one supplier are grouped into one PO. |
| REF page next steps | Regular purchasing actions appear only in the **bottom action bar**, not as duplicate header buttons. |
| Approving | Owner only for legacy pending choices. Approval creates the **PO as a draft** (no email) and writes the audit row. The REF becomes `approved` only when no quantity remains open; if rejected quantities remain open, it returns to `rfq_sent`. Set PO terms on **Edit PO** after approval. The due date is filled from the selected lead times during approval and can be changed on Edit PO (but the create step enforces the lead-time minimum). The warehouse manager sends the PO. |
| Rejecting | Remarks are optional. Rejecting a REF cancels it whether or not a remark is entered. For legacy supplier choices, the owner can reject without a written reason; rejected lines return to the warehouse and no PO is made. |
| Edit PO | A `draft` PO can change its due date and terms. Items and prices stay as the owner approved them; cancel and re-order if they must change. |
| Cancel PO | A `draft` or `sent` PO can be cancelled with a reason. If no other PO is active for the REF, the REF returns to `rfq_sent` when an RFQ already exists, so the warehouse can continue that round; without an RFQ it returns to `submitted`. A partially received PO cannot be cancelled. |
| Supplier returns | Removed. Goods that are short or rejected at receiving are handled by the discrepancy report. The tables `supplier_returns` and `supplier_return_items` stay in the database so old data is kept, but no screen uses them. |
| Cancel REF | `draft`, `pending_owner`, `submitted` or `rfq_sent` can be cancelled with a reason. `for_approval` cannot be cancelled (the owner must decide first); approved/receiving/closed cannot either. Cancelling also closes the RFQ. |
| Withdraw approval | The **Withdraw** button on the approval row of the REF page deletes a `pending` approval before the owner acts: the lines are free again, the REF returns to `submitted`/`rfq_sent`, and the items can go to another supplier or an agreed price. Only the account that submitted it (same warehouse manager) can withdraw; an approved or rejected approval cannot be withdrawn (`for_approval` otherwise waits for the owner's decision). |
| Receiving | Delivery's `delivery.receiving_check` screen records the RM; accepted stock is added and short/rejected stock opens a DR. |
| PO numbers | `inv.next_doc_no("PO")`; REF/RFQ use `REF`/`RFQ`. A failed save rolls back, so no number is burned. |

## Database rows written

- `replenishments` + `replenishment_items` (create/submit/cancel); shortage lines can point at
  the waiting RF (`rf_id`). The line `reason` is `below_rop`, `shortage` or `manual`; a `manual`
  line is one the warehouse manager raises even though the item is not below ROP.
- `notifications` (the REF's items are removed when it is submitted; completed only when the alert is empty),
  `audit_log` for every action.
- `rfqs`, `rfq_suppliers`, `quotations`, `quotation_items`.
- `purchase_approvals` (pending → approved/rejected).
- `purchase_orders` + `purchase_order_items` (draft → sent; expected date and terms on approval; edit/cancel).
- `supplier_returns` + `supplier_return_items` (draft → confirmed/cancelled). Confirming writes a negative
  `stock_ledger` row with `ref_type='SR'` and saves `credit_amount`.
- `suppliers` + `supplier_items` (agreed prices, upsert by supplier + item + valid_from).

## Demo suppliers and agreed prices

For development only:

```powershell
python scripts/seed_demo_suppliers.py
```

It creates/updates four suppliers and gives **every active item** an agreed price for each
**regular** supplier:

| Supplier | Regular | Agreed prices |
|---|---|---|
| Demo Supplier (if it already exists) | yes | 416 items |
| Northern Tire Trading | yes | 416 items |
| Metro Rubber Supply | yes | 416 items (about 7% higher) |
| Highland Wheels Corp | no | none — quotes through an RFQ |
| Prime Tubes & Flaps | no | none — quotes through an RFQ |

The prices are fake but stable: tires 5,200–14,999, tubes 320–799, flaps 160–399, rims/other
850–4,049, valid from `2026-01-01` with no end date. Non-regular suppliers have no agreed
prices on purpose — that is what makes the RFQ/quotation path different. Never use this on
the real database; delete the demo suppliers before go-live.

## Tests

`python -m unittest discover tests -v` → **509 tests, all passing** on the SQLite test schema
(Inventory, Requisition, Purchasing, Delivery, admin/login and printable documents).

A full flow was also run by hand on PostgreSQL: supplier → REF → RFQ → quotation → compare →
owner choice → draft PO → warehouse manager sends it. Totals and statuses were correct.

Not done by design: sending email, receiving goods (Module 4), editing a REF after it is
submitted.
