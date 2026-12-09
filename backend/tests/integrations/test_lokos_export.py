"""LokOS exports, the "Bank and LokOS" stage's acceptance check: a real group's cut-off sheet goes
in and its LokOS workbook comes out with matching totals. Also: the field map names every column
and follows the public layouts saved in tests/fixtures/lokos, a meeting's workbook runs from
opening to closing, and the profile sheets never carry a full account number."""

import base64
import io
import json
import secrets
import xml.etree.ElementTree as ET  # noqa: S405  (reads the workbook this test just made)
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.core.time import today
from app.integrations.lokos.mapping import MappingError, lokos_mapping, render
from app.main import create_app
from tests.helpers import WITH_CONSENT, Bearers, bearers_of, start_meeting
from tests.identity.phones import add_crp, sign_as
from tests.registry.test_cutoff import NAMES, confirm_all, sheet

SAMPLES = Path(__file__).resolve().parent.parent / "fixtures" / "lokos"
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
KEY = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def read_xlsx(data: bytes) -> dict[str, list[list]]:
    """Every sheet's rows, by sheet name: text as str, numbers as int, empty cells as None."""
    z = zipfile.ZipFile(io.BytesIO(data))
    assert z.testzip() is None
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}  # noqa: S314
    out = {}
    for s in ET.fromstring(z.read("xl/workbook.xml")).find(f"{{{MAIN}}}sheets"):  # noqa: S314
        rows = []
        for row in ET.fromstring(z.read("xl/" + rels[s.get(f"{{{REL}}}id")])).iter(f"{{{MAIN}}}row"):  # noqa: S314
            cells = {}
            for c in row:
                letters = "".join(ch for ch in c.get("r") if ch.isalpha())
                col = 0
                for ch in letters:
                    col = col * 26 + ord(ch) - 64
                if c.get("t") == "inlineStr":
                    cells[col - 1] = "".join(t.text or "" for t in c.iter(f"{{{MAIN}}}t"))
                else:
                    v = c.find(f"{{{MAIN}}}v")
                    cells[col - 1] = int(v.text) if v is not None else None
            rows.append([cells.get(i) for i in range(max(cells) + 1)] if cells else [])
        out[s.get("name")] = rows
    return out


def table(rows: list[list], first_label: str) -> tuple[list[dict], dict]:
    """The records under the header row that starts with `first_label`, and the totals row."""
    start = next(i for i, r in enumerate(rows) if r and r[0] == first_label)
    header = rows[start]
    records, total = [], {}
    for r in rows[start + 1:]:
        record = dict(zip(header, r + [None] * (len(header) - len(r))))
        if r and r[0] == "Total":
            total = record
            break
        if len(r) < 2:              # a note line
            break
        records.append(record)
    return records, total


def download(client, url: str) -> dict[str, list[list]]:
    r = client.get(url)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == XLSX and r.headers["content-disposition"].endswith('.xlsx"')
    return read_xlsx(r.content)


# ---- The map -----------------------------------------------------------------------------------

def test_the_map_names_every_column_and_follows_the_public_layouts():
    m = lokos_mapping()
    cutoff = json.loads((SAMPLES / "cutoff_sheet_uttarakhand.json").read_text())
    printed = [label for group in cutoff["groups"].values() for label in group]
    members = m.sheet("cutoff", "members")
    assert [c.label for c in members.columns if c.source != "ours"] == printed
    assert members.notes[0] == cutoff["footnote"]
    assert all(s in members.notes[1] for s in cutoff["signatures"])

    manual = json.loads((SAMPLES / "shg_transaction_manual_menus.json").read_text())
    screens = manual["meeting_menu"] + manual["member_screens"] + manual["group_screens"] + manual["bank_screens"]
    for s in m.workbooks["meeting"]:
        if s.key != "meeting":
            assert any(x.startswith(s.name) for x in screens), s.name
    assert list(m.values["mode"].labels.values()) == manual["modes"]
    assert list(m.values["institution"].labels.values()) == manual["institutions"]
    assert list(m.values["meeting_type"].labels.values()) == manual["meeting_types"]
    for list_name in ("member_screen", "group_screen"):
        named = [v for k, v in m.values[list_name].labels.items() if k != "adjustment"]
        assert all(v in screens for v in named), named

    # Nothing leaves under a label nobody checked.
    sheet_map = m.sheet("meeting", "member_transactions")
    with pytest.raises(MappingError):
        render(m, sheet_map, [{"amount": 5, "member_phone": "98765"}])
    with pytest.raises(MappingError):
        render(m, sheet_map, [{"amount": 5, "mode": "cheque"}])
    assert render(m, sheet_map, [{"amount": 5, "mode": "online"}]).rows[1][8] == "Online"


# ---- A cut-off sheet in, its LokOS workbook out ---------------------------------------------------

@pytest.fixture
def cutoff_client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": False})
        c.post("/api/group", json={"name": "Purana Samooh", "savings_per_meeting": 100})
        for name in NAMES:
            assert c.post("/api/members", json={**WITH_CONSENT, "name_roman": name}).status_code == 200
        c.bearers = Bearers(c)
        c.crp = add_crp(c)
        yield c


