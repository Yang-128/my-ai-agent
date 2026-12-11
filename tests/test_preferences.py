import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import preferences
import storage


class PreferencesTests(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        patcher = patch.object(
            storage, "DB_PATH", Path(self.directory.name) / "agent.sqlite"
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        storage.init_db()

    def payload(self, verbosity):
        return {
            "version": 1,
            "preferences": {"response_verbosity": verbosity},
        }

    def test_defaults_are_stable_and_versioned(self):
        result = preferences.load_preferences()

        self.assertEqual(result["version"], 1)
        self.assertEqual(
            result["preferences"],
            {"response_verbosity": "balanced"},
        )
        self.assertTrue(result["revision"])

    def test_preferences_persist_and_reset(self):
        initial = preferences.load_preferences()
        changed = preferences.save_preferences(
            self.payload("concise"), initial["revision"]
        )

        self.assertEqual(
            changed["preferences"]["response_verbosity"],
            "concise",
        )
        restored = preferences.reset_preferences(changed["revision"])
        self.assertEqual(
            restored["preferences"]["response_verbosity"],
            "balanced",
        )

    def test_unknown_fields_and_values_are_rejected(self):
        with self.assertRaises(preferences.PreferencesError):
            preferences.validate_preferences({
                **self.payload("concise"),
                "api_key": "secret",
            })
        with self.assertRaises(preferences.PreferencesError):
            preferences.validate_preferences(self.payload("verbose"))

    def test_stale_tab_cannot_overwrite_a_newer_preference(self):
        initial = preferences.load_preferences()
        preferences.save_preferences(
            self.payload("concise"), initial["revision"]
        )

        with self.assertRaises(preferences.PreferencesConflict):
            preferences.save_preferences(
                self.payload("detailed"), initial["revision"]
            )

        self.assertEqual(
            preferences.load_preferences()["preferences"]["response_verbosity"],
            "concise",
        )


if __name__ == "__main__":
    unittest.main()
