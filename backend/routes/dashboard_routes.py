"""Dashboard page and live statistics API."""
from flask import Blueprint, current_app, jsonify, render_template

from backend.database import get_db
from backend.services.scan_service import dashboard_stats

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def index():
    """Server-rendered dashboard; the page polls the JSON endpoint to stay live."""
    stats = dashboard_stats(get_db(), stale_hours=current_app.config["STALE_AFTER_HOURS"])
    return render_template(
        "dashboard.html",
        stats=stats,
        stale_hours=current_app.config["STALE_AFTER_HOURS"],
        active_page="dashboard",
    )


@dashboard_bp.route("/api/dashboard/stats")
def api_stats():
    stats = dashboard_stats(get_db(), stale_hours=current_app.config["STALE_AFTER_HOURS"])
    response = jsonify(stats)
    response.headers["Cache-Control"] = "no-store"
    return response
