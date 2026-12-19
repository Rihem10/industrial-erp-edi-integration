"""
error_management.py — EDI message monitoring: numbering, statuses, errors.

Business role: simulates the SAP IDoc monitoring layer.
    - DOCNUM assignment                       (SAP: IDoc number)
    - message header record                   (SAP: table EDIDC)
    - status history                          (SAP: table EDIDS, transaction WE02)

Day 5 will add: error details, duplicate detection and reprocessing (SAP: BD87).

All functions receive an open connection, so they run inside the caller's
transaction: if the business step fails, the status change is rolled back too.
"""

from config import STATUS_TEXTS

DOCNUM_LENGTH = 16          # SAP DOCNUM is 16 digits long


def next_docnum(connection, prefix: str) -> str:
    """
    Return the next free DOCNUM of a system, e.g. "1000000000000001".

    :param prefix: "1" for ERP A, "2" for ERP B (each system numbers its own messages)
    """
    row = connection.execute(
        "SELECT MAX(CAST(docnum AS INTEGER)) AS last_docnum FROM edi_messages WHERE docnum LIKE ?",
        (prefix + "%",),
    ).fetchone()
    if row["last_docnum"] is None:
        return prefix + "1".zfill(DOCNUM_LENGTH - len(prefix))
    return str(row["last_docnum"] + 1)


def set_status(connection, docnum: str, status: str, status_text: str = None) -> None:
    """Change the current status of a message and append it to the history (EDIDS)."""
    if status not in STATUS_TEXTS:
        raise ValueError(f"Unknown status '{status}'")
    text = status_text or STATUS_TEXTS[status]
    connection.execute(
        "UPDATE edi_messages SET current_status = ?, updated_at = datetime('now', 'localtime') "
        "WHERE docnum = ?",
        (status, docnum),
    )
    connection.execute(
        "INSERT INTO message_status_log (docnum, status, status_text) VALUES (?, ?, ?)",
        (docnum, status, text),
    )


def register_message(connection, docnum: str, direction: str, message_type: str,
                     sender: str, receiver: str, reference: str, file_name: str,
                     status: str, external_docnum: str = None) -> None:
    """Create the header record of a message (EDIDC) with its first status."""
    connection.execute(
        "INSERT INTO edi_messages (docnum, external_docnum, direction, message_type, "
        "sender_partner, receiver_partner, reference_number, file_name, current_status) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (docnum, external_docnum, direction, message_type, sender, receiver,
         reference, file_name, status),
    )
    connection.execute(
        "INSERT INTO message_status_log (docnum, status, status_text) VALUES (?, ?, ?)",
        (docnum, status, STATUS_TEXTS[status]),
    )


def get_status_history(connection, docnum: str) -> list:
    """Return the status history of a message, oldest first (like WE02 status records)."""
    rows = connection.execute(
        "SELECT status, status_text, created_at FROM message_status_log "
        "WHERE docnum = ? ORDER BY log_id",
        (docnum,),
    ).fetchall()
    return [dict(row) for row in rows]
