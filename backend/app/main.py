from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Cookie, FastAPI, File, HTTPException, Response, UploadFile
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
from app.config import frontend_url, seed_demo_data
from app.db import run_migrations
from app.google.sso import authorization_url, verified_profile
from app.repositories import (
    add_ingestion_job,
    complete_ingestion_job,
    create_session,
    create_user,
    dashboard_summary,
    delete_session,
    fail_ingestion_job,
    get_or_create_google_user,
    insert_transactions,
    list_conversations,
    list_jobs,
    list_messages,
    list_transactions,
    mark_duplicates,
    owned_conversation,
    purge_expired_sessions,
    seed_demo,
    subscriptions,
    update_transaction,
    user_by_email,
)
from app.schemas import ChatRequest, Credentials, RegisterRequest, TransactionUpdate
from app.security import hash_password, new_session_token, token_fingerprint, verify_password
from app.services.parsing import parse_csv_statement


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
    except google_exceptions.GoogleAuthError as exc:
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


@app.post("/uploads/statements")
async def upload_statement(
    user: CurrentUser, file: Annotated[UploadFile, File()]
) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="MVP upload supports CSV statements first")
    job_id = add_ingestion_job(user["id"], file.filename)
    try:
        rows = parse_csv_statement((await file.read()).decode("utf-8-sig"), file.filename)
        count = insert_transactions(user["id"], rows)
    except Exception:
        fail_ingestion_job(job_id, user["id"])
        raise
    return {
        "job": complete_ingestion_job(job_id, user["id"], count),
        "records_imported": count,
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
