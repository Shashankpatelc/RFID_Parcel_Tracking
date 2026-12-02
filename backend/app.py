"""Application factory, error pages and CLI commands.

Usage (from the repository root):

    flask --app backend.app seed-demo                          # load demo data
    flask --app backend.app run --host 0.0.0.0 --port 5000     # dev server
"""
import click
from flask import Flask, current_app, jsonify, render_template, request

from backend import utils
from backend.config import FRONTEND_DIR, Config
from backend.database import connect, init_app as register_db_hooks, init_db
from backend.rfid_handler import format_uid
from backend.routes.dashboard_routes import dashboard_bp
from backend.routes.parcel_routes import parcel_bp
from backend.routes.scan_routes import scan_bp
from backend.seed_demo import seed_demo
from backend.services.parcel_service import STATUSES, STATUS_LABELS


def create_app(config_overrides=None):
    app = Flask(
        __name__,
        template_folder=str(FRONTEND_DIR / "templates"),
        static_folder=str(FRONTEND_DIR / "static"),
    )
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    init_db(app.config["DATABASE"])
    register_db_hooks(app)

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(parcel_bp)
    app.register_blueprint(scan_bp)

    app.template_filter("format_dt")(utils.format_display)
    app.template_filter("time_ago")(utils.time_ago)
    app.template_filter("format_uid")(format_uid)

    @app.context_processor
    def inject_status_helpers():
        return {
            "statuses": [{"value": status, "label": STATUS_LABELS[status]} for status in STATUSES],
            "status_labels": STATUS_LABELS,
        }

    @app.errorhandler(404)
    def not_found(_error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "not_found", "message": "Resource not found."}), 404
        return render_template("error.html", code=404,
                               message="That page or parcel does not exist."), 404

    @app.errorhandler(400)
    def bad_request(_error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "bad_request",
                            "message": "The request could not be processed."}), 400
        return render_template("error.html", code=400,
                               message="The request could not be processed."), 400

    @app.errorhandler(413)
    def payload_too_large(_error):
        return jsonify({"error": "payload_too_large",
                        "message": "Request body exceeds 1 MB."}), 413

    @app.errorhandler(500)
    def server_error(_error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "server_error", "message": "Internal server error."}), 500
        return render_template("error.html", code=500,
                               message="Something went wrong on our side."), 500

    @app.cli.command("seed-demo")
    def seed_demo_command():
        """Load realistic demo parcels, scans and checkpoints."""
        conn = connect(current_app.config["DATABASE"])
        try:
            summary = seed_demo(conn)
        finally:
            conn.close()
        click.echo(
            "Demo data ready: {parcels_created} new parcels, {parcels_refreshed} refreshed, "
            "{scans_recorded} scans recorded.".format(**summary)
        )

    return app


# Module-level app so `flask --app backend.app ...` and WSGI servers work.
app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
