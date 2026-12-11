"""reports: the papers a group, a bank or an auditor asks for, as PDFs.

- `member_passbook`: her savings and loan accounts entry by entry, with a spoken summary for her.
- `meeting_minutes`: attendance, what each member paid, group money, decisions with their
  signatures, cash, and the seal.
- `annual_accounts`: receipts and payments, income and expenditure, and the balance sheet.

Each is data first (a dataclass from the ledger and meetings), then HTML (`layout`), then a PDF
(`render.render_pdf`, WeasyPrint with Noto fonts for Devanagari). Every PDF ends with the books'
chain head (entry number and hash), so anyone can check it against "Hisaab jaanchiye".
"""
