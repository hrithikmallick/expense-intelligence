from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import Cookie, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from google.auth import exceptions as google_exceptions

from app.agent.manager import run_agent_chat
from app.auth import (
    SESSION_COOKIE,
    CurrentUser,
    clear_session_cookie,
    set_session_cookie,
)
from app.config import cookie_secure, frontend_url, seed_demo_data
from app.db import run_migrations
from app.documents.pdf import parse_pdf_statement
from app.google.gmail import GMAIL_READONLY_SCOPE
from app.google.gmail import authorization_url as gmail_authorization_url
from app.google.gmail import exchange_code as gmail_exchange_code
from app.google.sso import authorization_url, verified_profile
from app.google.sync import sync_gmail_account
from app.repositories import (
    add_ingestion_job,
    add_uploaded_document,
    complete_ingestion_job,
    complete_uploaded_document,
    connected_account_status,
    create_data_source,
    create_session,
    create_user,
    dashboard_summary,
    delete_session,
    delete_transaction,
    disconnect_connected_account,
    disconnect_connected_account_by_id,
    fail_ingestion_job,
    fail_uploaded_document,
    get_or_create_google_user,
    insert_transactions,
    list_connected_accounts,
    list_conversations,
    list_email_messages,
    list_jobs,
    list_messages,
    list_transactions,
    mark_duplicates,
    owned_conversation,
    purge_expired_sessions,
    seed_demo,
    subscriptions,
    update_transaction,
    upsert_connected_account,
    user_by_email,
)
from app.schemas import ChatRequest, Credentials, RegisterRequest, TransactionUpdate
from app.security import (
    encrypt_token,
    hash_password,
    new_session_token,
    token_fingerprint,
    verify_password,
)
from app.services.parsing import decode_csv, parse_bank_csv, parse_csv_statement
from app.services.statements import apply_bank_semantics, apply_card_semantics


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    run_migrations()
    purge_expired_sessions()
    yield


