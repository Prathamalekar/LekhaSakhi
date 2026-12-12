"""Migration 0003 brings each group's old stored balances into the books, and back on downgrade."""

from alembic import command
from sqlalchemy import text

from app.core.database import SYSTEM, alembic_config, make_engine, migrate, scoped_session
from app.ledger.chain import verify_chain
from app.ledger.positions import group_totals, positions


def test_old_balances_become_one_opening_entry_and_come_back_on_downgrade(fresh_db, owner_engine):
    config = alembic_config(fresh_db)
    command.downgrade(config, "0002")
    try:
        with owner_engine.begin() as conn:
            conn.execute(text("""INSERT INTO "group" (id, name, savings_per_meeting, interest_rate_percent_per_month,
                                 meeting_frequency, opening_earnings) VALUES ('G1', 'Old SHG', 100, 1, 'monthly', 400)"""))
            for mid, savings, loan in (("M1", 2400, 5000), ("M2", 2200, 0), ("M3", 0, 0)):
                conn.execute(text("INSERT INTO member (id, group_id, name_roman, name_devanagari, aliases, savings_total, "
                                  "loan_principal) VALUES (:id, 'G1', :id, 'x', '[]', :s, :l)"),
                             {"id": mid, "s": savings, "l": loan})
            conn.execute(text("INSERT INTO meeting (id, group_id, date, status) VALUES ('MT1', 'G1', '2026-11-01', 'closed')"))
            conn.execute(text("""INSERT INTO "transaction" (id, meeting_id, member_id, type, amount, status, source, created_at)
                                 VALUES ('T1', 'MT1', 'M1', 'interest', 50, 'confirmed', 'browser', now()),
                                        ('T2', 'MT1', 'M1', 'fine', 10, 'pending', 'browser', now())"""))
        migrate(fresh_db)
        engine = make_engine(fresh_db)
        with scoped_session(engine, SYSTEM) as s:
            everyone = positions(s, "G1")
            assert (everyone["M1"].savings_total, everyone["M1"].loan) == (2400, 5000)
            assert (everyone["M2"].savings_total, everyone["M2"].loan) == (2200, 0)
            assert "M3" not in everyone          # no balance, no accounts: she can still be removed
            totals = group_totals(s, "G1")
            assert (totals.earnings, totals.cash) == (450, 2400 + 2200 + 450 - 5000)
            assert verify_chain(s, "G1").ok and verify_chain(s, "G1").entries == 1
        engine.dispose()

        command.downgrade(config, "0002")
        with owner_engine.connect() as conn:
            rows = conn.execute(text("SELECT id, savings_total, loan_principal FROM member ORDER BY id")).all()
            earnings = conn.execute(text('SELECT opening_earnings FROM "group"')).scalar()
        assert [tuple(r) for r in rows] == [("M1", 2400, 5000), ("M2", 2200, 0), ("M3", 0, 0)]
        assert earnings == 400
    finally:
        with owner_engine.begin() as conn:
            conn.execute(text('TRUNCATE "group", member, meeting, "transaction" CASCADE'))
        migrate(fresh_db)
