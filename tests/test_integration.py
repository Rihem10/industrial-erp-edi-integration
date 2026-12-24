"""
test_integration.py — Automated integration tests of the ORDERS / ORDRSP flow.

Each test starts from a clean environment (databases + message folders reset)
and runs the real flow: ERP A -> EDI layer -> ERP B -> EDI layer -> ERP A.
Error cases inject deliberately faulty XML, as a badly configured external
sender would (requirement ENF-07).

Usage (from the project root):
    python tests/test_integration.py

Result: console summary + Markdown report in reports/test_report.md
WARNING: the tests reset data/ and messages/ (same as python src/main.py).
"""

import contextlib
import io
import shutil
import sys
import time
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

import customer_erp                                    # noqa: E402
import edi_transport                                   # noqa: E402
import error_management                                # noqa: E402
import main                                            # noqa: E402
import supplier_erp                                    # noqa: E402
from config import ARCHIVE_DIR, BASE_DIR, INBOX_DIR, OUTBOX_DIR   # noqa: E402
from db import transaction                             # noqa: E402

DELIVERY = (date.today() + timedelta(days=14)).isoformat()
SUPPLIER = "300045"


# ---------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------
def send_order(items: list, mutate=None, requested: str = DELIVERY) -> str:
    """
    Create and send a purchase order, then move the ORDERS to the inbox.

    :param items: list of (material_code, quantity)
    :param mutate: optional function(root) that corrupts the XML before transport
    :return: purchase order number
    """
    po_number = customer_erp.create_purchase_order(
        SUPPLIER, [{"material_code": m, "quantity": q, "requested_date": requested} for m, q in items]
    )
    sent = customer_erp.send_purchase_order(po_number)
    if mutate:
        tree = ET.parse(sent["file_path"])
        mutate(tree.getroot())
        tree.write(sent["file_path"], encoding="utf-8", xml_declaration=True)
    edi_transport.transfer_messages()
    return po_number


def process():
    """Process the inbox and return the list of results."""
    return edi_transport.process_inbox()


def round_trip():
    """ERP B processes the ORDERS, then ERP A processes the ORDRSP. Returns both results."""
    supplier_result = process()[0]
    edi_transport.transfer_messages()
    customer_results = process()
    return supplier_result, (customer_results[0] if customer_results else None)


def error_codes(system: str, docnum: str) -> list:
    with transaction(system) as connection:
        return [e["error_code"] for e in error_management.get_errors(connection, docnum)]


def count_sales_orders() -> int:
    with transaction("supplier") as connection:
        return connection.execute("SELECT COUNT(*) FROM sales_orders").fetchone()[0]


