"""Dashboard page and live statistics API."""
from flask import Blueprint, jsonify, render_template

from backend.database import get_db
from backend.services.scan_service import dashboard_stats

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def index():
    """Server-rendered dashboard; the page polls the JSON endpoint to stay live."""
    return render_template("dashboard.html", stats=dashboard_stats(get_db()),
                           active_page="dashboard")


@dashboard_bp.route("/api/dashboard/stats")
def api_stats():
    response = jsonify(dashboard_stats(get_db()))
    response.headers["Cache-Control"] = "no-store"
    return response
