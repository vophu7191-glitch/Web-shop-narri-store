import json
import unittest

from gachthefast_logic import (
    classify_charging_response, parse_getfee_response, verify_callback_sign,
)


class BotCallbackDeliveryPayloadTests(unittest.TestCase):
    def test_delivery_payload_is_minimal_and_deterministic(self):
        from gachthefast_logic import build_bot_callback_delivery
        raw = {
            "request_id": "req-1", "status": 1, "telco": "VIETTEL",
            "value": "10000", "amount": "8050", "trans_id": "tx-1",
            "code": "SECRET-CARD-CODE", "serial": "SECRET-SERIAL",
            "callback_sign": "signature",
        }
        event_id, payload = build_bot_callback_delivery(raw)
        again_id, again_payload = build_bot_callback_delivery(raw)
        self.assertEqual(event_id, again_id)
        self.assertEqual(payload, again_payload)
        self.assertEqual(payload["amount"], 8050)
        self.assertNotIn("code", payload)
        self.assertNotIn("serial", payload)
        self.assertNotIn("callback_sign", payload)

    def test_invalid_delivery_payload_is_rejected(self):
        from gachthefast_logic import build_bot_callback_delivery
        for payload in (None, {}, {"request_id": "r", "status": 1, "amount": "8050.5"}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                build_bot_callback_delivery(payload)

    def test_review_delivery_contains_no_unverified_settlement_fields(self):
        from gachthefast_logic import build_bot_callback_delivery
        event_id, payload = build_bot_callback_delivery({
            "request_id": "CS1234567890",
            "status": "review",
            "telco": "VIETTEL",
        })
        self.assertEqual(payload, {
            "request_id": "CS1234567890",
            "status": "review",
            "telco": "VIETTEL",
        })
        self.assertEqual(len(event_id), 64)


class GachTheFastProxyLogicTests(unittest.TestCase):
    def test_fee_parser_keeps_each_denomination(self):
        parsed = parse_getfee_response({
            "VIETTEL": [
                {"telco": "VIETTEL", "value": 10000, "fees": 10, "penalty": 5},
                {"telco": "VIETTEL", "value": 50000, "fees": 15, "penalty": 7},
            ]
        }, {"VIETTEL": "viettel"})
        self.assertEqual(parsed["viettel"]["by_value"][10000], 10)
        self.assertEqual(parsed["viettel"]["by_value"][50000], 15)

    def test_fee_parser_ignores_invalid_rows_and_malformed_rates(self):
        parsed = parse_getfee_response({
            "VIETTEL": [
                {"value": 10000, "fees": 10},
                {"value": 50000, "fees": "NaN"},
                {"value": -1, "fees": 12},
                {"value": 20000, "fees": True},
            ]
        }, {"VIETTEL": "viettel"})
        self.assertEqual(parsed["viettel"]["by_value"], {10000: 10})


    def test_charging_response_statuses_are_classified_safely(self):
        self.assertEqual(classify_charging_response({"status": 99}), ("submitted", 99))
        self.assertEqual(classify_charging_response({"status": "1"}), ("submitted", 1))
        self.assertEqual(classify_charging_response({"status": 2}), ("submitted", 2))
        for status in (3, 4, 100, 101, 102, 103, 104):
            self.assertEqual(classify_charging_response({"status": status}), ("failed", status))

    def test_malformed_or_unknown_charging_response_is_not_accepted(self):
        self.assertEqual(classify_charging_response(None), ("unknown", None))
        self.assertEqual(classify_charging_response({"code": 0}), ("unknown", None))
        self.assertEqual(classify_charging_response({"status": "garbage"}), ("unknown", None))

    def test_provider_callback_signature_must_match(self):
        import hashlib
        key, code, serial = "secret", "CARD123456", "SERIAL123456"
        signature = hashlib.md5((key + code + serial).encode()).hexdigest()
        self.assertTrue(verify_callback_sign(
            key, {"code": code, "serial": serial, "callback_sign": signature}))
        self.assertFalse(verify_callback_sign(
            key, {"code": code, "serial": serial, "callback_sign": "wrong"}))


if __name__ == "__main__":
    unittest.main()