# ---------------------------------------------------------------------
# Test cases (IDs = functional specifications, section 10)
# ---------------------------------------------------------------------
class IntegrationTests(unittest.TestCase):

    def setUp(self):
        with contextlib.redirect_stdout(io.StringIO()):     # hide reset messages
            main.reset_environment()

    def test_T01_full_confirmation(self):
        """T1 - Full confirmation: 100 PC, stock 500 -> PO CONFIRMED"""
        po = send_order([("MEC-RLT-6205", 100)])
        supplier_result, customer_result = round_trip()
        self.assertEqual(supplier_result["status"], "53")
        self.assertEqual(customer_result["status"], "53")
        self.assertEqual(customer_erp.get_purchase_order(po)["status"], "CONFIRMED")
        self.assertEqual(customer_erp.get_confirmations(po)[0]["confirmed_qty"], 100)

    def test_T02_partial_confirmation(self):
        """T2 - Partial confirmation: 50 PC, stock 40, no replenishment -> 40 confirmed, PARTIALLY_CONFIRMED"""
        po = send_order([("MEC-VRN-D50", 50)])
        round_trip()
        confirmations = customer_erp.get_confirmations(po)
        self.assertEqual(customer_erp.get_purchase_order(po)["status"], "PARTIALLY_CONFIRMED")
        self.assertEqual(len(confirmations), 1)
        self.assertEqual(confirmations[0]["confirmed_qty"], 40)

    def test_T03_rejected_order(self):
        """T3 - Rejected order: stock 0 -> confirmed quantity 0, PO REJECTED"""
        po = send_order([("MEC-CRR-A40", 20)])
        round_trip()
        confirmation = customer_erp.get_confirmations(po)[0]
        self.assertEqual(customer_erp.get_purchase_order(po)["status"], "REJECTED")
        self.assertEqual(confirmation["confirmed_qty"], 0)
        self.assertIsNone(confirmation["confirmed_date"])

    def test_T04_material_without_mapping(self):
        """T4 - Material without mapping (MEC-FLT-H10) -> status 51, ERR-MAT-001, no sales order"""
        send_order([("MEC-FLT-H10", 10)])
        result = process()[0]
        self.assertEqual(result["status"], "51")
        self.assertIn("ERR-MAT-001", error_codes("supplier", result["docnum"]))
        self.assertEqual(count_sales_orders(), 0)

    def test_T05_unknown_partner(self):
        """T5 - Unknown sender UNKNOWN01 -> status 56, ERR-PRT-001"""
        send_order([("MEC-RLT-6205", 10)],
                   mutate=lambda root: setattr(root.find("IDOC/EDI_DC40/SNDPRN"), "text", "UNKNOWN01"))
        result = process()[0]
        self.assertEqual(result["status"], "56")
        self.assertIn("ERR-PRT-001", error_codes("supplier", result["docnum"]))

    def test_T06_invalid_quantity(self):
        """T6 - Quantity 0 injected in the XML -> status 51, ERR-QTY-001"""
        def zero_quantity(root):
            root.find("IDOC/E1EDP01/MENGE").text = "0"
        send_order([("MEC-CPT-IND8", 10)], mutate=zero_quantity)
        result = process()[0]
        self.assertEqual(result["status"], "51")
        self.assertIn("ERR-QTY-001", error_codes("supplier", result["docnum"]))
        self.assertEqual(count_sales_orders(), 0)

    def test_T07_missing_delivery_date(self):
        """T7 - Delivery date removed from the XML -> status 51, ERR-DAT-001"""
        def remove_date(root):
            schedule = root.find("IDOC/E1EDP01/E1EDP20")
            schedule.remove(schedule.find("EDATU"))
        send_order([("MEC-RLT-6205", 10)], mutate=remove_date)
        result = process()[0]
        self.assertEqual(result["status"], "51")
        self.assertIn("ERR-DAT-001", error_codes("supplier", result["docnum"]))

    def test_T08_duplicate_message(self):
        """T8 - Same ORDERS received twice -> 2nd message status 68, only one sales order"""
        send_order([("MEC-RLT-6205", 10)])
        first = process()[0]
        shutil.copy(ARCHIVE_DIR / first["file"], INBOX_DIR / first["file"])   # resend same file
        second = [r for r in process() if r["message_type"] == "ORDERS"][0]
        self.assertEqual(first["status"], "53")
        self.assertEqual(second["status"], "68")
        self.assertIn("ERR-DUP-001", error_codes("supplier", second["docnum"]))
        self.assertEqual(count_sales_orders(), 1)

    def test_T09_error_then_reprocessing(self):
        """T9 - ERR-MAT-001, mapping created (VD51), reprocessing (BD87) -> 51 then 53"""
        po = send_order([("MEC-FLT-H10", 10)])
        failed = process()[0]
        self.assertEqual(failed["status"], "51")

        supplier_erp.create_material_mapping("100210", "MEC-FLT-H10", "IND-FLT-H10")
        retried = edi_transport.reprocess_message("supplier", failed["docnum"])
        self.assertEqual(retried["status"], "53")
        self.assertEqual(retried["docnum"], failed["docnum"])       # same message, not a new one
        self.assertEqual(retried["retry_count"], 1)

        edi_transport.transfer_messages()
        process()
        self.assertEqual(customer_erp.get_purchase_order(po)["status"], "CONFIRMED")

    def test_T10_unit_conversion(self):
        """T10 - 3 BOX at the customer = 300 PC at the supplier, confirmed back as 3 BOX"""
        po = send_order([("MEC-JNT-T25", 3)])
        supplier_result, _ = round_trip()
        sales_order = supplier_erp.get_sales_order(supplier_result["so_number"])
        self.assertEqual(sales_order["items"][0]["ordered_qty"], 300)
        self.assertEqual(sales_order["items"][0]["unit"], "PC")
        self.assertEqual(customer_erp.get_confirmations(po)[0]["confirmed_qty"], 3)

    def test_T11_price_difference_warning(self):
        """T11 - Price 60.000 in PO vs 62.500 at supplier -> status 53 with WRN-PRC-001"""
        send_order([("MEC-CPT-IND8", 10)])
        _, customer_result = round_trip()
        self.assertEqual(customer_result["status"], "53")
        self.assertIn("WRN-PRC-001", error_codes("customer", customer_result["docnum"]))

    def test_T12_reprocessing_refused(self):
        """T12 - Reprocessing refused for a message already posted (53) or duplicate (68)"""
        send_order([("MEC-RLT-6205", 10)])
        posted = process()[0]
        shutil.copy(ARCHIVE_DIR / posted["file"], INBOX_DIR / posted["file"])
        duplicate = [r for r in process() if r["message_type"] == "ORDERS"][0]

        for docnum in (posted["docnum"], duplicate["docnum"]):        # status 53, then 68
            with self.assertRaises(edi_transport.ReprocessingError):
                edi_transport.reprocess_message("supplier", docnum)


    def test_T13_later_confirmed_date_warning(self):
        """T13 - Delivery requested tomorrow, supplier lead time 3 days -> status 53 with WRN-DAT-001"""
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        po = send_order([("MEC-RLT-6205", 10)], requested=tomorrow)
        _, customer_result = round_trip()
        self.assertEqual(customer_result["status"], "53")
        self.assertIn("WRN-DAT-001", error_codes("customer", customer_result["docnum"]))
        confirmation = customer_erp.get_confirmations(po)[0]
        self.assertGreater(confirmation["confirmed_date"], tomorrow)
        self.assertEqual(customer_erp.get_purchase_order(po)["status"], "CONFIRMED")


    def test_T14_backorder_second_schedule_line(self):
        """T14 - 8 motors, stock 5, restock in 21 days -> 2 schedule lines (5 + 3), PO CONFIRMED + WRN-DAT-001"""
        po = send_order([("MEC-MOT-075", 8)])
        supplier_result, customer_result = round_trip()

        item = supplier_erp.get_sales_order(supplier_result["so_number"])["items"][0]
        self.assertEqual((item["confirmed_qty"], item["backorder_qty"]), (5, 3))
        self.assertGreater(item["backorder_date"], item["confirmed_date"])

        lines = customer_erp.get_confirmations(po)
        self.assertEqual([line["confirmed_qty"] for line in lines], [5, 3])
        self.assertEqual(customer_erp.get_purchase_order(po)["status"], "CONFIRMED")
        self.assertIn("WRN-DAT-001", error_codes("customer", customer_result["docnum"]))


    # -- v1.3: rules that had no dedicated test, processing failure, correction at the source --

    def test_T15_missing_mandatory_segment(self):
        """T15 - Header segment E1EDK01 removed -> status 51, ERR-STR-001, no sales order"""
        def remove_header(root):
            idoc = root.find("IDOC")
            idoc.remove(idoc.find("E1EDK01"))
        send_order([("MEC-RLT-6205", 10)], mutate=remove_header)
        result = process()[0]
        self.assertEqual(result["status"], "51")
        self.assertIn("ERR-STR-001", error_codes("supplier", result["docnum"]))
        self.assertEqual(count_sales_orders(), 0)

    def test_T16_unknown_customer(self):
        """T16 - Sold-to number 999999 without customer mapping -> status 51, ERR-PRT-002"""
        def unknown_sold_to(root):
            for partner in root.findall("IDOC/E1EDKA1"):
                if partner.findtext("PARVW") == "AG":
                    partner.find("PARTN").text = "999999"
        send_order([("MEC-RLT-6205", 10)], mutate=unknown_sold_to)
        result = process()[0]
        self.assertEqual(result["status"], "51")
        self.assertIn("ERR-PRT-002", error_codes("supplier", result["docnum"]))
        self.assertEqual(count_sales_orders(), 0)

    def test_T17_delivery_date_in_the_past(self):
        """T17 - Delivery date in the past -> status 51, ERR-DAT-002, no sales order"""
        yesterday = (date.today() - timedelta(days=1)).strftime("%Y%m%d")
        send_order([("MEC-RLT-6205", 10)],
                   mutate=lambda root: setattr(root.find("IDOC/E1EDP01/E1EDP20/EDATU"), "text", yesterday))
        result = process()[0]
        self.assertEqual(result["status"], "51")
        self.assertIn("ERR-DAT-002", error_codes("supplier", result["docnum"]))
        self.assertEqual(count_sales_orders(), 0)

    def test_T18_ordrsp_unknown_purchase_order(self):
        """T18 - ORDRSP refers to an unknown purchase order -> status 51, ERR-PO-001, PO still SENT"""
        po = send_order([("MEC-RLT-6205", 10)])
        process()
        ordrsp_file = next(OUTBOX_DIR.glob("ORDRSP_*.xml"))
        tree = ET.parse(ordrsp_file)
        for reference in tree.getroot().findall("IDOC/E1EDK02"):
            if reference.findtext("QUALF") == "001":
                reference.find("BELNR").text = "4599999999"
        tree.write(ordrsp_file, encoding="utf-8", xml_declaration=True)
        edi_transport.transfer_messages()
        result = process()[0]
        self.assertEqual(result["status"], "51")
        self.assertIn("ERR-PO-001", error_codes("customer", result["docnum"]))
        self.assertEqual(customer_erp.get_purchase_order(po)["status"], "SENT")
        self.assertEqual(customer_erp.get_confirmations(po), [])

    def test_T19_processing_failure_rollback(self):
        """T19 - Technical failure while posting -> 51 ERR-SYS-001, nothing saved, then reprocessed to 53"""
        send_order([("MEC-RLT-6205", 10)])
        with mock.patch.object(supplier_erp, "send_ordrsp", side_effect=RuntimeError("simulated failure")):
            failed = process()[0]
        self.assertEqual(failed["status"], "51")
        self.assertIn("ERR-SYS-001", error_codes("supplier", failed["docnum"]))
        self.assertEqual(count_sales_orders(), 0)                   # rolled back: no half document
        with transaction("supplier") as connection:
            reserved = connection.execute("SELECT SUM(reserved_qty) FROM materials").fetchone()[0]
        self.assertEqual(reserved, 0)                               # stock reservation rolled back too

        retried = edi_transport.reprocess_message("supplier", failed["docnum"])
        self.assertEqual(retried["status"], "53")
        self.assertEqual(count_sales_orders(), 1)

    def test_T20_correct_at_source_and_resend(self):
        """T20 - Quantity 0: reprocessing fails again; corrected ORDERS sent -> old 68, new 53, one sales order"""
        po = send_order([("MEC-RLT-6205", 10)],
                        mutate=lambda root: setattr(root.find("IDOC/E1EDP01/MENGE"), "text", "0"))
        refused = process()[0]
        self.assertEqual(edi_transport.reprocess_message("supplier", refused["docnum"])["status"], "51")

        new_message = edi_transport.correct_and_resend(refused["docnum"])
        edi_transport.transfer_messages()
        supplier_result, _ = round_trip()
        self.assertEqual(supplier_result["status"], "53")
        self.assertNotIn(new_message["docnum"], refused["file"])    # a NEW message was sent
        self.assertEqual(count_sales_orders(), 1)
        self.assertEqual(customer_erp.get_purchase_order(po)["status"], "CONFIRMED")
        with self.assertRaises(edi_transport.ReprocessingError):    # the old one is closed (68)
            edi_transport.reprocess_message("supplier", refused["docnum"])


