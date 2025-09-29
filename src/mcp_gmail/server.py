import os
import pathlib
from typing import List, Dict, Any

from mcp.server.fastmcp import FastMCP

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# ---- Gmail OAuth config ------------------------------------------------------

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
SECRETS_PATH = os.getenv("GMAIL_CLIENT_SECRETS", "client_secret.json")
TOKEN_PATH = pathlib.Path.home() / ".mcp_gmail_token.json"


# prompts


def _get_creds() -> Credentials:
    """Load cached creds or run the Desktop (installed app) OAuth flow."""
    creds: Credentials | None = None
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    # If missing/invalid, run local server flow (opens browser)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            # Refresh happens automatically once the client is used.
            pass
        else:
            flow = InstalledAppFlow.from_client_secrets_file(SECRETS_PATH, SCOPES)
            creds = flow.run_local_server(port=0, prompt="consent")
        TOKEN_PATH.write_text(creds.to_json())

    return creds


def _gmail():
    """Build a Gmail API client with cached/authorized credentials."""
    creds = _get_creds()
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


# ---- MCP server & tools ------------------------------------------------------

server = FastMCP(name="mcp-gmail")

@server.prompt()
def list_recent_5():
    """
    Show the 5 most recent messages in Inbox
    """
    return (
        "Call the mcp-gmail tool ´list_inbox´ with limit=5 and present a compact table with Date, From, Subject"
    )

@server.tool()
def list_inbox(limit: int = 5) -> List[Dict[str, Any]]:
    """
    List recent Inbox messages.
    Returns: [{id, snippet, internalDate, labelIds, headers}]
    """
    svc = _gmail()
    limit = max(1, min(limit, 50))
    ids = (
        svc.users()
        .messages()
        .list(userId="me", q="in:inbox", maxResults=limit)
        .execute()
        .get("messages", [])
    )

    results: List[Dict[str, Any]] = []
    for m in ids:
        full = (
            svc.users()
            .messages()
            .get(
                userId="me",
                id=m["id"],
                format="metadata",
                metadataHeaders=["Subject", "From", "Date"],
            )
            .execute()
        )
        headers = {h["name"]: h["value"] for h in full.get("payload", {}).get("headers", [])}
        results.append(
            {
                "id": full.get("id"),
                "snippet": full.get("snippet"),
                "internalDate": full.get("internalDate"),
                "labelIds": full.get("labelIds", []),
                "headers": headers,
            }
        )
    return results


@server.tool()
def search_mail(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Search messages using Gmail's 'q' syntax (e.g., 'from:alice is:unread newer_than:7d').
    Returns: [{id, snippet, headers}]
    """
    svc = _gmail()
    limit = max(1, min(limit, 50))
    ids = (
        svc.users()
        .messages()
        .list(userId="me", q=query, maxResults=limit)
        .execute()
        .get("messages", [])
    )

    out: List[Dict[str, Any]] = []
    for m in ids:
        full = (
            svc.users()
            .messages()
            .get(
                userId="me",
                id=m["id"],
                format="metadata",
                metadataHeaders=["Subject", "From", "Date"],
            )
            .execute()
        )
        headers = {h["name"]: h["value"] for h in full.get("payload", {}).get("headers", [])}
        out.append({"id": full.get("id"), "snippet": full.get("snippet"), "headers": headers})
    return out


# ---- stdio entrypoint (FastMCP 1.x) -----------------------------------------

if __name__ == "__main__":
    # Default transport is stdio; this is what Claude Desktop expects.
    server.run()
