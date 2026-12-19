"""
edi_transport.py — Simulated EDI communication layer between ERP A and ERP B.

Business role: in a real landscape, IDocs travel through a port (tRFC, file)
or a middleware (SAP Integration Suite, PI/PO). Here, the "network" is a
folder move:

    sender writes into  messages/outbox/
    transport moves to  messages/inbox/
    receiver reads from messages/inbox/  -> archive/ (53) or error/ (51/56/68)

The inbox is processed by message type, like the partner profile (WE20)
tells SAP which process code handles which inbound message:
    ORDERS -> ERP B (supplier_erp)  ~ process code ORDE
    ORDRSP -> ERP A (customer_erp)  ~ process code ORDR
"""

import xml.etree.ElementTree as ET

import customer_erp
import supplier_erp
from config import INBOX_DIR, OUTBOX_DIR
from error_management import move_message_file

INBOUND_HANDLERS = {
    "ORDERS": supplier_erp.process_inbound_orders,     # received by the supplier
    "ORDRSP": customer_erp.process_inbound_ordrsp,     # received by the customer
}


def transfer_messages() -> list:
    """Move every file from the outbox to the inbox (the 'network'). Returns the file names."""
    moved = []
    for file_path in sorted(OUTBOX_DIR.glob("*.xml")):
        move_message_file(file_path, INBOX_DIR)
        moved.append(file_path.name)
    return moved


def _message_type(file_path) -> str:
    """Read MESTYP in the control record; fall back on the file name if the XML is broken."""
    try:
        mestyp = ET.parse(file_path).getroot().findtext("IDOC/EDI_DC40/MESTYP")
        if mestyp:
            return mestyp
    except ET.ParseError:
        pass
    return file_path.name.split("_")[0]          # "ORDERS_100....xml" -> "ORDERS"


def process_inbox() -> list:
    """Process every file of the inbox with the right ERP. Returns the processing results."""
    results = []
    for file_path in sorted(INBOX_DIR.glob("*.xml")):
        message_type = _message_type(file_path)
        handler = INBOUND_HANDLERS.get(message_type)
        if handler is None:
            results.append({"file": file_path.name, "status": "skipped",
                            "errors": [f"No inbound handler for message type {message_type}"]})
            continue
        result = handler(file_path)
        result.update(file=file_path.name, message_type=message_type)
        results.append(result)
    return results
