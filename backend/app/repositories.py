from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from psycopg.types.json import Json

from app.config import session_ttl_hours
from app.db import connect
from app.services.intelligence import duplicate_key

DEMO_ROWS = [
    ("2026-08-01", "SWIGGY INSTAMART", "Swiggy", 1240, "Food and Dining"),
    ("2026-08-03", "AMZN Mktp IN", "Amazon", 5299, "Shopping"),
    ("2026-08-05", "NETFLIX.COM", "Netflix", 649, "Subscriptions"),
    ("2026-07-05", "NETFLIX.COM", "Netflix", 649, "Subscriptions"),
    ("2026-06-05", "NETFLIX.COM", "Netflix", 649, "Subscriptions"),
    ("2026-08-07", "BSES ELECTRICITY", "BSES", 2380, "Utilities"),
]
EDITABLE_COLUMNS = ("category", "merchant")


# --- users and sessions -------------------------------------------------------


def create_user(email: str, password_hash: str, display_name: str) -> dict | None:
    """Returns None when the email is already registered."""
    with connect() as conn:
        return conn.execute(
            """
            insert into users (id, email, password_hash, display_name)
            values (%s, %s, %s, %s)
            on conflict (email) do nothing
            returning id, email, display_name
            """,
            (str(uuid4()), email, password_hash, display_name),
        ).fetchone()


def get_or_create_google_user(google_sub: str, email: str, display_name: str) -> dict:
    """Links Google identity to an existing email account or creates a locked user."""
    with connect() as conn:
        existing = conn.execute(
            """
            select users.id, users.email, users.display_name
            from google_identities
            join users on users.id = google_identities.user_id
            where google_identities.google_sub = %s
            """,
            (google_sub,),
        ).fetchone()
        if existing:
            return existing
        user = conn.execute(
            """
            insert into users (id, email, password_hash, display_name)
            values (%s, %s, 'google-sso', %s)
            on conflict (email) do update set email = excluded.email
            returning id, email, display_name
            """,
            (str(uuid4()), email, display_name or email),
        ).fetchone()
        conn.execute(
            """
            insert into google_identities (id, user_id, google_sub, email)
            values (%s, %s, %s, %s)
            on conflict (google_sub) do nothing
            """,
            (str(uuid4()), user["id"], google_sub, email),
        )
        return user


def user_by_email(email: str) -> dict | None:
    with connect() as conn:
        return conn.execute("select * from users where email = %s", (email,)).fetchone()


def create_session(user_id: str, token_fingerprint: str) -> datetime:
    expires_at = datetime.now(UTC) + timedelta(hours=session_ttl_hours())
    with connect() as conn:
        conn.execute(
            """
            insert into sessions (id, user_id, token_hash, expires_at)
            values (%s, %s, %s, %s)
            """,
            (str(uuid4()), user_id, token_fingerprint, expires_at),
        )
    return expires_at


def user_for_session(token_fingerprint: str) -> dict | None:
    with connect() as conn:
        return conn.execute(
            """
            select users.id, users.email, users.display_name
            from sessions
            join users on users.id = sessions.user_id
            where sessions.token_hash = %s and sessions.expires_at > now()
            """,
            (token_fingerprint,),
        ).fetchone()


def delete_session(token_fingerprint: str) -> None:
    with connect() as conn:
        conn.execute("delete from sessions where token_hash = %s", (token_fingerprint,))


def purge_expired_sessions() -> int:
    with connect() as conn:
        return conn.execute("delete from sessions where expires_at <= now()").rowcount


# --- connected accounts -------------------------------------------------------


def upsert_connected_account(
    user_id: str,
    provider: str,
    provider_account_id: str,
    email: str,
    scopes: list[str],
    encrypted_refresh_token: str,
    access_token_expires_at: datetime | None,
) -> dict:
    with connect() as conn:
        account = conn.execute(
            """
            insert into connected_accounts
            (id, user_id, provider, provider_account_id, email, scopes, status)
            values (%s, %s, %s, %s, %s, %s, 'connected')
            on conflict (user_id, provider, provider_account_id)
            do update set email = excluded.email, scopes = excluded.scopes,
                          status = 'connected', updated_at = now()
            returning *
            """,
            (str(uuid4()), user_id, provider, provider_account_id, email, scopes),
        ).fetchone()
        conn.execute(
            """
            insert into oauth_tokens
            (id, connected_account_id, encrypted_refresh_token, access_token_expires_at)
            values (%s, %s, %s, %s)
            on conflict (connected_account_id)
            do update set encrypted_refresh_token = excluded.encrypted_refresh_token,
                          access_token_expires_at = excluded.access_token_expires_at,
                          updated_at = now()
            """,
            (str(uuid4()), account["id"], encrypted_refresh_token, access_token_expires_at),
        )
        return account


