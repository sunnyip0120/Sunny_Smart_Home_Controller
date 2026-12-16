"""Authenticated HTTP API for the Sunny Smart Home Raspberry Pi gateway."""

import logging
import os
from pathlib import Path
import uuid

from flask import Flask, g, jsonify, request

from gateway.storage import DEFAULT_DB, Storage, now
from lan.controller import ACTIONS, request_result


DEFAULT_CONTROLLER = Path("/controller/client.json")
OUTCOME = {"ir_sent": "ir_sent", "busy": "busy", "offline": "offline", "unauthorized": "offline"}
POST_HTTP_STATUS = {"pending": 202, "busy": 409, "offline": 503}


def request_id(value):
    if not isinstance(value, str) or len(value) != 36:
        return None
    try:
        normalized = str(uuid.UUID(value))
    except ValueError:
        return None
    return normalized if normalized == value.lower() else None


def create_app(db_path=None, controller_config=None, transport=request_result):
    app = Flask(__name__)
    app.config.update(
        MAX_CONTENT_LENGTH=2048,
        TRUSTED_HOSTS=["smarthome.sunnyipcloud.com", "localhost", "127.0.0.1"],
    )
    app.logger.setLevel(logging.INFO)
    db = Storage(db_path or os.environ.get("SUNNY_GATEWAY_DB", DEFAULT_DB))
    db.recover_interrupted()
    config = Path(controller_config or os.environ.get("SUNNY_IR_CONFIG", DEFAULT_CONTROLLER))

    def unauthorized():
        return jsonify(ok=False, error="unauthorized"), 401, {"WWW-Authenticate": "Bearer"}

    @app.before_request
    def authorize():
        auth = request.authorization
        g.device = db.authorize(auth.token or "") if auth and auth.type == "bearer" else None
        if not g.device:
            return unauthorized()

    @app.after_request
    def prevent_caching(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/v1/status")
    def status():
        try:
            outcome, _ = transport(config, "status", timeout=2)
        except (OSError, ValueError, KeyError, TypeError):
            app.logger.error("Unable to read the ESP32 connection settings")
            outcome = "offline"
        return jsonify(ok=True, controller_online=outcome == "online", checked_at=now())

    def receipt(supplied_id, row):
        return jsonify(
            request_id=supplied_id, action=row["action"], status=row["status"],
            updated_at=row["updated_at"],
        )

    @app.post("/v1/lights/room/actions")
    def send():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(ok=False, error="invalid_json"), 400
        supplied_id = data.get("request_id")
        key = request_id(supplied_id)
        action = data.get("action")
        if not key or not isinstance(action, str) or action not in ACTIONS:
            return jsonify(ok=False, error="invalid_request_id_or_action"), 400

        def dispatch():
            try:
                outcome, _ = transport(config, action, timeout=3)
            except Exception:
                # Once a dispatch starts there is no safe basis for resending it.
                app.logger.exception("Controller request %s failed", key)
                outcome = "unknown"
            result = OUTCOME.get(outcome, "unknown")
            app.logger.info("IR action=%s request_id=%s status=%s", action, key, result)
            return result

        row = db.submit(g.device, key, action, dispatch)
        if row is None:
            return unauthorized()
        if row["action"] != action:
            return jsonify(ok=False, error="request_id_conflict"), 409
        return receipt(supplied_id, row), POST_HTTP_STATUS.get(row["status"], 200)

    @app.get("/v1/lights/room/actions/<supplied_id>")
    def read_receipt(supplied_id):
        key = request_id(supplied_id)
        if not key:
            return jsonify(ok=False, error="invalid_request_id"), 400
        row = db.lookup(g.device, key)
        if row is None:
            return jsonify(ok=False, error="receipt_not_found"), 404
        return receipt(supplied_id, row)

    return app
