import unittest

from gachthefast_logic import discount_warnings, latest_gtf_fee_by_card, parse_getfee_response

TELCO_TO_KEY = {"VIETTEL": "viettel", "MOBIFONE": "mobifone", "garenacham": "garenacham"}


class LatestFeeTests(unittest.TestCase):
    def test_uses_newest_settled_topup_per_card(self):
        topups = [  # newest first
            {"telco": "VIETTEL", "face_value": 100_000, "gachthefast_amount": 70_000},
            {"telco": "VIETTEL", "face_value": 10_000, "gachthefast_amount": 8_050},
            {"telco": "MOBIFONE", "face_value": 50_000, "gachthefast_amount": 40_000},
        ]
        fees = latest_gtf_fee_by_card(topups, TELCO_TO_KEY)
        self.assertEqual(fees["viettel"]["fee_pct"], 30.0)
        self.assertEqual(fees["mobifone"]["fee_pct"], 20.0)
        self.assertNotIn("garenacham", fees)

    def test_skips_incomplete_or_unknown_rows(self):
        topups = [
            {"telco": "VIETTEL", "face_value": None, "gachthefast_amount": 8_050},
            {"telco": "VIETTEL", "face_value": 10_000, "gachthefast_amount": 0},
            {"telco": "UNKNOWN", "face_value": 10_000, "gachthefast_amount": 8_000},
            {"telco": "VIETTEL", "face_value": 10_000, "gachthefast_amount": 8_050},
        ]
        fees = latest_gtf_fee_by_card(topups, TELCO_TO_KEY)
        self.assertEqual(fees, {"viettel": {"fee_pct": 19.5, "face_value": 10_000,
                                            "gachthefast_amount": 8_050}})


class DiscountWarningTests(unittest.TestCase):
    def test_gtf_30_percent_configured_23_percent_warns_with_loss(self):
        fees = {"viettel": {"fee_pct": 30.0, "face_value": 100_000, "gachthefast_amount": 70_000}}
        warnings = discount_warnings({"viettel": 23}, fees)
        self.assertEqual(warnings["viettel"]["configured_pct"], 23.0)
        self.assertEqual(warnings["viettel"]["loss_per_card"], 7_000)

    def test_no_warning_when_configured_at_or_above_fee(self):
        fees = {"viettel": {"fee_pct": 19.5, "face_value": 10_000, "gachthefast_amount": 8_050}}
        self.assertEqual(discount_warnings({"viettel": 23}, fees), {})
        self.assertEqual(discount_warnings({"viettel": 19.5}, fees), {})

    def test_missing_or_invalid_config_counts_as_zero(self):
        fees = {"viettel": {"fee_pct": 19.5, "face_value": 10_000, "gachthefast_amount": 8_050}}
        self.assertIn("viettel", discount_warnings({}, fees))
        self.assertIn("viettel", discount_warnings({"viettel": "abc"}, fees))


GETFEE_KEYS = {"VIETTEL": "viettel", "VINAPHONE": "vinaphone", "GATE": "gate",
               "garenacham": "garenacham", "ZING": "zing"}


class GetfeeParsingTests(unittest.TestCase):
    def test_postman_example_response(self):
        data = {
            "VIETTEL": [
                {"telco": "VIETTEL", "value": 10000, "fees": 30, "penalty": 20},
                {"telco": "VIETTEL", "value": 20000, "fees": 30, "penalty": 20},
                {"telco": "VIETTEL", "value": 50000, "fees": 30, "penalty": 20},
                {"telco": "VIETTEL", "value": 100000, "fees": 30, "penalty": 20},
            ],
            "VINAPHONE": [], "MOBIFONE": [], "GATE": [], "ZING": [],
        }
        fees = parse_getfee_response(data, GETFEE_KEYS)
        self.assertEqual(list(fees), ["viettel"])
        v = fees["viettel"]
        self.assertEqual((v["fee_pct"], v["min_fee_pct"], v["penalty_pct"]), (30.0, 30.0, 20.0))
        self.assertEqual(v["face_value"], 100000)
        self.assertEqual(v["gachthefast_amount"], 70000)
        warnings = discount_warnings({"viettel": 23}, fees)
        self.assertEqual(warnings["viettel"]["loss_per_card"], 7000)
        self.assertEqual(discount_warnings({"viettel": 32}, fees), {})

    def test_uses_highest_fee_across_denominations(self):
        data = {"VINAPHONE": [
            {"value": "10000", "fees": "18.5"}, {"value": 500000, "fees": 22},
            {"value": 100000, "fees": 20},
        ]}
        v = parse_getfee_response(data, GETFEE_KEYS)["vinaphone"]
        self.assertEqual((v["fee_pct"], v["min_fee_pct"], v["face_value"]), (22.0, 18.5, 500000))
        self.assertIsNone(v["penalty_pct"])
        self.assertIn("vinaphone", discount_warnings({"vinaphone": 21}, {"vinaphone": v}))

    def test_unknown_telco_is_discovered_but_not_assumed_approved(self):
        fees = parse_getfee_response(
            {"NEW_PROVIDER": [{"value": 50000, "fees": 16.5, "penalty": 10}]},
            GETFEE_KEYS,
        )
        self.assertEqual(list(fees), ["new_provider"])
        self.assertTrue(fees["new_provider"]["discovered"])
        self.assertEqual(fees["new_provider"]["by_value"], {50000: 16.5})

    def test_unsafe_unknown_telco_identifier_is_ignored(self):
        fees = parse_getfee_response(
            {"NEW PROVIDER": [{"value": 50000, "fees": 16.5}]},
            GETFEE_KEYS,
        )
        self.assertEqual(fees, {})

    def test_case_insensitive_telco_and_invalid_rows_ignored(self):
        data = {
            "GARENACHAM": [{"value": 20000, "fees": 25}],
            "GATE": [{"value": None, "fees": 10}, {"value": 10000, "fees": "abc"},
                     {"value": 10000, "fees": 150}, "junk"],
            "UNKNOWN": [{"value": 10000, "fees": 10}],
        }
        fees = parse_getfee_response(data, GETFEE_KEYS)
        self.assertEqual(list(fees), ["garenacham", "unknown"])
        self.assertTrue(fees["unknown"]["discovered"])
        self.assertEqual(fees["unknown"]["telco"], "UNKNOWN")
        self.assertEqual(fees["unknown"]["by_value"], {10000: 10.0})
        self.assertEqual(parse_getfee_response(["not", "a", "dict"], GETFEE_KEYS), {})
        self.assertEqual(parse_getfee_response({"status": 100, "message": "err"}, GETFEE_KEYS), {})


if __name__ == "__main__":
    unittest.main()
