"""
customer_erp.py — ERP A: MECATECH Industries (customer side, SAP MM logic).

Business role:
    Simulates the purchasing part of the Procure-to-Pay process:
    - creation of purchase orders            (SAP: ME21N, tables EKKO / EKPO)
    - display and listing of purchase orders (SAP: ME23N, ME2L)
    - purchase order status management

    - sending of the purchase order by EDI   (SAP: output type NEU, medium 6
                                                -> outbound IDoc ORDERS / ORDERS05)

    - reception of the order confirmation    (SAP: process code ORDR /
      ORDRSP and update of the PO               IDOC_INPUT_ORDRSP, vendor confirmations EKES)
"""

from datetime import date, timedelta

import edi_generator
import error_management
from config import ARCHIVE_DIR, ERROR_DIR, OUTBOX_DIR, SYSTEMS
from db import transaction
from edi_parser import ParseError, parse_idoc
from mapping_engine import iso_date, to_number
from validation import validate_ordrsp

SYSTEM = "customer"
FIRST_PO_NUMBER = 4500000001          # standard SAP MM number range for purchase orders
ITEM_STEP = 10                        # SAP item numbering: 10, 20, 30...

VALID_PO_STATUSES = {"CREATED", "SENT", "CONFIRMED",
                     "PARTIALLY_CONFIRMED", "REJECTED", "ERROR"}


class PurchaseOrderError(Exception):
    """Business error raised when a purchase order is not valid (like an ME21N error message)."""


# ---------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------
def _next_po_number(connection) -> str:
    """Return the next free purchase order number (internal number assignment)."""
    row = connection.execute(
        "SELECT MAX(CAST(po_number AS INTEGER)) AS last_number FROM purchase_orders"
    ).fetchone()
    last_number = row["last_number"]
    return str(FIRST_PO_NUMBER if last_number is None else last_number + 1)


def _check_supplier(connection, supplier_id: str):
    """The supplier must exist and be enabled for EDI (like the vendor master check in ME21N)."""
    supplier = connection.execute(
        "SELECT * FROM suppliers WHERE supplier_id = ?", (supplier_id,)
    ).fetchone()
    if supplier is None:
        raise PurchaseOrderError(f"Supplier {supplier_id} does not exist.")
    if not supplier["edi_enabled"]:
        raise PurchaseOrderError(f"Supplier {supplier_id} is not enabled for EDI.")
    return supplier


def _check_item(connection, item: dict, line: int):
    """Check one item and return the material master record."""
    material = connection.execute(
        "SELECT * FROM materials WHERE material_code = ?", (item.get("material_code"),)
    ).fetchone()
    if material is None:
        raise PurchaseOrderError(f"Item {line}: material {item.get('material_code')} does not exist.")

    quantity = item.get("quantity")
    if not isinstance(quantity, (int, float)) or quantity <= 0:
        raise PurchaseOrderError(f"Item {line}: quantity must be greater than 0.")

    requested = item.get("requested_date")
    if not requested:
        raise PurchaseOrderError(f"Item {line}: delivery date is mandatory.")
    if date.fromisoformat(requested) < date.today():
        raise PurchaseOrderError(f"Item {line}: delivery date {requested} is in the past.")

    return material


