import ast
import copy
import pathlib
import threading
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace


class DuplicateKeyError(Exception):
    pass


def _get_path(document, path):
    value = document
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def _set_path(document, path, value):
    parts = path.split(".")
    target = document
    for part in parts[:-1]:
        target = target.setdefault(part, {})
    target[parts[-1]] = copy.deepcopy(value)


class FakeCollection:
    def __init__(self, documents=None, fail_insert_once=False, fail_on_id_once=None):
        self.documents = {d["_id"]: copy.deepcopy(d) for d in (documents or [])}
        self.lock = threading.Lock()
        self.fail_insert_once = fail_insert_once
        self.fail_on_id_once = fail_on_id_once

    def _matches_condition(self, actual, condition):
        if isinstance(condition, dict):
            for operator, expected in condition.items():
                if operator == "$ne":
                    if isinstance(actual, list):
                        if expected in actual:
                            return False
                    elif actual == expected:
                        return False
                elif operator == "$lte":
                    if actual is None or actual > expected:
                        return False
                elif operator == "$exists":
                    if (actual is not None) != expected:
                        return False
                else:
                    raise AssertionError("unsupported query operator: " + operator)
            return True
        return actual == condition

    def _matches(self, document, query):
        for key, condition in query.items():
            if key == "$or":
                if not any(self._matches(document, branch) for branch in condition):
                    return False
                continue
            if not self._matches_condition(_get_path(document, key), condition):
                return False
        return True

    def find_one(self, query, projection=None):
        with self.lock:
            for document in self.documents.values():
                if self._matches(document, query):
                    return copy.deepcopy(document)
        return None

    def update_one(self, query, update, upsert=False):
        with self.lock:
            for document in self.documents.values():
                if not self._matches(document, query):
                    continue
                before = copy.deepcopy(document)
                for key, value in update.get("$set", {}).items():
                    _set_path(document, key, value)
                for key, value in update.get("$inc", {}).items():
                    _set_path(document, key, (_get_path(document, key) or 0) + value)
                for key, value in update.get("$addToSet", {}).items():
                    current = _get_path(document, key) or []
                    if value not in current:
                        current = list(current) + [value]
                    _set_path(document, key, current)
                return SimpleNamespace(
                    matched_count=1,
                    modified_count=int(before != document),
                )
        return SimpleNamespace(matched_count=0, modified_count=0)

    def insert_one(self, document):
        with self.lock:
            if self.fail_insert_once:
                self.fail_insert_once = False
                raise RuntimeError("simulated database interruption")
            key = document["_id"]
            if key == self.fail_on_id_once:
                self.fail_on_id_once = None
                raise RuntimeError("simulated activity insert interruption")
            if key in self.documents:
                raise DuplicateKeyError(key)
            self.documents[key] = copy.deepcopy(document)
        return SimpleNamespace(inserted_id=key)

    def count_documents(self, query):
        with self.lock:
            return sum(1 for d in self.documents.values() if self._matches(d, query))


class FakeHub:
    def __init__(self):
        self.events = []

    def publish(self, event):
        self.events.append(copy.deepcopy(event))


def load_success_outbox_functions(topups, users, activities, notifications):
    source_path = pathlib.Path(__file__).resolve().parents[1] / "app.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    wanted = {
        "_insert_gachthefast_success_activity",
        "_award_gachthefast_referral_once",
        "_deliver_gachthefast_success_outbox",
    }
    functions = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in wanted
    ]
    namespace = {
        "datetime": datetime,
        "timezone": timezone,
        "timedelta": timedelta,
        "col_card_topups": topups,
        "col_users": users,
        "col_activity": activities,
        "db": {"notifications": notifications},
        "_hub": FakeHub(),
        "_telegram_send": lambda message: None,
        "print": lambda *args, **kwargs: None,
    }
    exec(
        compile(ast.Module(body=functions, type_ignores=[]), str(source_path), "exec"),
        namespace,
    )
    return namespace


