import ast
import pathlib
import unittest
from types import SimpleNamespace


class FakeCollection:
    def __init__(self, document):
        self.document = dict(document)
        self.updated = None

    def find_one(self, query):
        if self.document.get("request_id") == query.get("request_id"):
            return dict(self.document)
        return None

    def update_one(self, query, update):
        self.updated = (query, update)
        return SimpleNamespace(modified_count=1)


def _load_callback_topup_view():
    source_path = pathlib.Path(__file__).resolve().parents[1] / "app.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    node = next(
        item for item in tree.body
        if isinstance(item, ast.ClassDef) and item.name == "_GachTheFastCallbackTopups"
    )
    namespace = {
        "col_card_topups": None,
        "os": SimpleNamespace(environ={"GTF_CARD_ENCRYPTION_KEY": "test-key"}),
        "decrypt_gachthefast_card_credentials": lambda key, token: {
            "code": "CARD_SECRET", "serial": "SERIAL_SECRET"
        },
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source_path), "exec"), namespace)
    return namespace


class EncryptedWebsiteCallbackCredentialsTests(unittest.TestCase):
    def test_encrypted_fields_are_decrypted_only_in_callback_view(self):
        namespace = _load_callback_topup_view()
        collection = FakeCollection({
            "_id": "topup-1", "request_id": "request-1",
            "card_credentials_encrypted": "fernet-token",
            "status": "pending",
        })
        namespace["col_card_topups"] = collection
        view = namespace["_GachTheFastCallbackTopups"]()
        result = view.find_one({"request_id": "request-1"})
        self.assertEqual(result["code"], "CARD_SECRET")
        self.assertEqual(result["serial"], "SERIAL_SECRET")
        self.assertNotIn("code", collection.document)
        self.assertNotIn("serial", collection.document)

    def test_legacy_plaintext_records_remain_compatible(self):
        namespace = _load_callback_topup_view()
        collection = FakeCollection({
            "_id": "legacy-1", "request_id": "request-legacy",
            "code": "LEGACY_CODE", "serial": "LEGACY_SERIAL",
            "status": "pending",
        })
        namespace["col_card_topups"] = collection
        view = namespace["_GachTheFastCallbackTopups"]()
        result = view.find_one({"request_id": "request-legacy"})
        self.assertEqual(result["code"], "LEGACY_CODE")
        self.assertEqual(result["serial"], "LEGACY_SERIAL")

    def test_updates_are_forwarded_to_original_collection(self):
        namespace = _load_callback_topup_view()
        collection = FakeCollection({"_id": "topup-1", "request_id": "request-1"})
        namespace["col_card_topups"] = collection
        view = namespace["_GachTheFastCallbackTopups"]()
        query = {"_id": "topup-1", "status": "processing"}
        update = {"$set": {"status": "success"}}
        view.update_one(query, update)
        self.assertEqual(collection.updated, (query, update))


if __name__ == "__main__":
    unittest.main()