def connected_account_status(user_id: str, provider: str) -> dict:
    with connect() as conn:
        account = conn.execute(
            """
            select id, email, status, scopes, updated_at
            from connected_accounts
            where user_id = %s and provider = %s
            order by updated_at desc
            limit 1
            """,
            (user_id, provider),
        ).fetchone()
    return account or {"status": "disconnected"}


def list_connected_accounts(user_id: str, provider: str) -> list[dict]:
    """Every live account for the provider. A user may connect several mailboxes."""
    with connect() as conn:
        return list(
            conn.execute(
                """
                select id, email, provider_account_id, status, scopes, created_at, updated_at
                from connected_accounts
                where user_id = %s and provider = %s and status = 'connected'
                order by created_at
                """,
                (user_id, provider),
            )
        )


def disconnect_connected_account_by_id(account_id: str, user_id: str) -> bool:
    """Scoped by user_id so one user cannot disconnect another user's mailbox."""
    with connect() as conn:
        return (
            conn.execute(
                """
                update connected_accounts
                set status = 'disconnected', updated_at = now()
                where id = %s and user_id = %s and status = 'connected'
                """,
                (account_id, user_id),
            ).rowcount
            > 0
        )


def disconnect_connected_account(user_id: str, provider: str) -> bool:
    with connect() as conn:
        return (
            conn.execute(
                """
                update connected_accounts
                set status = 'disconnected', updated_at = now()
                where user_id = %s and provider = %s and status = 'connected'
                """,
                (user_id, provider),
            ).rowcount
            > 0
        )


def add_uploaded_document(user_id: str, filename: str, mime_type: str, source_type: str) -> dict:
    with connect() as conn:
        return conn.execute(
            """
            insert into uploaded_documents
            (id, user_id, source_type, filename, mime_type)
            values (%s, %s, %s, %s, %s)
            returning *
            """,
            (str(uuid4()), user_id, source_type, filename, mime_type),
        ).fetchone()


def complete_uploaded_document(document_id: str, user_id: str) -> dict | None:
    return set_uploaded_document_status(document_id, user_id, "completed")


def fail_uploaded_document(document_id: str, user_id: str) -> dict | None:
    return set_uploaded_document_status(document_id, user_id, "failed")


def set_uploaded_document_status(document_id: str, user_id: str, status: str) -> dict | None:
    with connect() as conn:
        return conn.execute(
            """
            update uploaded_documents
            set processing_status = %s, updated_at = now()
            where id = %s and user_id = %s
            returning *
            """,
            (status, document_id, user_id),
        ).fetchone()


# --- transactions -------------------------------------------------------------


def seed_demo(user_id: str) -> None:
    with connect() as conn:
        for txn_date, raw, merchant, amount, category in DEMO_ROWS:
            conn.execute(
                """
                insert into transactions
                (id, user_id, transaction_date, merchant_raw, merchant, amount, category, source)
                values (%s, %s, %s, %s, %s, %s, %s, 'demo')
                """,
                (str(uuid4()), user_id, txn_date, raw, merchant, amount, category),
            )


def add_ingestion_job(user_id: str, filename: str) -> str:
    job_id = str(uuid4())
    with connect() as conn:
        conn.execute(
            """
            insert into ingestion_jobs (id, user_id, filename, status)
            values (%s, %s, %s, 'processing')
            """,
            (job_id, user_id, filename),
        )
    return job_id


def complete_ingestion_job(job_id: str, user_id: str, count: int) -> dict | None:
    with connect() as conn:
        return conn.execute(
            """
            update ingestion_jobs
            set status = 'completed', records_imported = %s, completed_at = now()
            where id = %s and user_id = %s returning *
            """,
            (count, job_id, user_id),
        ).fetchone()


