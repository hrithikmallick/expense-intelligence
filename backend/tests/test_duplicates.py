"""Coverage for mark_duplicates, which is what stops one source double-counting.

It had no test at all, and it is the only thing keeping a re-uploaded statement from
inflating every total.
"""

from decimal import Decimal

from app.db import connect
from app.repositories import (
    create_data_source,
    dashboard_summary,
    insert_transactions,
    list_transactions,
    mark_duplicates,
)
from tests.conftest import register, requires_db

pytestmark = requires_db

STATEMENT = "date,merchant,amount\n2026-08-12,SWIGGY,1240\n2026-08-13,AMAZON,2399.50\n"


def row(merchant, amount, day=12):
    return {
        "transaction_date": f"2026-08-{day:02d}",
        "merchant_raw": merchant,
        "merchant": merchant,
        "amount": Decimal(str(amount)),
        "category": "Shopping",
        "source": "test",
        "confidence": "0.90",
    }


def fresh_user(client, account):
    user_id = register(client, account).json()["id"]
    with connect() as conn:
        conn.execute("delete from transactions where user_id = %s", (user_id,))
    return user_id


def seed(user_id, rows):
    source = create_data_source(user_id, "upload_statement", "test.csv")
    insert_transactions(user_id, rows, data_source_id=source["id"])


def test_an_exact_repeat_is_flagged_not_deleted(client, account):
    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1240), row("Swiggy", 1240)])

    assert len(list_transactions(user_id)) == 1
    with connect() as conn:
        total = conn.execute(
            "select count(*) as n from transactions where user_id = %s", (user_id,)
        ).fetchone()
    assert total["n"] == 2, "the duplicate should be kept for traceability, only hidden"


def test_the_first_occurrence_survives(client, account):
    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1240), row("Swiggy", 1240)])
    with connect() as conn:
        flags = conn.execute(
            "select is_duplicate from transactions where user_id = %s order by created_at",
            (user_id,),
        ).fetchall()
    assert [flag["is_duplicate"] for flag in flags] == [False, True]


def test_duplicates_are_excluded_from_totals(client, account):
    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1240), row("Swiggy", 1240)])
    assert dashboard_summary(user_id)["total_spending"] == Decimal("1240.00")


def test_re_uploading_the_same_statement_does_not_double_the_total(client, account):
    register(client, account)
    with connect() as conn:
        conn.execute(
            "delete from transactions where user_id = (select id from users where email = %s)",
            (account["email"],),
        )
    files = {"file": ("statement.csv", STATEMENT, "text/csv")}
    client.post("/uploads/statements", files=files)
    first = client.get("/dashboard/summary").json()["total_spending"]

    client.post("/uploads/statements", files={"file": ("statement.csv", STATEMENT, "text/csv")})
    second = client.get("/dashboard/summary").json()["total_spending"]

    assert first == second, "re-uploading the same statement must not inflate spending"


def test_different_amounts_are_not_duplicates(client, account):
    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1240), row("Swiggy", 1241)])
    assert len(list_transactions(user_id)) == 2


def test_different_dates_are_not_duplicates(client, account):
    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1240, day=12), row("Swiggy", 1240, day=13)])
    assert len(list_transactions(user_id)) == 2


def test_three_identical_rows_leave_one_visible(client, account):
    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1240)] * 3)
    assert len(list_transactions(user_id)) == 1


def test_duplicates_are_scoped_to_one_user(client, account):
    """Two people spending the same amount at the same shop on the same day is normal."""
    from fastapi.testclient import TestClient

    from app.main import app

    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1240)])

    with TestClient(app) as other:
        other_id = other.post(
            "/auth/register", json={**account, "email": f"dup-{account['email']}"}
        ).json()["id"]
        with connect() as conn:
            conn.execute("delete from transactions where user_id = %s", (other_id,))
        seed(other_id, [row("Swiggy", 1240)])
        assert len(list_transactions(other_id)) == 1

    assert len(list_transactions(user_id)) == 1


def test_a_correction_can_create_a_duplicate_and_it_is_re_flagged(client, account):
    """Renaming a merchant onto an existing one must re-run detection."""
    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1240), row("Zomato", 1240)])
    assert len(list_transactions(user_id)) == 2

    target = next(t for t in list_transactions(user_id) if t["merchant"] == "Zomato")
    response = client.patch(f"/transactions/{target['id']}", json={"merchant": "Swiggy"})
    assert response.status_code == 200
    assert len(list_transactions(user_id)) == 1


def test_marking_is_idempotent(client, account):
    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1240), row("Swiggy", 1240)])
    before = [t["id"] for t in list_transactions(user_id)]
    mark_duplicates(user_id)
    mark_duplicates(user_id)
    assert [t["id"] for t in list_transactions(user_id)] == before
