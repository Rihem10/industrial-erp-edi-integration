# Integration test report

- Date: 2026-12-24 22:04
- Result: **20 / 20 tests passed**

| # | Scenario | Result | Duration (s) |
|---|---|---|---|
| 1 | T1 - Full confirmation: 100 PC, stock 500 -> PO CONFIRMED | ✅ PASS | 0.03 |
| 2 | T2 - Partial confirmation: 50 PC, stock 40, no replenishment -> 40 confirmed, PARTIALLY_CONFIRMED | ✅ PASS | 0.03 |
| 3 | T3 - Rejected order: stock 0 -> confirmed quantity 0, PO REJECTED | ✅ PASS | 0.03 |
| 4 | T4 - Material without mapping (MEC-FLT-H10) -> status 51, ERR-MAT-001, no sales order | ✅ PASS | 0.03 |
| 5 | T5 - Unknown sender UNKNOWN01 -> status 56, ERR-PRT-001 | ✅ PASS | 0.03 |
| 6 | T6 - Quantity 0 injected in the XML -> status 51, ERR-QTY-001 | ✅ PASS | 0.03 |
| 7 | T7 - Delivery date removed from the XML -> status 51, ERR-DAT-001 | ✅ PASS | 0.02 |
| 8 | T8 - Same ORDERS received twice -> 2nd message status 68, only one sales order | ✅ PASS | 0.03 |
| 9 | T9 - ERR-MAT-001, mapping created (VD51), reprocessing (BD87) -> 51 then 53 | ✅ PASS | 0.03 |
| 10 | T10 - 3 BOX at the customer = 300 PC at the supplier, confirmed back as 3 BOX | ✅ PASS | 0.03 |
| 11 | T11 - Price 60.000 in PO vs 62.500 at supplier -> status 53 with WRN-PRC-001 | ✅ PASS | 0.03 |
| 12 | T12 - Reprocessing refused for a message already posted (53) or duplicate (68) | ✅ PASS | 0.03 |
| 13 | T13 - Delivery requested tomorrow, supplier lead time 3 days -> status 53 with WRN-DAT-001 | ✅ PASS | 0.03 |
| 14 | T14 - 8 motors, stock 5, restock in 21 days -> 2 schedule lines (5 + 3), PO CONFIRMED + WRN-DAT-001 | ✅ PASS | 0.03 |
| 15 | T15 - Header segment E1EDK01 removed -> status 51, ERR-STR-001, no sales order | ✅ PASS | 0.02 |
| 16 | T16 - Sold-to number 999999 without customer mapping -> status 51, ERR-PRT-002 | ✅ PASS | 0.03 |
| 17 | T17 - Delivery date in the past -> status 51, ERR-DAT-002, no sales order | ✅ PASS | 0.02 |
| 18 | T18 - ORDRSP refers to an unknown purchase order -> status 51, ERR-PO-001, PO still SENT | ✅ PASS | 0.02 |
| 19 | T19 - Technical failure while posting -> 51 ERR-SYS-001, nothing saved, then reprocessed to 53 | ✅ PASS | 0.02 |
| 20 | T20 - Quantity 0: reprocessing fails again; corrected ORDERS sent -> old 68, new 53, one sales order | ✅ PASS | 0.04 |
