"""Auth service — Firebase JWT verification with a dev mock fallback.

In production (FIREBASE_PROJECT_ID set):
  Calls the Firebase REST endpoint to verify the ID token, returning decoded claims.

In development (FIREBASE_PROJECT_ID unset):
  Accepts any Authorization header value as a mock UID, returning synthetic claims.
  This lets you test every endpoint without GCP credentials.

The real Firebase Admin SDK can replace the HTTP call below with:
    firebase_admin.auth.verify_id_token(token)
which is a one-line swap once credentials are in place.
"""

from __future__ import annotations

import time
from typing import Optional

import httpx
from fastapi import HTTPException, status

from app.config import get_settings
from app.schemas.auth import TokenPayload

settings = get_settings()

# Firebase REST token verification URL
_FIREBASE_VERIFY_URL = (
    "https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={api_key}"
)


# ── Dev mock verifier ─────────────────────────────────────────────────────────

def _mock_verify(raw_token: str) -> TokenPayload:
    """In dev, treat the token string itself as the auth_id / sub claim.

    Allows any Bearer value → creates/retrieves a user with that ID.
    """
    return TokenPayload(
        sub=raw_token,
        email=f"{raw_token[:8]}@dev.local",
        name="Dev User",
        picture=None,
    )


# ── Firebase verifier ─────────────────────────────────────────────────────────

async def _firebase_verify(id_token: str) -> TokenPayload:
    """Verify a Firebase ID token via the REST API.

    In production, swap this for firebase_admin.auth.verify_id_token(id_token)
    after initialising the Admin SDK with a service account.
    """
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                "https://www.googleapis.com/identitytoolkit/v3/relyingparty/getAccountInfo",
                params={"key": "dummy-api-key"},  # replace with real API key
                json={"idToken": id_token},
            )
        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Firebase token verification failed.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        data = resp.json()
        user = data.get("users", [{}])[0]
        return TokenPayload(
            sub=user.get("localId", ""),
            email=user.get("email"),
            name=user.get("displayName"),
            picture=user.get("photoUrl"),
        )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Auth service unavailable: {exc}",
        ) from exc


# ── Public API ────────────────────────────────────────────────────────────────

async def verify_token(raw_token: str) -> TokenPayload:
    """Verify a raw bearer token, returning decoded claims.

    Uses the mock verifier in dev, Firebase verifier in prod.
    """
    if not settings.firebase_enabled:
        return _mock_verify(raw_token)
    return await _firebase_verify(raw_token)
