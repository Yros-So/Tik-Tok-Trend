from __future__ import annotations

import base64
import hashlib
from urllib.parse import parse_qs, urlparse

import pytest

from app import tiktok
from app.storage import Storage
from app.web import create_app

PROFILE = {
    "open_id": "open-123",
    "union_id": "union-123",
    "avatar_url": "https://cdn.example.test/avatar.jpg",
    "display_name": "Test Creator",
    "username": "testcreator",
    "profile_deep_link": "https://www.tiktok.com/@testcreator",
    "is_verified": True,
    "bio_description": "Creating short videos.",
    "follower_count": 125000,
    "following_count": 42,
    "likes_count": 2500000,
    "video_count": 37,
}

VIDEOS = [
    {
        "id": "vid-1",
        "title": "First video",
        "video_description": "Description 1",
        "duration": 15,
        "share_url": "https://www.tiktok.com/@testcreator/video/1",
        "cover_image_url": "https://cdn.example.test/cover1.jpg",
        "create_time": 1764288000,
        "like_count": 1000,
        "comment_count": 50,
        "share_count": 25,
        "view_count": 10000,
    },
    {
        "id": "vid-2",
        "title": "Second video",
        "duration": 30,
        "share_url": "https://www.tiktok.com/@testcreator/video/2",
        "cover_image_url": "https://cdn.example.test/cover2.jpg",
        "create_time": 1764374400,
        "like_count": 200,
        "comment_count": 10,
        "share_count": 5,
        "view_count": 4000,
    },
]


@pytest.fixture
def configured_env(monkeypatch, tmp_path):
    monkeypatch.setenv("TIKTOK_CLIENT_KEY", "test-client-key")
    monkeypatch.setenv("TIKTOK_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("TIKTOK_REDIRECT_URI", "https://app.example.test/callback")
    monkeypatch.setenv("FLASK_SECRET_KEY", "test-flask-secret")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "app.db"))
    monkeypatch.setenv("LEGAL_ENTITY", "TokTrends")
    monkeypatch.setenv("LEGAL_CONTACT_EMAIL", "privacy@example.test")
    monkeypatch.setenv("COOKIE_SECURE", "0")
    return tmp_path


@pytest.fixture
def app(configured_env):
    return create_app({"TESTING": True})


@pytest.fixture
def client(app):
    return app.test_client()


# --------------------------------------------------------------------- PKCE/URL
def test_pkce_pair_matches_s256_challenge():
    verifier, challenge = tiktok.generate_pkce_pair()
    assert 43 <= len(verifier) <= 128
    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert challenge == expected


def test_build_authorize_url_contains_expected_params():
    config = tiktok.TikTokConfig("key", "secret", "https://app.example.test/callback")
    url = tiktok.build_authorize_url(
        config, state="state-123", code_challenge="challenge-123"
    )
    parsed = urlparse(url)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == tiktok.AUTHORIZE_URL
    query = parse_qs(parsed.query)
    assert query["client_key"] == ["key"]
    assert query["scope"] == [",".join(tiktok.SCOPES)]
    assert query["response_type"] == ["code"]
    assert query["redirect_uri"] == ["https://app.example.test/callback"]
    assert query["state"] == ["state-123"]
    assert query["code_challenge"] == ["challenge-123"]
    assert query["code_challenge_method"] == ["S256"]


# ------------------------------------------------------------------ public pages
def test_public_pages(client):
    home = client.get("/")
    assert home.status_code == 200
    assert b"Connect with TikTok" in home.data
    assert b"user.info.stats" in home.data
    assert home.headers["Content-Security-Policy"].startswith("default-src 'self'")

    terms = client.get("/terms")
    assert terms.status_code == 200
    assert b"Terms of Service" in terms.data
    assert b"privacy@example.test" in terms.data

    privacy = client.get("/privacy")
    assert privacy.status_code == 200
    assert b"Privacy Policy" in privacy.data
    assert b"open_id" in privacy.data

    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.get_json() == {"status": "ok"}


def test_home_warns_when_credentials_are_missing(client, monkeypatch):
    monkeypatch.delenv("TIKTOK_CLIENT_SECRET", raising=False)
    response = client.get("/")
    assert response.status_code == 200
    assert b"credentials are not configured" in response.data

    connect = client.get("/connect")
    assert connect.status_code == 503
    assert b"TIKTOK_CLIENT_SECRET" in connect.data


def test_connect_redirects_to_tiktok_with_pkce_state(client):
    response = client.get("/connect")
    assert response.status_code == 302
    location = response.headers["Location"]
    parsed = urlparse(location)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == tiktok.AUTHORIZE_URL
    query = parse_qs(parsed.query)
    assert query["client_key"] == ["test-client-key"]
    assert query["scope"] == [",".join(tiktok.SCOPES)]
    assert query["redirect_uri"] == ["https://app.example.test/callback"]
    assert query["code_challenge_method"] == ["S256"]

    state = query["state"][0]
    challenge = query["code_challenge"][0]
    with client.session_transaction() as sess:
        assert sess["oauth_state"] == state
        verifier = sess["code_verifier"]

    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert challenge == expected


# -------------------------------------------------------------------- OAuth flow
def _complete_connect(client, monkeypatch):
    connect = client.get("/connect")
    state = parse_qs(urlparse(connect.headers["Location"]).query)["state"][0]
    with client.session_transaction() as sess:
        verifier = sess["code_verifier"]

    def fake_exchange(config, *, code, code_verifier):
        assert code == "auth-code"
        assert code_verifier == verifier
        return {
            "access_token": "access-token-1",
            "refresh_token": "refresh-token-1",
            "expires_in": 86400,
            "refresh_expires_in": 31536000,
            "open_id": "open-123",
            "scope": ",".join(tiktok.SCOPES),
            "token_type": "Bearer",
        }

    monkeypatch.setattr(tiktok, "exchange_code", fake_exchange)
    return client.get(f"/callback?code=auth-code&state={state}")