# ---------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------
def create_purchase_order(supplier_id: str, items: list, order_date: str = None) -> str:
    """
    Create a purchase order with one or several items (SAP: ME21N).

    :param supplier_id: vendor number, e.g. "300045"
    :param items: list of dicts, each with:
                  material_code  (str, mandatory)
                  quantity       (number > 0, mandatory)
                  requested_date ("YYYY-MM-DD", mandatory)
                  net_price      (optional, default = purchase price of the material)
    :param order_date: "YYYY-MM-DD", default = today
    :return: the new purchase order number, e.g. "4500000001"
    """
    if not items:
        raise PurchaseOrderError("A purchase order needs at least one item.")

    order_date = order_date or date.today().isoformat()

    with transaction(SYSTEM) as connection:
        _check_supplier(connection, supplier_id)

        # 1. Check ALL items before writing anything (no partial document)
        checked_items = []
        for line, item in enumerate(items, start=1):
            material = _check_item(connection, item, line)
            checked_items.append((item, material))

        # 2. Write header (EKKO) then items (EKPO) in the same transaction
        po_number = _next_po_number(connection)
        connection.execute(
            "INSERT INTO purchase_orders (po_number, supplier_id, order_date, currency, status) "
            "VALUES (?, ?, ?, 'TND', 'CREATED')",
            (po_number, supplier_id, order_date),
        )
        for index, (item, material) in enumerate(checked_items, start=1):
            connection.execute(
                "INSERT INTO purchase_order_items "
                "(po_number, item_no, material_code, quantity, unit, net_price, requested_date) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    po_number,
                    index * ITEM_STEP,                                  # 10, 20, 30...
                    material["material_code"],
                    item["quantity"],
                    material["base_unit"],                              # order unit = base unit
                    item.get("net_price", material["purchase_price"]),  # default purchase price
                    item["requested_date"],
                ),
            )
    return po_number


def get_purchase_order(po_number: str):
    """Return a purchase order (header + supplier + items) as a dict, or None (SAP: ME23N)."""
    with transaction(SYSTEM) as connection:
        header = connection.execute(
            "SELECT po.*, s.name AS supplier_name, s.our_account_number, s.edi_partner_id "
            "FROM purchase_orders po JOIN suppliers s ON s.supplier_id = po.supplier_id "
            "WHERE po.po_number = ?",
            (po_number,),
        ).fetchone()
        if header is None:
            return None

        items = connection.execute(
            "SELECT i.*, m.description FROM purchase_order_items i "
            "JOIN materials m ON m.material_code = i.material_code "
            "WHERE i.po_number = ? ORDER BY i.item_no",
            (po_number,),
        ).fetchall()

    purchase_order = dict(header)
    purchase_order["items"] = [dict(item) for item in items]
    return purchase_order


def list_purchase_orders() -> list:
    """Return all purchase orders with their number of items and total value (SAP: ME2L)."""
    with transaction(SYSTEM) as connection:
        rows = connection.execute(
            "SELECT po.po_number, po.supplier_id, po.order_date, po.status, "
            "       COUNT(i.item_no) AS item_count, "
            "       ROUND(SUM(i.quantity * i.net_price), 3) AS total_value "
            "FROM purchase_orders po "
            "LEFT JOIN purchase_order_items i ON i.po_number = po.po_number "
            "GROUP BY po.po_number ORDER BY po.po_number"
        ).fetchall()
    return [dict(row) for row in rows]


def update_po_status(po_number: str, new_status: str) -> None:
    """Change the global status of a purchase order (e.g. CREATED -> SENT)."""
    if new_status not in VALID_PO_STATUSES:
        raise PurchaseOrderError(f"Invalid status '{new_status}'.")
    with transaction(SYSTEM) as connection:
        cursor = connection.execute(
            "UPDATE purchase_orders SET status = ? WHERE po_number = ?", (new_status, po_number)
        )
        if cursor.rowcount == 0:
            raise PurchaseOrderError(f"Purchase order {po_number} does not exist.")