def fail_ingestion_job(job_id: str, user_id: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            update ingestion_jobs
            set status = 'failed', completed_at = now()
            where id = %s and user_id = %s
            """,
            (job_id, user_id),
        )


def list_jobs(user_id: str) -> list[dict]:
    with connect() as conn:
        return list(
            conn.execute(
                "select * from ingestion_jobs where user_id = %s order by created_at desc",
                (user_id,),
            )
        )


def create_data_source(
    user_id: str,
    kind: str,
    label: str,
    document_id: str | None = None,
    connected_account_id: str | None = None,
    financial_account_id: str | None = None,
) -> dict:
    with connect() as conn:
        return conn.execute(
            """
            insert into data_sources
            (id, user_id, kind, label, document_id, connected_account_id, financial_account_id)
            values (%s, %s, %s, %s, %s, %s, %s)
            returning *
            """,
            (
                str(uuid4()),
                user_id,
                kind,
                label,
                document_id,
                connected_account_id,
                financial_account_id,
            ),
        ).fetchone()


def insert_transactions(
    user_id: str,
    rows: list[dict],
    source_id: str | None = None,
    data_source_id: str | None = None,
) -> int:
    """Rows carry direction and transaction_type when the adapter knows them; the
    column defaults describe a card-style expense, which is what CSV and PDF
    statement rows are until the bank adapter lands."""
    with connect() as conn:
        for row in rows:
            conn.execute(
                """
                insert into transactions
                (id, user_id, transaction_date, merchant_raw, merchant, amount,
                 category, source, confidence, data_source_id, direction,
                 transaction_type, description, reference_number)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(uuid4()),
                    user_id,
                    row["transaction_date"],
                    row["merchant_raw"],
                    row["merchant"],
                    row["amount"],
                    row["category"],
                    source_id or row["source"],
                    row["confidence"],
                    data_source_id,
                    row.get("direction", "debit"),
                    row.get("transaction_type", "expense"),
                    row.get("description"),
                    row.get("reference_number"),
                ),
            )
    mark_duplicates(user_id)
    return len(rows)


def mark_duplicates(user_id: str) -> None:
    """Flags repeats of an identical merchant/date/amount within one user's ledger."""
    seen: set = set()
    with connect() as conn:
        rows = conn.execute(
            """
            select id, merchant, transaction_date, amount, is_duplicate
            from transactions where user_id = %s
            order by transaction_date, merchant, amount, created_at
            """,
            (user_id,),
        ).fetchall()
        for row in rows:
            key = duplicate_key(row)
            is_duplicate = key in seen
            seen.add(key)
            if is_duplicate != row["is_duplicate"]:
                conn.execute(
                    "update transactions set is_duplicate = %s where id = %s",
                    (is_duplicate, row["id"]),
                )


def list_transactions(
    user_id: str,
    category: str | None = None,
    merchant: str | None = None,
    spend_only: bool = False,
) -> list[dict]:
    """spend_only applies Rule B: transfers between the user's own accounts, income,
    and refunds are real transactions but they are not spending. The ledger view wants
    everything; every total wants spend_only."""
    sql = "select * from transactions where user_id = %s and not is_duplicate"
    params: list = [user_id]
    if spend_only:
        sql += " and counts_as_spend"
    if category:
        sql += " and lower(category) = lower(%s)"
        params.append(category)
    if merchant:
        sql += " and merchant ilike %s"
        params.append(f"%{merchant}%")
    with connect() as conn:
        return list(conn.execute(f"{sql} order by transaction_date desc", params))


def update_transaction(transaction_id: str, user_id: str, payload: dict) -> dict | None:
    fields = {key: payload[key] for key in EDITABLE_COLUMNS if payload.get(key)}
    if not fields:
        return None
    assignments = ", ".join(f"{key} = %s" for key in fields)
    with connect() as conn:
        return conn.execute(
            f"update transactions set {assignments} where id = %s and user_id = %s returning *",
            [*fields.values(), transaction_id, user_id],
        ).fetchone()