def _bring_in(client) -> dict:
    body = confirm_all(client, client.post("/api/cutoff-sheets", json=sheet(client)).json())
    p = client.post(f"/api/cutoff-sheets/{body['id']}/submit").json()
    client.bearers.sign(p["id"], "president")
    client.bearers.sign(p["id"], "secretary")
    done = sign_as(client, p["id"], *client.crp)
    client.bearers.approve(done["result"]["seal_proposal_id"])
    return done["result"]


def test_a_cut_off_sheet_goes_in_and_its_lokos_workbook_comes_out_with_matching_totals(cutoff_client):
    c = cutoff_client
    result = _bring_in(c)
    book = download(c, "/api/lokos/cutoff.xlsx")
    assert list(book) == ["Member cut-off", "SHG cut-off"]
    rows = book["Member cut-off"]
    assert rows[0][0].startswith("MEMBER LEVEL CUT OFF INFORMATION OF A SHG")
    members, total = table(rows, "SN")
    assert [r["Member Name"] for r in members] == list(NAMES)
    # The sheet's totals, by type: compulsory 8,600, voluntary 300, health 120; loans 8,500 owed, 1,000 late.
    assert (total["Compulsory/ Regular Saving#"], total["Optional/ Voluntary Savings"], total["Health Savings"]) \
        == (8600, 300, 120)
    assert (total["Loan Amount"], total["Total Repaid: Principal"], total["Principal Outstanding"],
            total["Over Due if any: Principal"]) == (13000, 4500, 8500, 1000)
    bimla = members[1]
    assert (bimla["Loan Date"], bimla["Rate of Interest (Yr)"], bimla["No of Installment"], bimla["Purpose"]) \
        == ("10-05-2026", 12, 10, "Bakri")
    assert rows[-1][0].startswith("Signature (SHG Book-Keeper)")

    heads, _ = table(book["SHG cut-off"], "Head")
    amount = {h["Head"]: h["Amount"] for h in heads}
    # Cash the group holds: savings 9,020 and earnings 1,250, less 8,500 out with members.
    assert amount["Cash in Hand"] == 1770 and amount["Loans with Members"] == 8500
    assert amount["Surplus (income less expenditure)"] == 1250
    assert amount["Total (money held and lent)"] == amount["Total (owed and owned)"] == 10270

    # The cut-off meeting itself, in LokOS's meeting menus.
    cutoff_meeting = download(c, f"/api/lokos/meetings/{result['meeting_id']}.xlsx")
    (meeting,), _ = table(cutoff_meeting["Meeting"], "SHG Name")
    assert (meeting["Meeting Type"], meeting["Meeting Number"], meeting["Sealed"]) == ("Cut-off", 1, "Yes")
    _, summary = table(cutoff_meeting["Member Summary"], "SN")
    assert (summary["Compulsory Savings"], summary["Voluntary Savings"], summary["Other Receipts"],
            summary["Loan Disbursement"]) == (8600, 300, 120, 8500)
    group_rows, _ = table(cutoff_meeting["Group Transaction"], "SN")
    assert [(g["Screen"], g["Type"], g["Amount"]) for g in group_rows] == \
        [("Receipt & Income", "Earnings brought forward", 1250)]

    # A month on, Bimla repays ₹1,500: it pays what was late first, and the workbook still adds up.
    ids = {m["name_roman"]: m["id"] for m in c.get("/api/group").json()["members"]}
    m2 = start_meeting(c, c.bearers)
    c.put(f"/api/meetings/{m2['id']}/attendance", json={"present_member_ids": list(ids.values())})
    tx = c.post("/api/transactions", json={"meeting_id": m2["id"], "member_id": ids["Bimla"], "repayment": 1500})
    assert tx.status_code == 200, tx.text
    assert c.post(f"/api/transactions/{tx.json()['id']}/confirm").status_code == 200
    owed = {m["name_roman"]: m["loan_principal"] for m in c.get("/api/group").json()["members"]}
    members, total = table(download(c, f"/api/lokos/cutoff.xlsx?on={today().isoformat()}")["Member cut-off"], "SN")
    assert total["Principal Outstanding"] == sum(owed.values()) < 8500
    bimla = members[1]
    assert bimla["Principal Outstanding"] == owed["Bimla"]
    assert bimla["Total Repaid: Principal"] == 10000 - owed["Bimla"] and bimla["Over Due if any: Principal"] == 0

    regular = download(c, f"/api/lokos/meetings/{m2['id']}.xlsx")
    lines, total = table(regular["Member Transaction"], "SN")
    assert [(r["Member Name"], r["Screen"], r["Amount"], r["Mode"]) for r in lines] == \
        [("Bimla", "Loan Repayment", 1500, "Cash")]
    assert total["Principal"] + total["Interest"] == 1500 and total["Principal"] == 6000 - owed["Bimla"]
    (cash,), _ = table(regular["Cash Box"], "Opening Cash Balance")
    assert cash["Total Incoming"] == 1500 and cash["Opening Cash Balance"] == 1770
    assert cash["Opening Cash Balance"] + cash["Total Incoming"] - (cash["Total Outgoing"] or 0) \
        == cash["Closing Balance"]
    present, _ = table(regular["Attendance"], "SN")
    assert {r["Attendance"] for r in present} == {"Present"} and len(present) == 4

    assert c.get("/api/lokos/cutoff.xlsx?on=2099-01-01").json()["error"]["code"] == "lokos_date_ahead"


