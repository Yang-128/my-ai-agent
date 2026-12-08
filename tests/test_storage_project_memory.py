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
                stored = storage.get_conversation(conversation_id, include_project_metadata=True)
        self.assertEqual(stored["messages"][0]["project_key"], "my-ai-agent")

    def test_unassociated_message_defaults_to_no_project(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "memory.sqlite3"
            with patch.object(storage, "DB_PATH", database):
                storage.init_db()
                conversation_id = storage.create_conversation()
                storage.save_message(conversation_id, "user", "Personal content")
                stored = storage.get_conversation(conversation_id, include_project_metadata=True)
        self.assertIsNone(stored["messages"][0]["project_key"])


    def test_migration_adds_project_key_without_losing_existing_message_data(self):
        import json
        import sqlite3

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "legacy.sqlite3"
            connection = sqlite3.connect(database)
            connection.executescript("""
                CREATE TABLE conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    images TEXT NOT NULL DEFAULT '[]',
                    document TEXT NOT NULL DEFAULT 'null'
                );
                PRAGMA user_version = 1;
            """)
            connection.execute(
                "INSERT INTO conversations VALUES (?, ?, ?, ?)",
                ("legacy-conversation", "Existing project notes", "created", "updated"),
            )
            images = ["data:image/png;base64,AA=="]
            document = {"path": "notes.txt", "content": "Existing document body"}
            connection.execute(
                "INSERT INTO messages (conversation_id, role, content, created_at, images, document) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("legacy-conversation", "user", "Existing message", "created",
                 json.dumps(images), json.dumps(document)),
            )
            connection.commit()
            connection.close()

            with patch.object(storage, "DB_PATH", database):
                storage.init_db()
                existing = storage.get_conversation("legacy-conversation", include_documents=True, include_project_metadata=True)

        self.assertEqual(existing["messages"][0]["content"], "Existing message")
        self.assertEqual(existing["messages"][0]["images"], images)
        self.assertEqual(existing["messages"][0]["document"], document)
        self.assertIsNone(existing["messages"][0]["project_key"])

    def test_project_metadata_is_not_exposed_by_default_conversation_projection(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "memory.sqlite3"
            with patch.object(storage, "DB_PATH", database):
                storage.init_db()
                conversation_id = storage.create_conversation()
                storage.save_message(
                    conversation_id, "user", "Scoped content",
                    project_key="my-ai-agent",
                )
                ordinary = storage.get_conversation(conversation_id)
                internal = storage.get_conversation(
                    conversation_id, include_project_metadata=True
                )
                ids_only = storage.list_conversations(include_metadata=False)
        self.assertNotIn("project_key", ordinary["messages"][0])
        self.assertNotIn("created_at", ordinary["messages"][0])
        self.assertEqual(internal["messages"][0]["project_key"], "my-ai-agent")
        self.assertIn("created_at", internal["messages"][0])
        self.assertNotIn("title", internal)
        self.assertNotIn("updated_at", internal)
        self.assertEqual(ids_only, [{"id": conversation_id}])

    def test_unknown_project_association_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported message project association"):
            storage.save_message("unused", "user", "content", project_key="other-project")


if __name__ == "__main__":
    unittest.main()
