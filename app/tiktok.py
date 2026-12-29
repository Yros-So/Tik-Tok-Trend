"""Minimal TikTok Login Kit v2 + Display API v2 client.

References:
- Login Kit for Web: https://developers.tiktok.com/doc/login-kit-web
- Display API (user info): https://developers.tiktok.com/doc/display-api-get-user-info
- Display API (video list): https://developers.tiktok.com/doc/display-api-get-user-videos
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import requests

AUTHORIZE_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
USER_INFO_URL = "https://open.tiktokapis.com/v2/user/info/"
VIDEO_LIST_URL = "https://open.tiktokapis.com/v2/video/list/"

SCOPES = (
    "user.info.basic",
    "user.info.profile",
    "user.info.stats",
    "video.list",
)

USER_FIELDS = (
    "open_id",
    "union_id",
    "avatar_url",
    "display_name",
    "username",
    "profile_deep_link",
    "is_verified",
    "bio_description",
    "follower_count",
    "following_count",
    "likes_count",
    "video_count",
)

VIDEO_FIELDS = (
    "id",
    "title",
    "video_description",
    "duration",
    "height",
    "width",
    "share_url",
    "embed_html",
    "embed_link",
    "create_time",
    "cover_image_url",
    "like_count",
    "comment_count",
    "share_count",
    "view_count",
)

DEFAULT_TIMEOUT = 20
VIDEOS_PER_PAGE = 20


class TikTokError(RuntimeError):
    """Raised when the TikTok API or its configuration fails."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        payload: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class TikTokConfigError(TikTokError):
    """Raised when required environment variables are missing."""


@dataclass(frozen=True)
class TikTokConfig:
    client_key: str
    client_secret: str
    redirect_uri: str

    @classmethod
    def from_env(cls) -> "TikTokConfig":
        return cls(
            client_key=os.getenv("TIKTOK_CLIENT_KEY", "").strip(),
            client_secret=os.getenv("TIKTOK_CLIENT_SECRET", "").strip(),
            redirect_uri=os.getenv("TIKTOK_REDIRECT_URI", "").strip(),
        )

    def validate(self) -> "TikTokConfig":
        missing = [
            name
            for name, value in {
                "TIKTOK_CLIENT_KEY": self.client_key,
                "TIKTOK_CLIENT_SECRET": self.client_secret,
                "TIKTOK_REDIRECT_URI": self.redirect_uri,
            }.items()
            if not value
        ]
        if missing:
            raise TikTokConfigError(
                "TikTok configuration is incomplete: missing " + ", ".join(missing)
            )
        if not self.redirect_uri.startswith(("https://", "http://")):
            raise TikTokConfigError(
                "TIKTOK_REDIRECT_URI must be an absolute http(s) URL"
            )
        return self


def generate_pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) using S256."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_authorize_url(
    config: TikTokConfig,
    *,
    state: str,
    code_challenge: str,
    scopes: tuple[str, ...] = SCOPES,
) -> str:
    params = {
        "client_key": config.client_key,
        "scope": ",".join(scopes),
        "response_type": "code",
        "redirect_uri": config.redirect_uri,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def _token_request(data: dict[str, str], *, action: str) -> dict[str, Any]:
    try:
        response = requests.post(
            TOKEN_URL,
            data=data,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Cache-Control": "no-cache",
            },
            timeout=DEFAULT_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise TikTokError(f"TikTok token endpoint unreachable: {exc}") from exc

    try:
        payload = response.json()
    except ValueError:
        payload = {}

    if response.status_code >= 400 or not payload.get("access_token"):
        detail = (
            payload.get("error_description")
            or payload.get("error")
            or f"HTTP {response.status_code}"
        )
        raise TikTokError(
            f"{action} failed: {detail}",
            status_code=response.status_code,
            payload=payload,
        )
    return payload


def exchange_code(
    config: TikTokConfig, *, code: str, code_verifier: str
) -> dict[str, Any]:
    return _token_request(
        {
            "client_key": config.client_key,
            "client_secret": config.client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": config.redirect_uri,
            "code_verifier": code_verifier,
        },
        action="Authorization code exchange",
    )


def refresh_access_token(
    config: TikTokConfig, refresh_token: str
) -> dict[str, Any]:
    return _token_request(
        {
            "client_key": config.client_key,
            "client_secret": config.client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        action="Token refresh",
    )


def _error_fields(payload: Any) -> tuple[str, str]:
    if not isinstance(payload, dict):
        return "", ""
    error = payload.get("error")
    if isinstance(error, dict):
        return str(error.get("code") or ""), str(error.get("message") or "")
    if isinstance(error, str):
        return error, str(payload.get("error_description") or "")
    return "", ""


def _api_request(
    method: str,
    url: str,
    *,
    access_token: str,
    params: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        response = requests.request(
            method,
            url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            params=params,
            json=json_body,
            timeout=DEFAULT_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise TikTokError(f"TikTok API unreachable: {exc}") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise TikTokError(
            f"TikTok API returned an invalid response (HTTP {response.status_code})",
            status_code=response.status_code,
        ) from exc

    code, message = _error_fields(payload)
    if response.status_code >= 400 or (code and code.lower() != "ok"):
        raise TikTokError(
            f"TikTok API error: {message or code or f'HTTP {response.status_code}'}",
            status_code=response.status_code,
            payload=payload,
        )
    if not isinstance(payload, dict):
        raise TikTokError("TikTok API returned an unexpected payload")
    return payload


def fetch_user_info(access_token: str) -> dict[str, Any]:
    payload = _api_request(
        "GET",
        USER_INFO_URL,
        access_token=access_token,
        params={"fields": ",".join(USER_FIELDS)},
    )
    data = payload.get("data")
    user = data.get("user") if isinstance(data, dict) else None
    if not isinstance(user, dict):
        raise TikTokError("TikTok user info response is missing data.user")
    return user


def fetch_videos(access_token: str, *, max_pages: int = 5) -> list[dict[str, Any]]:
    videos: list[dict[str, Any]] = []
    cursor: str | None = None

    for _ in range(max_pages):
        body: dict[str, Any] = {"max_count": VIDEOS_PER_PAGE}
        if cursor:
            body["cursor"] = cursor

        payload = _api_request(
            "POST",
            VIDEO_LIST_URL,
            access_token=access_token,
            params={"fields": ",".join(VIDEO_FIELDS)},
            json_body=body,
        )
        data = payload.get("data")
        if not isinstance(data, dict):
            raise TikTokError("TikTok video list response is missing data")

        page = data.get("videos") or []
        if isinstance(page, list):
            videos.extend(video for video in page if isinstance(video, dict))

        if not data.get("has_more"):
            break
        next_cursor = data.get("cursor")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor

    return videos
