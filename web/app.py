import os

from flask import Flask, g, redirect, render_template, url_for

import auth
import db
import devices
import service_requests


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev")

    app.teardown_appcontext(db.close_db)
    app.register_blueprint(auth.bp)
    app.register_blueprint(devices.bp)
    app.register_blueprint(service_requests.bp)

    @app.template_filter("label")
    def label(value):
        return str(value).replace("_", " ").capitalize()

    @app.context_processor
    def nav_counts():
        if g.get("user") and g.user["role"] == "admin":
            row = db.query("SELECT count(*) AS n FROM requests WHERE status = 'open'", one=True)
            return {"open_requests": row["n"]}
        return {}

    @app.route("/")
    @auth.login_required
    def index():
        return redirect(url_for("devices.list_devices"))

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("error.html", code=403,
                               message="You don't have access to this page."), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404,
                               message="This page doesn't exist."), 404

    return app


app = create_app()
