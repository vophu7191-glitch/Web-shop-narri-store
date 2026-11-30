import unittest

from gachthefast_logic import discount_warnings, latest_gtf_fee_by_card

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


if __name__ == "__main__":
    unittest.main()
