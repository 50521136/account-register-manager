import unittest
from threading import RLock

from account_register_manager.account_service import AccountService
from account_register_manager.register_service import _normalize


class AccountExportAndBackoffTests(unittest.TestCase):
    def test_access_token_only_account_is_exportable(self):
        service = object.__new__(AccountService)
        service._lock = RLock()
        service._accounts = {
            "access-token-1": {
                "access_token": "access-token-1",
                "email": "user@example.com",
            }
        }

        items = service.build_export_items()

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["access_token"], "access-token-1")
        self.assertEqual(items[0]["email"], "user@example.com")

    def test_failure_backoff_defaults_and_can_be_disabled(self):
        defaults = _normalize({})
        self.assertEqual(defaults["failure_backoff_threshold"], 3)
        self.assertEqual(defaults["failure_backoff_seconds"], 60)

        disabled = _normalize({"failure_backoff_threshold": 0, "failure_backoff_seconds": 0})
        self.assertEqual(disabled["failure_backoff_threshold"], 0)
        self.assertEqual(disabled["failure_backoff_seconds"], 0)


if __name__ == "__main__":
    unittest.main()