def send_purchase_order(po_number: str) -> dict:
    """
    Send a purchase order to the supplier as an ORDERS message.

    SAP equivalent: the output NEU (medium 6 = EDI) of the purchase order
    creates an outbound IDoc ORDERS05 (status 30), which is passed to the
    port (status 03).

    Steps:
        1. check the purchase order can be sent (status CREATED, EDI supplier)
        2. assign a DOCNUM and register the message      -> status 30
        3. build the XML and write it into the outbox    -> status 03
        4. set the purchase order status to SENT

    :return: dict with docnum and file path
    """
    purchase_order = get_purchase_order(po_number)
    if purchase_order is None:
        raise PurchaseOrderError(f"Purchase order {po_number} does not exist.")
    if purchase_order["status"] != "CREATED":
        raise PurchaseOrderError(
            f"Purchase order {po_number} has status {purchase_order['status']}: "
            "only CREATED purchase orders can be sent."
        )

    own_system = SYSTEMS["customer"]
    partner = {"logical_system": purchase_order["edi_partner_id"], "port": SYSTEMS["supplier"]["port"]}

    with transaction(SYSTEM) as connection:
        docnum = error_management.next_docnum(connection, own_system["docnum_prefix"])
        file_name = f"ORDERS_{docnum}.xml"

        # Step 2: message created, ready for dispatch
        error_management.register_message(
            connection, docnum, direction="OUTBOUND", message_type="ORDERS",
            sender=own_system["logical_system"], receiver=partner["logical_system"],
            reference=po_number, file_name=file_name, status="30",
        )

        # Step 3: build the XML and pass it to the port
        xml_root = edi_generator.build_orders(purchase_order, docnum, own_system, partner)
        file_path = edi_generator.write_xml(xml_root, OUTBOX_DIR / file_name)
        error_management.set_status(connection, docnum, "03",
                                    f"Data passed to port OK ({file_name})")

        # Step 4: purchase order sent
        connection.execute(
            "UPDATE purchase_orders SET status = 'SENT' WHERE po_number = ?", (po_number,)
        )

    return {"docnum": docnum, "file_path": file_path}


def resend_purchase_order(po_number: str) -> dict:
    """
    Send a NEW ORDERS for a purchase order whose first message was refused by the supplier.

    SAP equivalent: repeat the output NEU of the purchase order (new IDoc, new DOCNUM).
    Only allowed while no confirmation has been received. Call it through
    edi_transport.correct_and_resend(), which first closes the refused message:
    otherwise the supplier could create two sales orders.
    """
    purchase_order = get_purchase_order(po_number)
    if purchase_order is None or purchase_order["status"] != "SENT":
        raise PurchaseOrderError(f"Purchase order {po_number} cannot be sent again (status must be SENT).")
    update_po_status(po_number, "CREATED")
    return send_purchase_order(po_number)


def _item_status(ordered_qty: float, confirmed_qty: float) -> str:
    if confirmed_qty >= ordered_qty:
        return "CONFIRMED"
    if confirmed_qty > 0:
        return "PARTIALLY_CONFIRMED"
    return "REJECTED"


def _global_status(item_statuses: list) -> str:
    """Rule RG-14 (same rule as the supplier side)."""
    if all(s == "CONFIRMED" for s in item_statuses):
        return "CONFIRMED"
    if all(s == "REJECTED" for s in item_statuses):
        return "REJECTED"
    return "PARTIALLY_CONFIRMED"


