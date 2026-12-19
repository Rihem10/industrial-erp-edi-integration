"""
customer_erp.py — ERP A: MECATECH Industries (customer side, SAP MM logic).

Business role:
    Simulates the purchasing part of the Procure-to-Pay process:
    - creation of purchase orders            (SAP: ME21N, tables EKKO / EKPO)
    - display and listing of purchase orders (SAP: ME23N, ME2L)
    - purchase order status management

    - sending of the purchase order by EDI   (SAP: output type NEU, medium 6
                                                -> outbound IDoc ORDERS / ORDERS05)

    Day 4 will add the ORDRSP reception (vendor confirmations, SAP table EKES).
"""

from datetime import date, timedelta

import edi_generator
import error_management
from config import OUTBOX_DIR, SYSTEMS
from db import transaction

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