app = FastAPI(title="Expense Intelligence MVP", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# --- authentication -----------------------------------------------------------


def start_session(response: Response, user_id: str) -> None:
    token = new_session_token()
    create_session(user_id, token_fingerprint(token))
    set_session_cookie(response, token)


@app.post("/auth/register", status_code=201)
def register(payload: RegisterRequest, response: Response) -> dict:
    user = create_user(payload.email, hash_password(payload.password), payload.display_name)
    if not user:
        raise HTTPException(status_code=409, detail="That email is already registered")
    if seed_demo_data():
        seed_demo(user["id"])
    start_session(response, user["id"])
    return user


@app.post("/auth/login")
def login(payload: Credentials, response: Response) -> dict:
    user = user_by_email(payload.email)
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    start_session(response, user["id"])
    return {"id": user["id"], "email": user["email"], "display_name": user["display_name"]}


@app.get("/auth/google/start")
def google_start(response: Response) -> dict:
    url, state = authorization_url()
    response.set_cookie(
        "google_oauth_state",
        state,
        max_age=600,
        httponly=True,
        secure=False,
        samesite="lax",
        path="/",
    )
    return {"authorization_url": url}


@app.get("/auth/google/callback")
def google_callback(
    code: str,
    state: str,
    response: Response,
    google_oauth_state: Annotated[str | None, Cookie()] = None,
) -> RedirectResponse:
    if not google_oauth_state or google_oauth_state != state:
        raise HTTPException(status_code=400, detail="Invalid Google sign-in state")
    try:
        profile = verified_profile(code)
    except (google_exceptions.GoogleAuthError, Exception) as exc:
        raise HTTPException(status_code=400, detail="Google sign-in verification failed") from exc
    if not profile.get("email_verified"):
        raise HTTPException(status_code=400, detail="Google email is not verified")
    user = get_or_create_google_user(profile["sub"], profile["email"], profile.get("name", ""))
    redirect = RedirectResponse(frontend_url())
    start_session(redirect, user["id"])
    redirect.delete_cookie("google_oauth_state", path="/")
    return redirect


@app.post("/auth/logout", status_code=204)
def logout(
    response: Response,
    expense_session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> None:
    if expense_session:
        delete_session(token_fingerprint(expense_session))
    clear_session_cookie(response)


@app.get("/auth/me")
def me(user: CurrentUser) -> dict:
    return user


# --- Gmail connection ---------------------------------------------------------


def gmail_return_url(query: str) -> str:
    """Query has to precede the fragment, or the browser keeps it inside the hash."""
    return f"{frontend_url().rstrip('/')}/?{query}#upload"


@app.get("/gmail/connect")
def gmail_connect(response: Response, _: CurrentUser) -> dict:
    url, state = gmail_authorization_url()
    response.set_cookie(
        "gmail_oauth_state",
        state,
        max_age=600,
        httponly=True,
        secure=cookie_secure(),
        samesite="lax",
        path="/",
    )
    return {"authorization_url": url}


@app.get("/gmail/callback")
def gmail_callback(
    code: str,
    state: str,
    user: CurrentUser,
    gmail_oauth_state: Annotated[str | None, Cookie()] = None,
) -> RedirectResponse:
    # This is a browser navigation, so every outcome has to land the user back in the
    # app with something readable rather than raising JSON at them.
    try:
        if not gmail_oauth_state or gmail_oauth_state != state:
            raise HTTPException(status_code=400, detail="Invalid Gmail connection state")
        token, address, expires_at = gmail_exchange_code(code)
        if not token:
            raise HTTPException(
                status_code=400,
                detail="Google did not return a Gmail refresh token. Try connecting again.",
            )
        # Keyed on the mailbox Google reports, not the app login, so a user can
        # connect several mailboxes without them overwriting each other.
        account = upsert_connected_account(
            user["id"],
            "gmail",
            address,
            address,
            [GMAIL_READONLY_SCOPE],
            encrypt_token(token),
            expires_at,
        )
        create_data_source(user["id"], "gmail", address, connected_account_id=account["id"])
        redirect = RedirectResponse(gmail_return_url("gmail=connected"))
    except HTTPException as exc:
        redirect = RedirectResponse(gmail_return_url(f"gmail_error={quote(str(exc.detail))}"))
    redirect.delete_cookie("gmail_oauth_state", path="/")
    return redirect


@app.get("/gmail/status")
def gmail_status(user: CurrentUser) -> dict:
    return connected_account_status(user["id"], "gmail")


@app.get("/gmail/accounts")
def gmail_accounts(user: CurrentUser) -> list[dict]:
    return list_connected_accounts(user["id"], "gmail")


@app.post("/gmail/accounts/{account_id}/sync")
def gmail_sync(account_id: str, user: CurrentUser) -> dict:
    """Reads finance-shaped mail from one connected mailbox into transactions.

    Bounded (90 days, 25 messages) so it completes inside the request; Celery joins
    when the volume outgrows that."""
    return sync_gmail_account(user["id"], account_id)


@app.get("/gmail/messages")
def gmail_messages(user: CurrentUser) -> list[dict]:
    return list_email_messages(user["id"])


@app.delete("/gmail/accounts/{account_id}", status_code=204)
def gmail_disconnect_account(account_id: str, user: CurrentUser) -> None:
    if not disconnect_connected_account_by_id(account_id, user["id"]):
        raise HTTPException(status_code=404, detail="Gmail account not found")


@app.delete("/gmail/disconnect", status_code=204)
def gmail_disconnect(user: CurrentUser) -> None:
    """Disconnects every connected mailbox. Kept for the single-account UI."""
    disconnect_connected_account(user["id"], "gmail")


# --- transactions -------------------------------------------------------------


@app.get("/transactions")
def get_transactions(
    user: CurrentUser, category: str | None = None, merchant: str | None = None
) -> list[dict]:
    return list_transactions(user["id"], category, merchant)


@app.patch("/transactions/{transaction_id}")
def patch_transaction(transaction_id: str, payload: TransactionUpdate, user: CurrentUser) -> dict:
    row = update_transaction(transaction_id, user["id"], payload.model_dump())
    if not row:
        raise HTTPException(status_code=404, detail="Transaction not found")
    mark_duplicates(user["id"])
    return row


@app.delete("/transactions/{transaction_id}", status_code=204)
def remove_transaction(transaction_id: str, user: CurrentUser) -> None:
    if not delete_transaction(transaction_id, user["id"]):
        raise HTTPException(status_code=404, detail="Transaction not found")
    mark_duplicates(user["id"])


@app.post("/uploads/statements")
async def upload_statement(
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
    statement_type: Annotated[str, Form()] = "credit_card",
) -> dict[str, Any]:
    """statement_type decides what each row means: a bank statement's card payment is
    a transfer, a card statement's PAYMENT RECEIVED is never income. Defaults to
    credit_card, which matches every statement imported before the field existed."""
    if statement_type not in ("credit_card", "bank"):
        raise HTTPException(status_code=400, detail="statement_type must be credit_card or bank")
    if not file.filename:
        raise HTTPException(status_code=400, detail="Upload requires a filename")
    filename = file.filename.lower()
    if not (filename.endswith(".csv") or filename.endswith(".pdf")):
        raise HTTPException(status_code=400, detail="Upload supports CSV or PDF statements")
    job_id = add_ingestion_job(user["id"], file.filename)
    document = add_uploaded_document(
        user["id"],
        file.filename,
        file.content_type or "application/octet-stream",
        "upload",
    )
    data_source = create_data_source(
        user["id"], f"upload_{statement_type}", file.filename, document_id=document["id"]
    )
    skipped = 0
    try:
        content = await file.read()
        if filename.endswith(".csv") and statement_type == "bank":
            rows, skipped = parse_bank_csv(decode_csv(content), file.filename)
        elif filename.endswith(".csv"):
            rows = apply_card_semantics(parse_csv_statement(decode_csv(content), file.filename))
        else:
            rows = parse_pdf_statement(content, file.filename)
            rows = apply_bank_semantics(rows) if statement_type == "bank" else (
                apply_card_semantics(rows)
            )
        count = insert_transactions(user["id"], rows, document["id"], data_source["id"])
    except Exception:
        fail_ingestion_job(job_id, user["id"])
        fail_uploaded_document(document["id"], user["id"])
        raise
    document = complete_uploaded_document(document["id"], user["id"])
    return {
        "job": complete_ingestion_job(
            job_id, user["id"], count, found=count + skipped, skipped=skipped
        ),
        "document": document,
        "records_imported": count,
        "records_skipped": skipped,
    }


@app.get("/ingestion-jobs")
def ingestion_jobs(user: CurrentUser) -> list[dict]:
    return list_jobs(user["id"])


@app.get("/dashboard/summary")
def summary(user: CurrentUser) -> dict:
    return dashboard_summary(user["id"])


@app.get("/subscriptions")
def get_subscriptions(user: CurrentUser) -> list[dict]:
    return subscriptions(user["id"])


@app.post("/agent/chat")
def chat(payload: ChatRequest, user: CurrentUser) -> dict:
    try:
        return run_agent_chat(user["id"], payload.message, payload.conversation_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Agent model is not available") from exc


@app.get("/agent/conversations")
def conversations(user: CurrentUser) -> list[dict]:
    return list_conversations(user["id"])


@app.get("/agent/conversations/{conversation_id}/messages")
def conversation_messages(conversation_id: str, user: CurrentUser) -> list[dict]:
    if not owned_conversation(conversation_id, user["id"]):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return list_messages(conversation_id)