def process_inbound_ordrsp(file_path, docnum: str = None) -> dict:
    """
    Process one ORDRSP file from the inbox and update the purchase order.

    SAP equivalent: process code ORDR / IDOC_INPUT_ORDRSP. The confirmations
    are stored per item (table EKES, tab "Confirmations" in ME22N).

    Checks: structure, duplicate (RG-02), known sender (RG-03),
    existing purchase order (RG-15), price comparison (RG-13, warning only),
    confirmed date later than requested (RG-17, warning only).
    :param docnum: existing DOCNUM when the message is reprocessed (BD87)
    :return: dict with docnum, status, po_number, po_status, errors, warnings
    """
    own_system = SYSTEMS[SYSTEM]
    result = {"docnum": docnum, "status": None, "po_number": None,
              "po_status": None, "errors": [], "warnings": []}

    try:
        message = parse_idoc(file_path)
        control = message["control"]
    except ParseError as error:
        message, control, parse_error = None, {}, str(error)

    po_number = (message or {}).get("references", {}).get("001", {}).get("BELNR")
    result["po_number"] = po_number

    # Register the inbound message: status 64 (new message only)
    if docnum is None:
        with transaction(SYSTEM) as connection:
            docnum = error_management.next_docnum(connection, own_system["docnum_prefix"])
            error_management.register_message(
                connection, docnum, direction="INBOUND", message_type="ORDRSP",
                sender=control.get("SNDPRN") or "UNKNOWN", receiver=own_system["logical_system"],
                reference=po_number, file_name=file_path.name, status="64",
                external_docnum=control.get("DOCNUM"),
            )
        result["docnum"] = docnum

    def fail(connection, code, description, status="51", segment=None, field=None, value=None):
        error_management.record_error(connection, docnum, code, description, segment, field, value)
        error_management.set_status(connection, docnum, status, f"{code}: {description}")
        result["status"] = status
        result["errors"].append(description)

    with transaction(SYSTEM) as connection:
        issues = validate_ordrsp(message) if message else []
        if message is None:
            fail(connection, "ERR-STR-001", parse_error)
        elif error_management.is_duplicate(connection, control.get("SNDPRN"),
                                           control.get("DOCNUM"), docnum):
            fail(connection, "ERR-DUP-001",
                 f"Message {control.get('DOCNUM')} from {control.get('SNDPRN')} was already received.",
                 status="68", segment="EDI_DC40", field="DOCNUM", value=control.get("DOCNUM"))
        elif issues:
            result["status"] = error_management.record_issues(connection, docnum, issues)
            result["errors"] = [i.description for i in issues]
        elif connection.execute("SELECT 1 FROM suppliers WHERE edi_partner_id = ?",
                                (control.get("SNDPRN"),)).fetchone() is None:
            fail(connection, "ERR-PRT-001", f"Sender {control.get('SNDPRN')} is not a known supplier.",
                 status="56", segment="EDI_DC40", field="SNDPRN", value=control.get("SNDPRN"))
        elif connection.execute("SELECT 1 FROM purchase_orders WHERE po_number = ?",
                                (po_number,)).fetchone() is None:
            fail(connection, "ERR-PO-001", f"Purchase order {po_number} does not exist.",
                 segment="E1EDK02", field="BELNR", value=po_number)
        else:
            so_number = message["references"].get("002", {}).get("BELNR")
            statuses = []
            for item in message["items"]:
                item_no = int(item.get("POSEX") or 0)
                po_item = connection.execute(
                    "SELECT * FROM purchase_order_items WHERE po_number = ? AND item_no = ?",
                    (po_number, item_no),
                ).fetchone()
                if po_item is None:
                    fail(connection, "ERR-PO-001", f"Item {item_no} does not exist in PO {po_number}.",
                         segment="E1EDP01", field="POSEX", value=item.get("POSEX"))
                    break

                confirmed_price = to_number(item.get("VPREI"))
                schedule_lines = item["schedule_lines"] or [{}]

                # Store one vendor confirmation per schedule line (EKES: one line per confirmation)
                total_confirmed = 0
                for line in schedule_lines:
                    line_qty = to_number(line.get("WMENG")) or 0
                    line_date = iso_date(line.get("EDATU"))
                    total_confirmed += line_qty
                    connection.execute(
                        "INSERT INTO po_confirmations (po_number, item_no, confirmed_qty, confirmed_date, "
                        "confirmed_price, supplier_so_number, source_docnum) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (po_number, item_no, line_qty, line_date, confirmed_price, so_number, docnum),
                    )
                    # RG-17: a confirmed date later than requested = warning for the buyer (MRP impact)
                    if line_qty > 0 and line_date and po_item["requested_date"] and line_date > po_item["requested_date"]:
                        text = (f"Item {item_no}: {line_qty:g} {po_item['unit']} confirmed on {line_date}, "
                                f"later than requested date {po_item['requested_date']}.")
                        error_management.record_error(connection, docnum, "WRN-DAT-001", text,
                                                      "E1EDP20", "EDATU", line_date)
                        result["warnings"].append(text)

                status = _item_status(po_item["quantity"], total_confirmed)
                statuses.append(status)
                connection.execute(
                    "UPDATE purchase_order_items SET status = ? WHERE po_number = ? AND item_no = ?",
                    (status, po_number, item_no),
                )

                # RG-13: price difference = warning, not an error
                if confirmed_price is not None and abs(confirmed_price - po_item["net_price"]) > 0.0005:
                    text = (f"Item {item_no}: confirmed price {confirmed_price:.3f} "
                            f"differs from PO price {po_item['net_price']:.3f}.")
                    error_management.record_error(connection, docnum, "WRN-PRC-001", text,
                                                  "E1EDP01", "VPREI", confirmed_price)
                    result["warnings"].append(text)

            if result["status"] is None:                  # no error in the items
                po_status = _global_status(statuses)
                connection.execute("UPDATE purchase_orders SET status = ? WHERE po_number = ?",
                                   (po_status, po_number))
                error_management.set_status(
                    connection, docnum, "53",
                    f"Confirmations posted, PO {po_number} = {po_status}"
                    + (f" ({len(result['warnings'])} warning(s))" if result["warnings"] else ""),
                )
                result.update(status="53", po_status=po_status)

    target = ARCHIVE_DIR if result["status"] == "53" else ERROR_DIR
    error_management.move_message_file(file_path, target)
    return result


