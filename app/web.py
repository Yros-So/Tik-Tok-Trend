"""Flask application: TikTok Login Kit + Display API dashboard."""
from __future__ import annotations

import logging
import os
import secrets
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from dotenv import load_dotenv
from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for

from . import tiktok
from .storage import Storage

load_dotenv()
logger = logging.getLogger(__name__)


class _SessionExpired(Exception):
    """Raised when the stored TikTok tokens can no longer be refreshed."""


def _human_count(value: Any) -> str:
    if value is None or value == "":
        return "—"
    try:
        number = int(value)
    except (TypeError, ValueError):
        return "—"
    magnitude = abs(number)
    if magnitude >= 1_000_000_000:
        text = f"{number / 1_000_000_000:.1f}B"
    elif magnitude >= 1_000_000:
        text = f"{number / 1_000_000:.1f}M"
    elif magnitude >= 1_000:
        text = f"{number / 1_000:.1f}K"
    else:
        return f"{number:,}"
    return text.replace(".0B", "B").replace(".0M", "M").replace(".0K", "K")


def _unix_date(value: Any) -> str:
    if value is None or value == "":
        return "—"
    try:
        timestamp = int(value)
    except (TypeError, ValueError):
        return "—"
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%b %d, %Y")


def _iso_datetime(value: Any) -> str:
    if not value:
        return "—"
    return str(value).replace("T", " ").replace("Z", " UTC")


def _safe_url(value: Any) -> str:
    if not isinstance(value, str) or not value:
        return ""
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"}:
        return ""
    return value