# ---- A regular meeting and the profiles, on the demo group --------------------------------------

@pytest.fixture
def demo(fresh_db):
    settings = Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True, field_encryption_key=KEY)
    with TestClient(create_app(settings)) as c:
        yield c


def _ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def test_a_meeting_workbook_runs_from_opening_to_closing_and_profiles_stay_masked(demo):
    c = demo
    meeting = start_meeting(c)
    ids = {m["name_roman"]: m["id"] for m in c.get("/api/group").json()["members"]}
    c.put(f"/api/meetings/{meeting['id']}/attendance",
          json={"present_member_ids": [ids[n] for n in ("Sunita", "Rekha", "Meena")]})
    for name, body in (("Sunita", {"savings": 100, "repayment": 500}), ("Rekha", {"savings": 100})):
        tx = _ok(c.post("/api/transactions", json={"meeting_id": meeting["id"], "member_id": ids[name], **body}))
        _ok(c.post(f"/api/transactions/{tx['id']}/confirm"))
    rent = _ok(c.post(f"/api/meetings/{meeting['id']}/group-transactions",
                      json={"kind": "other_receipt", "amount": 200, "purpose": "tent ka kiraya"}))
    _ok(c.post(f"/api/group-transactions/{rent['id']}/confirm", json={"said": "haan"}))
    group_id = c.get("/api/group").json()["id"]
    account = _ok(c.post(f"/api/groups/{group_id}/bank-accounts", json={
        "bank_name": "SBI", "branch": "Rampur", "ifsc": "SBIN0001234", "number": "123456789012"}))
    deposit = _ok(c.post("/api/bank/transactions", json={"account_id": account["id"], "kind": "deposit",
                                                         "amount": 300, "meeting_id": meeting["id"]}))
    _ok(c.post(f"/api/bank/transactions/{deposit['transaction']['id']}/answer", json={"said": "haan"}))

    book = download(c, f"/api/lokos/meetings/{meeting['id']}.xlsx")
    assert list(book) == ["Meeting", "Attendance", "Member Transaction", "Member Summary", "Loan Request",
                          "Loan Disbursement", "Group Transaction", "New Borrowings", "Bank", "Cash Box", "Correction"]
    lines, total = table(book["Member Transaction"], "SN")
    assert [(r["Member Name"], r["Screen"], r["Amount"], r["Principal"], r["Interest"]) for r in lines] == [
        ("Sunita", "Compulsory Savings", 100, None, None), ("Sunita", "Loan Repayment", 500, 450, 50),
        ("Rekha", "Compulsory Savings", 100, None, None)]
    assert total["Amount"] == 700
    group_rows, _ = table(book["Group Transaction"], "SN")
    assert [(g["Screen"], g["Type"], g["Amount"], g["Mode"]) for g in group_rows] == [
        ("Receipt & Income", "Other Receipt", 200, "Cash"), ("Cash Withdrawal/Deposit", "Cash Deposit", 300, None)]
    (cash,), _ = table(book["Cash Box"], "Opening Cash Balance")
    assert (cash["Total Incoming"], cash["Total Outgoing"]) == (900, 300)
    assert cash["Opening Cash Balance"] + 900 - 300 == cash["Closing Balance"]
    (bank,), _ = table(book["Bank"], "Bank")
    assert (bank["Account Number"], bank["Opening Balance"], bank["Amount Received"], bank["Closing Balance"]) \
        == ("XXXX9012", 0, 300, 300)
    (row,), _ = table(book["Meeting"], "SHG Name")
    assert (row["Present"], row["Meeting Type"], row["Sealed"], row["Cash at Bank: Closing"]) == \
        (3, "Regular", "No", 300)
    assert row["Cash in Hand: Closing"] == cash["Closing Balance"]

    r = c.get("/api/lokos/profiles.xlsx")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert not any(b"123456789012" in z.read(n) for n in z.namelist())
    profiles = read_xlsx(r.content)
    (shg,), _ = table(profiles["SHG Profile"], "SHG Name")
    assert shg["SHG Name"] == "Jai Maa Durga SHG" and shg["Meeting Frequency"] == "Monthly"
    people, _ = table(profiles["Members"], "SN")
    assert {"Sunita", "Rekha", "Meena"} <= {p["Member Name"] for p in people}
    banks, _ = table(profiles["Bank Accounts"], "SN")
    assert [(b["Bank"], b["Account Number"], b["Primary Account"]) for b in banks] == [("SBI", "XXXX9012", "Yes")]
    bearers, _ = table(profiles["Office Bearers"], "SN")
    assert [b["Designation"] for b in bearers] == ["President", "Secretary", "Treasurer"]
    assert bearers_of(c) is not None
