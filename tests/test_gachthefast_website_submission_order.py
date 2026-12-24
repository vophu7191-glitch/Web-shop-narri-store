import ast
import pathlib
import re
import unittest
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace


class FakeUpdateResult:
    def __init__(self, modified_count):
        self.modified_count = modified_count


class FakeTopups:
    def __init__(self):
        self.document = None
        self.calls = []

    def insert_one(self, document):
        self.document = dict(document)
        self.calls.append("insert")
        return SimpleNamespace(inserted_id=document["_id"])

    def update_one(self, query, update):
        self.calls.append("update")
        if not self.document or self.document.get("_id") != query.get("_id"):
            return FakeUpdateResult(0)
        if self.document.get("status") != query.get("status"):
            return FakeUpdateResult(0)
        self.document.update(update.get("$set", {}))
        return FakeUpdateResult(1)


def _load_charge_card():
    source_path = pathlib.Path(__file__).resolve().parents[1] / "app.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    node = next(
        item for item in tree.body
        if isinstance(item, ast.FunctionDef) and item.name == "charge_card"
    )
    node.decorator_list = []
    return node, source_path


class WebsiteCardSubmissionOrderingTests(unittest.TestCase):
    def _run_route(self, provider_result, callback_during_provider=False):
        node, source_path = _load_charge_card()
        topups = FakeTopups()
        events = []
        flashes = []
        user = {"_id": "u1", "username": "tester"}
        request = SimpleNamespace(form={
            "telco": "viettel", "code": "CARD123456", "serial": "SERIAL1234",
            "amount": "10000",
        })

        def provider_call(cfg, params):
            events.append("provider")
            self.assertIsNotNone(topups.document)
            self.assertEqual(topups.document["request_id"], params["request_id"])
            if callback_during_provider:
                topups.document["status"] = "success"
                topups.document["credited_amount"] = 7700
            return provider_result

        namespace = {
            "current_user": lambda: user,
            "get_config": lambda: {"gachthefast_enabled": True, "gachthefast_partner_id": "p1"},
            "request": request,
            "GACHTHEFAST_CARD_CATALOG": {
                "viettel": {"confirmed": True, "telco_param": "VIETTEL", "label": "Viettel"}
            },
            "_gachthefast_fee_available": lambda cfg, key, amount: (True, None),
            "re": re,
            "uuid": uuid,
            "gachthefast_sign": lambda cfg, code, serial: "signature",
            "col_card_topups": topups,
            "datetime": datetime,
            "timezone": timezone,
            "os": SimpleNamespace(environ={"GTF_CARD_ENCRYPTION_KEY": "test-key"}),
            "encrypt_gachthefast_card_credentials": lambda key, code, serial: "encrypted-test-token",
            "_gachthefast_call": provider_call,
            "classify_gachthefast_charging_response": lambda result: (
                ("unknown", None) if result is None else
                ("failed", result.get("status")) if result.get("status") == 3 else
                ("submitted", result.get("status"))
            ),
            "log_activity": lambda *args: None,
            "flash": lambda *args: flashes.append(args),
            "redirect": lambda target: ("redirect", target),
            "url_for": lambda name: f"/{name}",
        }
        module = ast.Module(body=[node], type_ignores=[])
        exec(compile(module, str(source_path), "exec"), namespace)
        namespace["charge_card"]()
        return topups, events, flashes

    def test_topup_record_exists_before_provider_call(self):
        topups, events, _ = self._run_route({"status": 99, "trans_id": "tx1"})
        self.assertEqual(events, ["provider"])
        self.assertEqual(topups.calls, ["insert", "update"])
        self.assertEqual(topups.document["status"], "pending")
        self.assertNotIn("code", topups.document)
        self.assertNotIn("serial", topups.document)
        self.assertEqual(topups.document["card_credentials_encrypted"], "encrypted-test-token")
        self.assertEqual(topups.document["trans_id"], "tx1")
        self.assertEqual(topups.document["submission_state"], "submitted")

    def test_unknown_provider_result_keeps_callback_matchable_pending_record(self):
        topups, _, flashes = self._run_route(None)
        self.assertEqual(topups.document["status"], "pending")
        self.assertNotIn("code", topups.document)
        self.assertNotIn("serial", topups.document)
        self.assertEqual(topups.document["submission_state"], "unknown")
        self.assertIn("không gửi lại thẻ", flashes[0][0])

    def test_immediate_provider_failure_marks_failed(self):
        topups, _, _ = self._run_route({"status": 3})
        self.assertEqual(topups.document["status"], "failed")
        self.assertEqual(topups.document["provider_response_status"], 3)

    def test_callback_result_is_not_overwritten_by_late_provider_response(self):
        topups, _, _ = self._run_route({"status": 99, "trans_id": "tx1"}, callback_during_provider=True)
        self.assertEqual(topups.document["status"], "success")
        self.assertEqual(topups.document["credited_amount"], 7700)
        self.assertIsNone(topups.document["trans_id"])
        self.assertEqual(topups.document["submission_state"], "submitting")


if __name__ == "__main__":
    unittest.main()