def get_confirmations(po_number: str) -> list:
    """Return the vendor confirmations of a purchase order (SAP: EKES)."""
    with transaction(SYSTEM) as connection:
        rows = connection.execute(
            "SELECT c.*, i.material_code, i.quantity AS ordered_qty, i.unit, i.net_price, "
            "       i.requested_date, i.status AS item_status "
            "FROM po_confirmations c JOIN purchase_order_items i "
            "  ON i.po_number = c.po_number AND i.item_no = c.item_no "
            "WHERE c.po_number = ? ORDER BY c.item_no, c.confirmation_id",
            (po_number,),
        ).fetchall()
    return [dict(row) for row in rows]


def print_purchase_order(po_number: str) -> None:
    """Display a purchase order in a readable format."""
    po = get_purchase_order(po_number)
    if po is None:
        print(f"Purchase order {po_number} not found.")
        return

    print(f"\nPurchase order {po['po_number']}  |  status: {po['status']}")
    print(f"Supplier : {po['supplier_id']} - {po['supplier_name']} (EDI partner {po['edi_partner_id']})")
    print(f"Date     : {po['order_date']}   Currency: {po['currency']}")
    print("-" * 86)
    print(f"{'Item':<6}{'Material':<15}{'Description':<34}{'Qty':>7} {'Unit':<5}{'Price':>9}  {'Delivery':<10}")
    for item in po["items"]:
        print(f"{item['item_no']:<6}{item['material_code']:<15}{item['description'][:33]:<34}"
              f"{item['quantity']:>7g} {item['unit']:<5}{item['net_price']:>9.3f}  {item['requested_date']:<10}")


# ---------------------------------------------------------------------
# Demonstration: python src/customer_erp.py
# ---------------------------------------------------------------------
if __name__ == "__main__":
    in_two_weeks = (date.today() + timedelta(days=14)).isoformat()

    print("1) Valid purchase order")
    new_po = create_purchase_order(
        supplier_id="300045",
        items=[
            {"material_code": "MEC-RLT-6205", "quantity": 100, "requested_date": in_two_weeks},
            {"material_code": "MEC-MOT-075", "quantity": 8, "requested_date": in_two_weeks},
        ],
    )
    print_purchase_order(new_po)

    print("\n2) Business checks (like ME21N error messages)")
    invalid_cases = [
        ("Unknown supplier", "999999", [{"material_code": "MEC-RLT-6205", "quantity": 1, "requested_date": in_two_weeks}]),
        ("Quantity = 0", "300045", [{"material_code": "MEC-RLT-6205", "quantity": 0, "requested_date": in_two_weeks}]),
        ("Missing date", "300045", [{"material_code": "MEC-RLT-6205", "quantity": 5}]),
    ]
    for label, supplier, items in invalid_cases:
        try:
            create_purchase_order(supplier, items)
        except PurchaseOrderError as error:
            print(f"  [refused] {label:<17} -> {error}")

    print("\n3) Send the purchase order by EDI (ORDERS)")
    result = send_purchase_order(new_po)
    print(f"  DOCNUM {result['docnum']} written to: {result['file_path']}")
    with transaction(SYSTEM) as connection:
        for step in error_management.get_status_history(connection, result["docnum"]):
            print(f"  status {step['status']} - {step['status_text']}")

    print("\n4) All purchase orders")
    for po in list_purchase_orders():
        print(f"  {po['po_number']}  {po['status']:<20} {po['item_count']} item(s)  {po['total_value']:>10.3f} TND")
