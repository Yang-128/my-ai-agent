import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import storage
from workflows import (
    WorkflowError,
    build_workflow_prompt,
    validate_workflow,
    validate_workflow_inputs,
    workflow_apps,
    workflow_revision,
)


TOOL_DEFINITIONS = [{
    "type": "function",
    "function": {
        "name": "app_summarize_text",
        "description": "Summarize source text.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
            "additionalProperties": False,
        },
    },
}]


def workflow_definition():
    return {
        "version": 1,
        "name": "Summarize a source",
        "description": "Create a short summary.",
        "parameters": [{
            "id": "source",
            "label": "Source text",
            "type": "string",
            "required": True,
        }],
        "steps": [
            {
                "id": "first",
                "capability_id": "writing.summarize_text",
                "instruction": "Summarize {{input.source}}.",
                "depends_on": [],
                "inputs": {"text": "{{input.source}}"},
                "mappings": {},
            },
            {
                "id": "second",
                "capability_id": "writing.summarize_text",
                "instruction": "Refine the summary.",
                "depends_on": ["first"],
                "inputs": {},
                "mappings": {"text": {"from_step": "first"}},
            },
        ],
    }


class WorkflowDefinitionTests(unittest.TestCase):

    def test_validates_ordered_dependencies_and_output_mappings(self):
        definition = validate_workflow(
            workflow_definition(), TOOL_DEFINITIONS
        )

        self.assertEqual(definition["steps"][1]["depends_on"], ["first"])
        self.assertEqual(
            definition["steps"][1]["mappings"],
            {"text": {"from_step": "first"}},
        )
        self.assertEqual(workflow_apps(definition, TOOL_DEFINITIONS), ["writing"])
        self.assertEqual(
            workflow_revision(definition),
            workflow_revision(definition),
        )

    def test_rejects_unknown_capability_and_non_prior_mapping(self):
        invalid_capability = workflow_definition()
        invalid_capability["steps"][0]["capability_id"] = "other.delete_everything"
        with self.assertRaises(WorkflowError):
            validate_workflow(invalid_capability, TOOL_DEFINITIONS)

        invalid_mapping = workflow_definition()
        invalid_mapping["steps"][1]["depends_on"] = []
        with self.assertRaises(WorkflowError):
            validate_workflow(invalid_mapping, TOOL_DEFINITIONS)

    def test_rejects_duplicate_and_unknown_step_dependencies(self):
        invalid = workflow_definition()
        invalid["steps"][1]["depends_on"] = ["first", "first"]
        with self.assertRaises(WorkflowError):
            validate_workflow(invalid, TOOL_DEFINITIONS)

        invalid["steps"][1]["depends_on"] = ["missing"]
        with self.assertRaises(WorkflowError):
            validate_workflow(invalid, TOOL_DEFINITIONS)

    def test_run_inputs_are_typed_and_prompt_references_are_resolved(self):
        definition = validate_workflow(
            workflow_definition(), TOOL_DEFINITIONS
        )
        inputs = validate_workflow_inputs(
            definition, {"source": "A source passage"}
        )
        prompt = build_workflow_prompt(definition, inputs)

        self.assertIn("Summarize A source passage.", prompt)
        self.assertIn('"text": "A source passage"', prompt)
        with self.assertRaises(WorkflowError):
            validate_workflow_inputs(definition, {})
        with self.assertRaises(WorkflowError):
            validate_workflow_inputs(definition, {"source": 17})
        with self.assertRaises(WorkflowError):
            validate_workflow_inputs(
                definition, {"source": "valid", "unexpected": True}
            )

    def test_referenced_optional_parameters_are_rejected(self):
        invalid = workflow_definition()
        invalid["parameters"][0]["required"] = False

        with self.assertRaises(WorkflowError):
            validate_workflow(invalid, TOOL_DEFINITIONS)

    def test_workflow_persistence_uses_revision_and_tracks_approval_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(
                storage, "DB_PATH", Path(directory) / "agent.sqlite"
            ):
                storage.init_db()
                definition = validate_workflow(
                    workflow_definition(), TOOL_DEFINITIONS
                )
                revision = workflow_revision(definition)
                workflow_id = "workflow-1"
                storage.save_workflow(workflow_id, definition, revision)

                changed = dict(definition, description="Updated description.")
                updated_revision = workflow_revision(changed)
                storage.save_workflow(
                    workflow_id,
                    changed,
                    updated_revision,
                    expected_revision=revision,
                )
                with self.assertRaises(ValueError):
                    storage.save_workflow(
                        workflow_id,
                        definition,
                        revision,
                        expected_revision=revision,
                    )

                conversation_id = storage.create_conversation()
                run_id = "run-1"
                storage.create_workflow_run(
                    run_id,
                    workflow_id,
                    changed["version"],
                    changed,
                    {"source": "input"},
                    conversation_id,
                )
                self.assertEqual(
                    storage.list_recent_workflow_runs()[0][
                        "workflow_name"
                    ],
                    "Summarize a source",
                )
                with self.assertRaisesRegex(ValueError, "still resume"):
                    storage.delete_workflow(workflow_id)
                self.assertTrue(storage.activate_workflow_run(
                    run_id, conversation_id, "execution-1"
                ))
                storage.update_workflow_run(run_id, "waiting_for_approval")
                self.assertTrue(storage.finish_workflow_run_for_execution(
                    "execution-1", approved=True
                ))
                self.assertEqual(
                    storage.get_workflow_run(run_id)["status"],
                    "paused",
                )
                self.assertTrue(storage.activate_workflow_run(
                    run_id, conversation_id, "execution-2"
                ))
                with self.assertRaisesRegex(ValueError, "still resume"):
                    storage.delete_workflow(workflow_id)
                storage.update_workflow_run(run_id, "failed")
                self.assertTrue(storage.delete_workflow(workflow_id))


if __name__ == "__main__":
    unittest.main()