def dashboard_summary(user_id: str) -> dict:
    """Totals count spending only. The recent-transaction list shows everything,
    because a transfer is still something the user wants to see in their ledger."""
    spend = list_transactions(user_id, spend_only=True)
    everything = list_transactions(user_id)
    by_category = totals(spend, "category")
    month = month_totals(user_id)
    return {
        "total_spending": sum(row["amount"] for row in spend),
        "current_month_spending": month["current"],
        "previous_month_spending": month["previous"],
        "month_over_month_difference": month["current"] - month["previous"],
        "transaction_count": len(spend),
        "excluded_transfer_count": len(everything) - len(spend),
        "category_breakdown": by_category,
        "merchant_breakdown": totals(spend, "merchant"),
        "recent_transactions": everything[:5],
        "smart_insights": insights(by_category, subscriptions(user_id)),
    }


def month_totals(user_id: str) -> dict[str, Decimal]:
    """Returns current and previous calendar-month expense totals."""
    with connect() as conn:
        row = conn.execute(
            """
            with bounds as (
              select date_trunc('month', current_date)::date as current_start,
                     (
                       date_trunc('month', current_date) - interval '1 month'
                     )::date as previous_start
            )
            select
              coalesce(sum(amount) filter (
                where transaction_date >= bounds.current_start
              ), 0) as current,
              coalesce(sum(amount) filter (
                where transaction_date >= bounds.previous_start
                  and transaction_date < bounds.current_start
              ), 0) as previous
            from transactions, bounds
            where user_id = %s and not is_duplicate and counts_as_spend
            """,
            (user_id,),
        ).fetchone()
    return {"current": row["current"], "previous": row["previous"]}


def totals(rows: list[dict], key: str) -> dict[str, Decimal]:
    result: dict[str, Decimal] = {}
    for row in rows:
        result[row[key]] = result.get(row[key], Decimal("0")) + row["amount"]
    return result


def subscriptions(user_id: str) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for row in list_transactions(user_id, spend_only=True):
        grouped.setdefault(row["merchant"], []).append(row)
    found = []
    for merchant, rows in grouped.items():
        if len(rows) >= 3 or any(row["category"] == "Subscriptions" for row in rows):
            latest = max(rows, key=lambda row: row["transaction_date"])
            found.append(
                {
                    "merchant": merchant,
                    "amount": latest["amount"],
                    "frequency": "Monthly",
                    "next_expected_date": latest["transaction_date"] + timedelta(days=30),
                    "annual_cost": latest["amount"] * 12,
                }
            )
    return found


# --- conversations ------------------------------------------------------------


def create_conversation(user_id: str, title: str) -> str:
    conversation_id = str(uuid4())
    with connect() as conn:
        conn.execute(
            "insert into conversations (id, user_id, title) values (%s, %s, %s)",
            (conversation_id, user_id, title[:120]),
        )
    return conversation_id


def owned_conversation(conversation_id: str, user_id: str) -> dict | None:
    """Ownership gate: returns None when the conversation belongs to someone else."""
    with connect() as conn:
        return conn.execute(
            "select * from conversations where id = %s and user_id = %s",
            (conversation_id, user_id),
        ).fetchone()


def add_message(
    conversation_id: str,
    role: str,
    content: str,
    agent: str | None = None,
    tool_calls: list | None = None,
) -> None:
    with connect() as conn:
        conn.execute(
            """
            insert into messages (id, conversation_id, role, content, agent, tool_calls)
            values (%s, %s, %s, %s, %s, %s)
            """,
            (str(uuid4()), conversation_id, role, content, agent, Json(tool_calls or [])),
        )


def list_messages(conversation_id: str) -> list[dict]:
    with connect() as conn:
        return list(
            conn.execute(
                "select * from messages where conversation_id = %s order by created_at",
                (conversation_id,),
            )
        )


def list_conversations(user_id: str) -> list[dict]:
    with connect() as conn:
        return list(
            conn.execute(
                "select * from conversations where user_id = %s order by created_at desc",
                (user_id,),
            )
        )


def insights(by_category: dict[str, Decimal], recurring: list[dict]) -> list[str]:
    if not by_category:
        return ["Upload a statement to unlock category insights."]
    top = max(by_category, key=by_category.get)
    found = [f"{top} is currently your largest category."]
    if recurring:
        names = ", ".join(item["merchant"] for item in recurring[:3])
        found.append(f"Recurring payments detected: {names}.")
    return found