def make_topup():
    now = datetime.now(timezone.utc)
    event_id = "narri-gachthefast-success:topup-1"
    payload = {
        "event_id": event_id,
        "topup_id": "topup-1",
        "user_id": "buyer-1",
        "username": "buyer",
        "telco": "VIETTEL",
        "status": "1",
        "face_value": 10000,
        "gachthefast_amount": 8050,
        "credited_amount": 7700,
        "target_discount_pct": 23,
        "shop_margin": 350,
        "trans_id": "provider-1",
        "referral_on_recharge": True,
        "referral_percent": 5,
        "referrer_id": "referrer-1",
    }
    return {
        "_id": "topup-1",
        "status": "success",
        "success_delivery": {
            "event_id": event_id,
            "status": "pending",
            "payload": payload,
            "attempts": 0,
            "created_at": now,
        },
    }


class GachTheFastSuccessOutboxTests(unittest.TestCase):
    def setUp(self):
        self.topups = FakeCollection([make_topup()])
        self.users = FakeCollection([
            {"_id": "referrer-1", "username": "referrer", "balance": 100, "referral_earned": 0,
             "processed_gachthefast_referral_events": []},
        ])
        self.activities = FakeCollection()
        self.notifications = FakeCollection()
        self.ns = load_success_outbox_functions(
            self.topups, self.users, self.activities, self.notifications
        )

    def deliver(self):
        return self.ns["_deliver_gachthefast_success_outbox"]("topup-1")

    def test_delivery_is_idempotent_across_repeated_runs(self):
        self.assertTrue(self.deliver())
        self.assertTrue(self.deliver())
        referrer = self.users.find_one({"_id": "referrer-1"})
        self.assertEqual(referrer["balance"], 485)
        self.assertEqual(referrer["referral_earned"], 385)
        self.assertEqual(len(referrer["processed_gachthefast_referral_events"]), 1)
        self.assertEqual(self.activities.count_documents({}), 2)
        self.assertEqual(self.notifications.count_documents({}), 1)
        self.assertEqual(
            self.topups.find_one({"_id": "topup-1"})["success_delivery"]["status"],
            "sent",
        )

    def test_referral_activity_failure_retries_without_double_commission(self):
        event_id = "narri-gachthefast-success:topup-1"
        self.activities.fail_on_id_once = event_id + ":referral-activity"
        self.assertFalse(self.deliver())
        referrer = self.users.find_one({"_id": "referrer-1"})
        self.assertEqual(referrer["balance"], 485)
        self.assertEqual(referrer["referral_earned"], 385)
        self.assertEqual(len(referrer["processed_gachthefast_referral_events"]), 1)

        self.assertTrue(self.deliver())
        referrer = self.users.find_one({"_id": "referrer-1"})
        self.assertEqual(referrer["balance"], 485)
        self.assertEqual(referrer["referral_earned"], 385)
        self.assertEqual(self.activities.count_documents({}), 2)
        self.assertEqual(self.notifications.count_documents({}), 1)

    def test_notification_database_failure_retries_without_double_referral_credit(self):
        self.notifications.fail_insert_once = True
        self.assertFalse(self.deliver())
        pending = self.topups.find_one({"_id": "topup-1"})["success_delivery"]
        self.assertEqual(pending["status"], "pending")
        self.assertEqual(self.users.find_one({"_id": "referrer-1"})["balance"], 485)

        self.assertTrue(self.deliver())
        referrer = self.users.find_one({"_id": "referrer-1"})
        self.assertEqual(referrer["balance"], 485)
        self.assertEqual(referrer["referral_earned"], 385)
        self.assertEqual(self.activities.count_documents({}), 2)
        self.assertEqual(self.notifications.count_documents({}), 1)
        self.assertEqual(
            self.topups.find_one({"_id": "topup-1"})["success_delivery"]["status"],
            "sent",
        )

    def test_concurrent_delivery_claims_only_one_worker(self):
        entered = threading.Event()
        release = threading.Event()
        original = self.ns["_insert_gachthefast_success_activity"]

        def pause_first(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(timeout=3))
            return original(*args, **kwargs)

        self.ns["_insert_gachthefast_success_activity"] = pause_first
        results = []
        first = threading.Thread(target=lambda: results.append(self.deliver()))
        first.start()
        self.assertTrue(entered.wait(timeout=3))
        second_result = self.deliver()
        release.set()
        first.join(timeout=3)
        self.assertFalse(first.is_alive())
        self.assertFalse(second_result)
        self.assertEqual(results, [True])
        self.assertEqual(self.users.find_one({"_id": "referrer-1"})["balance"], 485)
        self.assertEqual(self.notifications.count_documents({}), 1)


if __name__ == "__main__":
    unittest.main()