def _engagement_rate(video: dict[str, Any]) -> str:
    views = video.get("view_count") or 0
    if not views:
        return "—"
    interactions = sum(
        video.get(key) or 0
        for key in ("like_count", "comment_count", "share_count")
    )
    return f"{interactions / views * 100:.1f}%"


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)

    secret_key = os.getenv("FLASK_SECRET_KEY", "").strip()
    if not secret_key:
        logger.warning(
            "FLASK_SECRET_KEY is not set; using an ephemeral key (development only)."
        )
        secret_key = secrets.token_hex(32)

    app.config.from_mapping(
        SECRET_KEY=secret_key,
        DATABASE_PATH=os.getenv("DATABASE_PATH", "instance/app.db"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0").lower()
        in {"1", "true", "yes"},
        LEGAL_ENTITY=os.getenv("LEGAL_ENTITY", "TokTrends").strip() or "TokTrends",
        LEGAL_CONTACT_EMAIL=os.getenv("LEGAL_CONTACT_EMAIL", "contact@example.com").strip(),
    )
    if test_config:
        app.config.update(test_config)

    storage = Storage(app.config["DATABASE_PATH"])
    storage.init_schema()
    app.extensions["storage"] = storage

    # ------------------------------------------------------------------ filters
    app.add_template_filter(_human_count, "human_count")
    app.add_template_filter(_unix_date, "unix_date")
    app.add_template_filter(_iso_datetime, "iso_datetime")
    app.add_template_filter(_safe_url, "safe_url")
    app.add_template_filter(_engagement_rate, "engagement_rate")

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        return {
            "legal_entity": app.config["LEGAL_ENTITY"],
            "legal_contact_email": app.config["LEGAL_CONTACT_EMAIL"],
            "current_year": datetime.now(timezone.utc).year,
            "logged_in": bool(session.get("open_id")),
        }

    @app.after_request
    def security_headers(response):  # type: ignore[no-untyped-def]
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' https: data:; "
            "style-src 'self'; base-uri 'self'; form-action 'self'; "
            "frame-ancestors 'none'",
        )
        if request.endpoint in {"dashboard", "connect", "callback"}:
            response.headers["Cache-Control"] = "no-store"
        return response

    # ------------------------------------------------------------------ helpers
    def get_storage() -> Storage:
        return app.extensions["storage"]

    def get_tiktok_config() -> tiktok.TikTokConfig:
        return tiktok.TikTokConfig.from_env().validate()

    def render_error(title: str, message: str, status: int = 400):
        return (
            render_template(
                "error.html", error_title=title, error_message=message
            ),
            status,
        )

    def valid_access_token(
        open_id: str, config: tiktok.TikTokConfig, *, force_refresh: bool = False
    ) -> str:
        store = get_storage()
        tokens = store.get_tokens(open_id)
        if tokens is None:
            raise _SessionExpired()

        now = int(time.time())
        if not force_refresh and tokens["expires_at"] > now + 60:
            return str(tokens["access_token"])

        if not tokens.get("refresh_token"):
            raise _SessionExpired()

        refreshed = tiktok.refresh_access_token(config, tokens["refresh_token"])
        if not refreshed.get("refresh_token"):
            refreshed["refresh_token"] = tokens["refresh_token"]
        store.save_tokens(open_id, refreshed)
        return str(refreshed["access_token"])

    # ------------------------------------------------------------------- routes
    @app.get("/")
    def index():
        configured = True
        try:
            get_tiktok_config()
        except tiktok.TikTokError:
            configured = False
        return render_template("index.html", configured=configured)

    @app.get("/connect")
    def connect():
        try:
            config = get_tiktok_config()
        except tiktok.TikTokError as exc:
            return render_error(
                "TikTok configuration required",
                str(exc),
                503,
            )

        verifier, challenge = tiktok.generate_pkce_pair()
        state = secrets.token_urlsafe(32)
        session["oauth_state"] = state
        session["code_verifier"] = verifier
        return redirect(
            tiktok.build_authorize_url(
                config, state=state, code_challenge=challenge
            )
        )

    @app.get("/callback")
    def callback():
        if request.args.get("error"):
            description = request.args.get("error_description") or request.args.get(
                "error"
            )
            return render_error(
                "TikTok authorization declined",
                f"TikTok returned an error: {description}",
                400,
            )

        state = request.args.get("state", "")
        expected_state = session.pop("oauth_state", None)
        verifier = session.pop("code_verifier", None)
        if (
            not expected_state
            or not verifier
            or not state
            or not secrets.compare_digest(state, expected_state)
        ):
            return render_error(
                "Invalid OAuth state",
                "The authorization response could not be verified. Please start again from the home page.",
                400,
            )

        code = request.args.get("code", "")
        if not code:
            return render_error(
                "Missing authorization code",
                "TikTok did not return an authorization code.",
                400,
            )

        try:
            config = get_tiktok_config()
            token_data = tiktok.exchange_code(
                config, code=code, code_verifier=verifier
            )
        except tiktok.TikTokError as exc:
            logger.warning("OAuth token exchange failed: %s", exc)
            return render_error(
                "TikTok connection failed",
                "We could not complete the TikTok authorization. Please try again.",
                502,
            )

        open_id = str(token_data.get("open_id") or "")
        if not open_id:
            return render_error(
                "TikTok connection failed",
                "TikTok did not return an account identifier.",
                502,
            )

        get_storage().save_tokens(open_id, token_data)
        session["open_id"] = open_id
        session["csrf_token"] = secrets.token_urlsafe(32)
        return redirect(url_for("dashboard"))

    @app.get("/dashboard")
    def dashboard():
        open_id = session.get("open_id")
        if not open_id:
            return redirect(url_for("index"))

        store = get_storage()
        try:
            config = get_tiktok_config()
        except tiktok.TikTokError as exc:
            return render_error("TikTok configuration required", str(exc), 503)

        try:
            access_token = valid_access_token(open_id, config)
            try:
                profile = tiktok.fetch_user_info(access_token)
                videos = tiktok.fetch_videos(access_token)
            except tiktok.TikTokError as exc:
                if exc.status_code != 401:
                    raise
                access_token = valid_access_token(open_id, config, force_refresh=True)
                profile = tiktok.fetch_user_info(access_token)
                videos = tiktok.fetch_videos(access_token)
        except _SessionExpired:
            session.pop("open_id", None)
            return render_error(
                "Session expired",
                "Your TikTok session has expired. Please connect your account again.",
                401,
            )
        except tiktok.TikTokError as exc:
            logger.warning("TikTok API error on dashboard: %s", exc)
            return render_error(
                "TikTok API error",
                "We could not load your TikTok data right now. Please try again in a moment.",
                502,
            )

        captured_at = store.save_snapshot(open_id, profile, videos)
        latest_profile, latest_videos = store.get_latest_snapshot(open_id)
        history = store.list_creator_snapshots(open_id, limit=10)
        csrf_token = session.get("csrf_token") or secrets.token_urlsafe(32)
        session["csrf_token"] = csrf_token

        return render_template(
            "dashboard.html",
            profile=latest_profile or profile,
            videos=latest_videos,
            history=history,
            captured_at=captured_at,
            csrf_token=csrf_token,
        )

    @app.post("/snapshot")
    def refresh_snapshot():
        if not session.get("open_id"):
            return redirect(url_for("index"))
        expected = session.get("csrf_token", "")
        sent = request.form.get("csrf_token", "")
        if not expected or not sent or not secrets.compare_digest(sent, expected):
            return render_error(
                "Invalid request",
                "The refresh form could not be verified. Please reload the dashboard.",
                400,
            )
        return redirect(url_for("dashboard"))

    @app.route("/logout", methods=["GET", "POST"])
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.get("/terms")
    def terms():
        return render_template("terms.html")

    @app.get("/privacy")
    def privacy():
        return render_template("privacy.html")

    @app.get("/healthz")
    def healthz():
        return jsonify({"status": "ok"})

    @app.errorhandler(404)
    def not_found(_error):
        return render_error(
            "Page not found", "The page you requested does not exist.", 404
        )

    @app.errorhandler(500)
    def server_error(_error):
        logger.exception("Unhandled server error")
        return render_error(
            "Server error", "Something went wrong on our side. Please try again.", 500
        )

    return app
