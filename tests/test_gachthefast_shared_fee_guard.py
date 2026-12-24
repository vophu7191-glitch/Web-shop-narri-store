import ast
import pathlib
import unittest
from unittest.mock import patch


def _load_fee_guard():
    source_path = pathlib.Path(__file__).resolve().parents[1] / "app.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    node = next(
        item for item in tree.body
        if isinstance(item, ast.FunctionDef) and item.name == "_gachthefast_fee_available"
    )
    node.decorator_list = []
    namespace = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source_path), "exec"), namespace)
    return namespace["_gachthefast_fee_available"]


class GachTheFastSharedFeeGuardTests(unittest.TestCase):
    def setUp(self):
        self.guard = _load_fee_guard()
        self.cfg = {"gachthefast_partner_id": "test-partner"}

    def test_accepts_only_exact_supported_denomination(self):
        fees = {"viettel": {"by_value": {10000: 15.0, 20000: 15.0}}}
        with patch.dict(self.guard.__globals__, {"_gachthefast_fetch_fees": lambda cfg: fees}):
            self.assertEqual(self.guard(self.cfg, "viettel", 10000), (True, None))
            self.assertEqual(
                self.guard(self.cfg, "viettel", 50000),
                (False, "fee_not_available_for_denomination"),
            )

    def test_missing_or_unavailable_fee_table_fails_closed(self):
        with patch.dict(self.guard.__globals__, {"_gachthefast_fetch_fees": lambda cfg: None}):
            self.assertEqual(
                self.guard(self.cfg, "viettel", 10000),
                (False, "fee_table_unavailable"),
            )

    def test_missing_telco_row_fails_closed(self):
        fees = {"mobifone": {"by_value": {10000: 15.0}}}
        with patch.dict(self.guard.__globals__, {"_gachthefast_fetch_fees": lambda cfg: fees}):
            self.assertEqual(
                self.guard(self.cfg, "viettel", 10000),
                (False, "fee_not_available_for_denomination"),
            )

    def test_malformed_fee_row_fails_closed(self):
        for fees in ({"viettel": None}, {"viettel": {"by_value": []}}, {}):
            with self.subTest(fees=fees):
                with patch.dict(self.guard.__globals__, {"_gachthefast_fetch_fees": lambda cfg, value=fees: value}):
                    self.assertEqual(
                        self.guard(self.cfg, "viettel", 10000),
                        (False, "fee_not_available_for_denomination"),
                    )


if __name__ == "__main__":
    unittest.main()