def test_callback_rejects_invalid_state(client):
    response = client.get("/callback?code=auth-code&state=wrong")
    assert response.status_code == 400
    assert b"Invalid OAuth state" in response.data


def test_full_connect_dashboard_and_snapshot_flow(client, monkeypatch, app):
    callback = _complete_connect(client, monkeypatch)
    assert callback.status_code == 302
    assert callback.headers["Location"].endswith("/dashboard")

    storage: Storage = app.extensions["storage"]
    tokens = storage.get_tokens("open-123")
    assert tokens is not None
    assert tokens["access_token"] == "access-token-1"
    assert tokens["refresh_token"] == "refresh-token-1"

    seen_tokens: list[str] = []

    def fake_user_info(access_token):
        seen_tokens.append(access_token)
        return dict(PROFILE)

    def fake_videos(access_token):
        seen_tokens.append(access_token)
        return [dict(video) for video in VIDEOS]

    monkeypatch.setattr(tiktok, "fetch_user_info", fake_user_info)
    monkeypatch.setattr(tiktok, "fetch_videos", fake_videos)

    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert b"Test Creator" in dashboard.data
    assert b"@testcreator" in dashboard.data
    assert b"First video" in dashboard.data
    assert b"Refresh snapshot" in dashboard.data
    assert b"125.0K" in dashboard.data or b"125K" in dashboard.data
    assert seen_tokens == ["access-token-1", "access-token-1"]

    profile, videos = storage.get_latest_snapshot("open-123")
    assert profile is not None
    assert profile["follower_count"] == 125000
    assert len(videos) == 2
    assert videos[0]["video_id"] == "vid-1"  # sorted by views descending
    assert len(storage.list_creator_snapshots("open-123")) == 1

    with client.session_transaction() as sess:
        csrf_token = sess["csrf_token"]

    refreshed = client.post("/snapshot", data={"csrf_token": csrf_token})
    assert refreshed.status_code == 302
    assert refreshed.headers["Location"].endswith("/dashboard")

    second = client.get("/dashboard")
    assert second.status_code == 200
    # Two snapshots stored even when triggered within the same second: videos
    # must stay attached to their own snapshot.
    history = storage.list_creator_snapshots("open-123")
    assert len(history) == 2
    latest_profile, latest_videos = storage.get_latest_snapshot("open-123")
    assert latest_profile is not None
    assert len(latest_videos) == 2


def test_snapshot_post_rejects_bad_csrf(client, monkeypatch):
    _complete_connect(client, monkeypatch)
    response = client.post("/snapshot", data={"csrf_token": "nope"})
    assert response.status_code == 400
    assert b"Invalid request" in response.data


def test_expired_access_token_is_refreshed(client, monkeypatch, app):
    _complete_connect(client, monkeypatch)
    storage: Storage = app.extensions["storage"]
    storage.save_tokens(
        "open-123",
        {
            "access_token": "old-token",
            "refresh_token": "refresh-token-1",
            "expires_in": -10,
            "open_id": "open-123",
        },
        now=1,
    )

    refresh_calls: list[str] = []

    def fake_refresh(config, refresh_token):
        refresh_calls.append(refresh_token)
        return {
            "access_token": "fresh-token",
            "refresh_token": "refresh-token-2",
            "expires_in": 86400,
            "open_id": "open-123",
        }

    monkeypatch.setattr(tiktok, "refresh_access_token", fake_refresh)
    monkeypatch.setattr(tiktok, "fetch_user_info", lambda token: dict(PROFILE))
    monkeypatch.setattr(tiktok, "fetch_videos", lambda token: [dict(VIDEOS[0])])

    response = client.get("/dashboard")
    assert response.status_code == 200
    assert refresh_calls == ["refresh-token-1"]
    tokens = storage.get_tokens("open-123")
    assert tokens is not None
    assert tokens["access_token"] == "fresh-token"
    assert tokens["refresh_token"] == "refresh-token-2"


def test_dashboard_requires_login(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")


def test_logout_clears_session(client, monkeypatch):
    _complete_connect(client, monkeypatch)
    response = client.get("/logout")
    assert response.status_code == 302
    with client.session_transaction() as sess:
        assert "open_id" not in sess


# ----------------------------------------------------------------------- storage
def test_storage_snapshot_history_isolated_per_creator(tmp_path):
    storage = Storage(tmp_path / "nested" / "db.sqlite")
    storage.init_schema()
    storage.save_snapshot("a", PROFILE, VIDEOS, captured_at="2026-12-28T10:00:00Z")
    storage.save_snapshot("b", PROFILE, VIDEOS[:1], captured_at="2026-12-28T11:00:00Z")
    storage.save_snapshot(
        "a", {**PROFILE, "follower_count": 130000}, VIDEOS[:1],
        captured_at="2026-12-29T10:00:00Z",
    )

    profile_a, videos_a = storage.get_latest_snapshot("a")
    assert profile_a["follower_count"] == 130000
    assert profile_a["captured_at"] == "2026-12-29T10:00:00Z"
    assert [video["video_id"] for video in videos_a] == ["vid-1"]
    assert len(storage.list_creator_snapshots("a")) == 2

    profile_b, videos_b = storage.get_latest_snapshot("b")
    assert profile_b["captured_at"] == "2026-12-28T11:00:00Z"
    assert len(videos_b) == 1
    assert len(storage.list_creator_snapshots("b")) == 1