# ---------------------------------------------------------------------
# Test report (console + reports/test_report.md)
# ---------------------------------------------------------------------
class ReportResult(unittest.TextTestResult):
    """Collects the outcome and duration of every test for the report."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rows = []

    def startTest(self, test):
        self._start = time.perf_counter()
        super().startTest(test)

    def _record(self, test, outcome, detail=""):
        self.rows.append((test.shortDescription() or test.id(), outcome,
                          time.perf_counter() - self._start, detail))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "PASS")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "FAIL", str(err[1]))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "ERROR", str(err[1]))


def write_report(result: ReportResult) -> Path:
    passed = sum(1 for row in result.rows if row[1] == "PASS")
    lines = [
        "# Integration test report",
        "",
        f"- Date: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Result: **{passed} / {len(result.rows)} tests passed**",
        "",
        "| # | Scenario | Result | Duration (s) |",
        "|---|---|---|---|",
    ]
    for index, (description, outcome, duration, detail) in enumerate(result.rows, start=1):
        icon = "✅" if outcome == "PASS" else "❌"
        text = description + (f"<br>`{detail}`" if detail else "")
        lines.append(f"| {index} | {text} | {icon} {outcome} | {duration:.2f} |")

    report = BASE_DIR / "reports" / "test_report.md"
    report.parent.mkdir(exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(IntegrationTests)
    runner = unittest.TextTestRunner(resultclass=ReportResult, verbosity=2)
    test_result = runner.run(suite)
    print(f"\nReport written to: {write_report(test_result)}")
    sys.exit(0 if test_result.wasSuccessful() else 1)
