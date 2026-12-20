import unittest

from gachthefast_logic import (\n    classify_charging_response, parse_getfee_response, verify_callback_sign,\n)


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
\n    def test_provider_callback_signature_must_match(self):
        import hashlib
        key, code, serial = "secret", "CARD123456", "SERIAL123456"
        signature = hashlib.md5((key + code + serial).encode()).hexdigest()
        self.assertTrue(verify_callback_sign(
            key, {"code": code, "serial": serial, "callback_sign": signature}))
        self.assertFalse(verify_callback_sign(
            key, {"code": code, "serial": serial, "callback_sign": "wrong"}))


if __name__ == "__main__":
    unittest.main()
