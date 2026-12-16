import multiprocessing
import os
from pathlib import Path
import tempfile
import threading
import unittest
import uuid

from gateway.app import create_app
from gateway.storage import Storage, digest


ACTIONS_URL = "/v1/lights/room/actions"


def crash_during_dispatch(db_path, token, request_id):
    def crash(*args, **kwargs):
        os._exit(42)

    with create_app(db_path, transport=crash).test_client() as client:
        client.post(
            ACTIONS_URL, json={"request_id": request_id, "action": "power_toggle"},
            headers={"Authorization": f"Bearer {token}"},
        )


class GatewayTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_path = Path(self.temp.name) / "gateway.sqlite3"
        self.db = Storage(self.db_path)
        self.device, self.token = self.db.issue("iPhone")
        self.other_device, self.other_token = self.db.issue("Second phone")
        self.sent = []
        self.outcome = "ir_sent"
        self.app = create_app(self.db_path, transport=self.transport)

    def transport(self, config, action, timeout):
        if action == "status":
            return "online", ""
        self.sent.append(action)
        return self.outcome, ""

    def call(self, method, url, token=None, **kwargs):
        headers = {} if token is None else {"Authorization": f"Bearer {token}"}
        with self.app.test_client() as client:
            return client.open(url, method=method, headers=headers, **kwargs)

    def send(self, request_id, action="power_toggle", token=None):
        return self.call(
            "POST", ACTIONS_URL, token or self.token,
            json={"request_id": request_id, "action": action},
        )

    def test_authorization_revocation_and_cache_control(self):
        self.assertEqual(self.call("GET", "/v1/status").status_code, 401)
        self.assertEqual(self.call("GET", "/v1/status", "f" * 64).status_code, 401)
        response = self.call("GET", "/v1/status", self.token)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["controller_online"])
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        with self.db.connect() as db:
            row = db.execute("SELECT token_hash FROM devices WHERE id = ?", (self.device,)).fetchone()
            self.assertEqual(row["token_hash"], digest(self.token))
        self.assertTrue(self.db.revoke(self.device))
        self.assertEqual(self.call("GET", "/v1/status", self.token).status_code, 401)
        self.assertEqual(self.call("GET", "/v1/status", self.other_token).status_code, 200)

    def test_canonical_request_id_same_action_and_isolated_receipts(self):
        request_id = str(uuid.uuid4()).upper()
        first = self.send(request_id)
        duplicate = self.send(request_id.lower())
        self.assertEqual(first.json["request_id"], request_id)
        self.assertEqual(duplicate.json["request_id"], request_id.lower())
        self.assertEqual(first.json["status"], "ir_sent")
        self.assertEqual(duplicate.json["status"], "ir_sent")
        self.assertEqual(self.send(request_id, "night_light").status_code, 409)
        self.assertEqual(self.sent, ["power_toggle"])
        receipt_url = f"{ACTIONS_URL}/{request_id}"
        self.assertEqual(self.call("GET", receipt_url, self.token).json["request_id"], request_id)
        self.assertEqual(self.call("GET", receipt_url, self.other_token).status_code, 404)
        self.assertTrue(all(len(token) == 64 for token in (self.token, self.other_token)))

    def test_invalid_action_and_invalid_uuid(self):
        self.assertEqual(self.send(str(uuid.uuid4()), "unsupported").status_code, 400)
        self.assertEqual(self.send(str(uuid.uuid4()), []).status_code, 400)
        self.assertEqual(self.send("invalid").status_code, 400)
        self.assertEqual(self.sent, [])

    def test_busy_and_pending_do_not_dispatch_twice(self):
        entered, resume = threading.Event(), threading.Event()
        results = []

        def blocked_transport(config, action, timeout):
            self.sent.append(action)
            entered.set()
            if not resume.wait(3):
                raise TimeoutError("test did not release the controller")
            return "ir_sent", ""

        self.app = create_app(self.db_path, transport=blocked_transport)
        first_id, second_id = str(uuid.uuid4()), str(uuid.uuid4())
        worker = threading.Thread(target=lambda: results.append(self.send(first_id)), daemon=True)
        worker.start()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.send(first_id).status_code, 202)
            self.assertEqual(self.send(second_id, "night_light").status_code, 409)
            response = self.call("GET", f"{ACTIONS_URL}/{first_id}", self.token)
            self.assertEqual(response.json["status"], "pending")
        finally:
            resume.set()
            worker.join(4)
        self.assertEqual(results[0].json["status"], "ir_sent")
        self.assertEqual(self.send(second_id, "night_light").status_code, 409)
        self.assertEqual(self.sent, ["power_toggle"])

    def test_timeout_and_offline_are_terminal_for_original_id(self):
        for outcome, http_code in (("unknown", 200), ("offline", 503)):
            request_id = str(uuid.uuid4())
            self.outcome = outcome
            self.assertEqual(self.send(request_id).status_code, http_code)
            self.outcome = "ir_sent"
            self.assertEqual(self.send(request_id).json["status"], outcome)
        self.assertEqual(self.sent, ["power_toggle", "power_toggle"])

    def test_restart_after_dispatch_crash_recovers_receipt_without_resending(self):
        request_id = str(uuid.uuid4())
        process = multiprocessing.get_context("fork").Process(
            target=crash_during_dispatch, args=(self.db_path, self.token, request_id)
        )
        process.start()
        try:
            process.join(5)
            self.assertEqual(process.exitcode, 42)
        finally:
            if process.is_alive():
                process.kill()
                process.join()
        self.app = create_app(self.db_path, transport=self.transport)
        self.assertEqual(self.send(request_id).json["status"], "unknown")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.send(str(uuid.uuid4())).json["status"], "ir_sent")
