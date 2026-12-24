import ast
import contextlib
import io
import json
import pathlib
import unittest
import urllib.error
from unittest.mock import patch


def _load_provider_call():
    source_path = pathlib.Path(__file__).resolve().parents[1] / "app.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    node = next(
        item for item in tree.body
        if isinstance(item, ast.FunctionDef) and item.name == "_gachthefast_call"
    )
    node.decorator_list = []
    namespace = {"json": json}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source_path), "exec"), namespace)
    return namespace["_gachthefast_call"]


class GachTheFastProviderLoggingTests(unittest.TestCase):
    def setUp(self):
        self.call = _load_provider_call()
        self.params = {
            "telco": "VIETTEL",
            "code": "CARD_SECRET_SENTINEL",
            "serial": "SERIAL_SECRET_SENTINEL",
            "partner_id": "PARTNER_SECRET_SENTINEL",
        }

    def _invoke(self, mocked_urlopen):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = self.call({"gachthefast_domain": "gachthefast.com"}, self.params)
        return result, output.getvalue()

    def test_non_json_body_is_never_logged(self):
        class Response:
            status = 502
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return b"provider echoed CARD_SECRET_SENTINEL SERIAL_SECRET_SENTINEL"

        with patch("urllib.request.urlopen", return_value=Response()):
            result, output = self._invoke(None)
        self.assertIsNone(result)
        self.assertIn("http=502", output)
        self.assertNotIn("CARD_SECRET_SENTINEL", output)
        self.assertNotIn("SERIAL_SECRET_SENTINEL", output)
        self.assertNotIn("PARTNER_SECRET_SENTINEL", output)

    def test_http_error_body_is_never_logged(self):
        error = urllib.error.HTTPError(
            "https://provider.invalid/chargingws/v2", 400, "bad request", {},
            io.BytesIO(b"CARD_SECRET_SENTINEL SERIAL_SECRET_SENTINEL"),
        )
        with patch("urllib.request.urlopen", side_effect=error):
            result, output = self._invoke(None)
        self.assertIsNone(result)
        self.assertIn("http=400", output)
        self.assertNotIn("CARD_SECRET_SENTINEL", output)
        self.assertNotIn("SERIAL_SECRET_SENTINEL", output)

    def test_exception_message_is_never_logged(self):
        with patch("urllib.request.urlopen", side_effect=RuntimeError("CARD_SECRET_SENTINEL")):
            result, output = self._invoke(None)
        self.assertIsNone(result)
        self.assertIn("type=RuntimeError", output)
        self.assertNotIn("CARD_SECRET_SENTINEL", output)

    def test_json_object_response_is_preserved(self):
        class Response:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return b'{"status": 99, "trans_id": "tx-safe"}'

        with patch("urllib.request.urlopen", return_value=Response()):
            result, output = self._invoke(None)
        self.assertEqual(result, {"status": 99, "trans_id": "tx-safe"})
        self.assertEqual(output, "")


if __name__ == "__main__":
    unittest.main()
