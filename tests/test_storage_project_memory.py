import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import storage


class StorageProjectMemoryTests(unittest.TestCase):
    def test_message_project_association_persists(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "memory.sqlite3"
            with patch.object(storage, "DB_PATH", database):
                storage.init_db()
                conversation_id = storage.create_conversation()
                storage.save_message(
                    conversation_id,
                    "user",
                    "Project-scoped content",
                    project_key="my-ai-agent",
                )
                stored = storage.get_conversation(conversation_id)
        self.assertEqual(stored["messages"][0]["project_key"], "my-ai-agent")

    def test_unassociated_message_defaults_to_no_project(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "memory.sqlite3"
            with patch.object(storage, "DB_PATH", database):
                storage.init_db()
                conversation_id = storage.create_conversation()
                storage.save_message(conversation_id, "user", "Personal content")
                stored = storage.get_conversation(conversation_id)
        self.assertIsNone(stored["messages"][0]["project_key"])

    def test_unknown_project_association_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported message project association"):
            storage.save_message("unused", "user", "content", project_key="other-project")


if __name__ == "__main__":
    unittest.main()
