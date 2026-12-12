"""The group's bank: transactions read back and confirmed (withdrawals and transfers as proposals),
passbook photos and bank statements turned into rows, reconciliation with tasks for the
treasurer, balance checks, and UPI requests and credits. See docs/PRODUCT_SPEC.md, "bank".

    transactions   record_bank_transaction, its read-back, "haan", the withdrawal and transfer executors
    passbook_scan  scan_passbook: OCR (our own server or Tesseract) and a date and amount parser
    statements     import_statement: a bank's CSV statement; the shared store of statement rows
    reconcile      reconcile, check_balance, and the treasurer's tasks
    upi            upi_request (a UPI link to the SHG's account), match_upi_credit and its "haan"

Money moves only through `ledger.post`: after "haan" for money that stays the group's or comes
in (a deposit from the cash box, bank interest, the bank's own charges, a member's UPI payment),
and through an approved proposal for money leaving the bank (withdrawal, transfer).
"""
