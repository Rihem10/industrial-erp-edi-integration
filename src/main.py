"""
main.py — End-to-end demonstration of the intercompany EDI flow.

    ERP A (MM)                    EDI layer                     ERP B (SD)
    purchase order  -- ORDERS -->  outbox -> inbox  -- ORDERS -->  sales order + ATP
    PO confirmed   <-- ORDRSP --  inbox <- outbox  <-- ORDRSP --  order confirmation

Usage (from the project root):
    python src/main.py

Day 6 will turn this file into an interactive menu.
"""

from datetime import date, timedelta

import customer_erp
import edi_transport
import error_management
import supplier_erp
from config import MESSAGES_DIR, SYSTEMS
from db import init_database, transaction


def reset_environment() -> None:
    """Fresh start: recreate both databases and empty the message folders."""
    for system in SYSTEMS:
        init_database(system, reset=True)
    for folder in ("outbox", "inbox", "archive", "error"):
        for file_path in (MESSAGES_DIR / folder).glob("*.xml"):
            file_path.unlink()


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


def print_monitor() -> None:
    """Message list of both systems (simplified WE02 view)."""
    for system in SYSTEMS:
        with transaction(system) as connection:
            messages = error_management.list_messages(connection)
        print(f"\n{SYSTEMS[system]['label']}")
        print(f"  {'DOCNUM':<18}{'Dir':<9}{'Type':<8}{'Reference':<12}{'Status':<7}")
        for m in messages:
            print(f"  {m['docnum']:<18}{m['direction']:<9}{m['message_type']:<8}"
                  f"{m['reference_number'] or '':<12}{m['current_status']:<7}")


def run_end_to_end() -> None:
    delivery = (date.today() + timedelta(days=14)).isoformat()

    title("0. Fresh start (databases + message folders)")
    reset_environment()

    title("1. ERP A - create purchase order (ME21N)")
    po_number = customer_erp.create_purchase_order("300045", [
        {"material_code": "MEC-RLT-6205", "quantity": 100, "requested_date": delivery},  # stock 500
        {"material_code": "MEC-MOT-075",  "quantity": 8,   "requested_date": delivery},  # stock 5
        {"material_code": "MEC-CPT-IND8", "quantity": 10,  "requested_date": delivery},  # price gap
    ])
    customer_erp.print_purchase_order(po_number)

    title("2. ERP A - send ORDERS (output NEU, status 30 -> 03)")
    sent = customer_erp.send_purchase_order(po_number)
    print(f"  ORDERS DOCNUM {sent['docnum']} -> {sent['file_path'].name}")

    title("3. EDI layer - transfer outbox -> inbox")
    print("  moved:", edi_transport.transfer_messages())

    title("4. ERP B - process ORDERS: mapping, ATP, sales order, ORDRSP")
    for r in edi_transport.process_inbox():
        print(f"  {r['file']}: status {r['status']}, sales order {r['so_number']}, "
              f"ORDRSP DOCNUM {r['ordrsp_docnum']}")
        so = supplier_erp.get_sales_order(r["so_number"])
        print(f"\n  Sales order {so['so_number']} for {so['customer_name']} "
              f"(customer PO {so['customer_po_number']}) - {so['status']}")
        for i in so["items"]:
            print(f"    {i['item_no']:<4}{i['material_code']:<15}ordered {i['ordered_qty']:>6g}  "
                  f"confirmed {i['confirmed_qty']:>6g}  {i['confirmed_date'] or '-':<11}{i['status']}")

    title("5. EDI layer - transfer outbox -> inbox")
    print("  moved:", edi_transport.transfer_messages())

    title("6. ERP A - process ORDRSP: vendor confirmations (EKES)")
    for r in edi_transport.process_inbox():
        print(f"  {r['file']}: status {r['status']}, PO {r['po_number']} -> {r['po_status']}")
        for w in r["warnings"]:
            print(f"  [warning] {w}")

    title("7. ERP A - purchase order after confirmation (ME23N)")
    print(f"  PO {po_number} status: {customer_erp.get_purchase_order(po_number)['status']}")
    print(f"  {'Item':<6}{'Material':<15}{'Ordered':>8}{'Confirmed':>11}  {'Date':<11}{'Price':>9}  Status")
    for c in customer_erp.get_confirmations(po_number):
        print(f"  {c['item_no']:<6}{c['material_code']:<15}{c['ordered_qty']:>8g}{c['confirmed_qty']:>11g}  "
              f"{c['confirmed_date'] or '-':<11}{c['confirmed_price']:>9.3f}  {c['item_status']}")

    title("8. Monitoring (simplified WE02)")
    print_monitor()


if __name__ == "__main__":
    run_end_to_end()
