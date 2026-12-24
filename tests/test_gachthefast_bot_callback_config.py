import ast
import pathlib
import unittest
from types import SimpleNamespace


def load_callback_target_helper(environ):
    source_path = pathlib.Path(__file__).resolve().parents[1] / "app.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_gachthefast_bot_callback_target"
    )
    namespace = {"os": SimpleNamespace(environ=environ)}
    exec(
        compile(ast.Module(body=[function], type_ignores=[]), str(source_path), "exec"),
        namespace,
    )
    return namespace["_gachthefast_bot_callback_target"]


class GachTheFastBotCallbackTargetTests(unittest.TestCase):
    def test_render_environment_url_overrides_admin_setting(self):
        helper = load_callback_target_helper({
            "NARRI_BOT_CALLBACK_URL": "https://cloud-store-28of.onrender.com/gachthefast-callback"
        })
        self.assertEqual(
            helper({"bot_callback_url": "https://old.example/callback"}),
            "https://cloud-store-28of.onrender.com/gachthefast-callback",
        )

    def test_admin_setting_remains_fallback_when_env_is_not_set(self):
        helper = load_callback_target_helper({})
        self.assertEqual(
            helper({"bot_callback_url": "https://cloud-store-28of.onrender.com/gachthefast-callback"}),
            "https://cloud-store-28of.onrender.com/gachthefast-callback",
        )

    def test_missing_both_sources_returns_empty_target(self):
        helper = load_callback_target_helper({})
        self.assertEqual(helper({}), "")

    def test_whitespace_environment_value_falls_back_to_admin_setting(self):
        helper = load_callback_target_helper({"NARRI_BOT_CALLBACK_URL": "   "})
        self.assertEqual(
            helper({"bot_callback_url": "https://cloud-store-28of.onrender.com/gachthefast-callback"}),
            "https://cloud-store-28of.onrender.com/gachthefast-callback",
        )


if __name__ == "__main__":
    unittest.main()
