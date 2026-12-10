"""Validated saved-workflow definitions and chat instructions."""

import hashlib
import json
import math
import re

from apps import get_app_catalog


WORKFLOW_VERSION = 1
MAX_WORKFLOWS = 100
MAX_STEPS = 20
MAX_PARAMETERS = 20
ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")
INPUT_REFERENCE = re.compile(r"\{\{input\.([a-z][a-z0-9_-]{0,39})\}\}")


class WorkflowError(ValueError):
    pass


class WorkflowConflict(WorkflowError):
    pass


def _json_value_matches(value, schema):
    if not isinstance(schema, dict):
        return False
    expected = schema.get("type")
    if expected == "object":
        if not isinstance(value, dict):
            return False
        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            return False
        if schema.get("additionalProperties") is False and set(value) - set(properties):
            return False
        required = schema.get("required", [])
        if not isinstance(required, list) or set(required) - set(value):
            return False
        return all(
            key not in properties
            or _json_value_matches(item, properties[key])
            for key, item in value.items()
        )
    if expected == "array":
        return (
            isinstance(value, list)
            and isinstance(schema.get("items"), dict)
            and all(_json_value_matches(item, schema["items"]) for item in value)
        )
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return type(value) is bool
    if expected == "integer":
        return type(value) is int
    if expected == "number":
        return type(value) in {int, float} and math.isfinite(value)
    if expected == "null":
        return value is None
    return False


def _validate_schema_value(value, schema):
    if not _json_value_matches(value, schema):
        raise WorkflowError("Workflow inputs do not match the capability schema.")
    if "enum" in schema and value not in schema["enum"]:
        raise WorkflowError("Workflow input is not an allowed capability value.")
    if isinstance(value, str):
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            raise WorkflowError("Workflow input exceeds the capability limit.")
        if "minLength" in schema and len(value) < schema["minLength"]:
            raise WorkflowError("Workflow input is below the capability limit.")
    if type(value) in {int, float}:
        if "minimum" in schema and value < schema["minimum"]:
            raise WorkflowError("Workflow input is below the capability limit.")
        if "maximum" in schema and value > schema["maximum"]:
            raise WorkflowError("Workflow input exceeds the capability limit.")


def capability_lookup(tool_definitions):
    result = {}
    for app in get_app_catalog(tool_definitions):
        for capability in app["capabilities"]:
            result[capability["id"]] = {
                **capability,
                "app_id": app["id"],
                "app_name": app["name"],
            }
    return result


def validate_workflow(payload, tool_definitions):
    if (
        not isinstance(payload, dict)
        or set(payload) != {
            "version", "name", "description", "parameters", "steps"
        }
        or type(payload["version"]) is not int
        or payload["version"] != WORKFLOW_VERSION
    ):
        raise WorkflowError("Invalid workflow format.")

    name = payload["name"]
    description = payload["description"]
    parameters = payload["parameters"]
    steps = payload["steps"]
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name.strip()) > 80
        or not isinstance(description, str)
        or len(description) > 500
    ):
        raise WorkflowError("Invalid workflow name or description.")
    if (
        not isinstance(parameters, list)
        or len(parameters) > MAX_PARAMETERS
        or not isinstance(steps, list)
        or not steps
        or len(steps) > MAX_STEPS
    ):
        raise WorkflowError("A workflow must contain between 1 and 20 steps.")

    parameter_ids = set()
    clean_parameters = []
    for parameter in parameters:
        if (
            not isinstance(parameter, dict)
            or set(parameter) != {"id", "label", "type", "required"}
            or not isinstance(parameter["id"], str)
            or not ID_PATTERN.fullmatch(parameter["id"])
            or parameter["id"] in parameter_ids
            or not isinstance(parameter["label"], str)
            or not parameter["label"].strip()
            or len(parameter["label"].strip()) > 80
            or not isinstance(parameter["type"], str)
            or parameter["type"] not in {"string", "integer", "number", "boolean"}
            or type(parameter["required"]) is not bool
        ):
            raise WorkflowError("Invalid workflow parameter.")
        parameter_ids.add(parameter["id"])
        clean_parameters.append({
            "id": parameter["id"],
            "label": parameter["label"].strip(),
            "type": parameter["type"],
            "required": parameter["required"],
        })

    capabilities = capability_lookup(tool_definitions)
    step_ids = set()
    prior_steps = {}
    clean_steps = []
    referenced_parameters = set()
    for step in steps:
        if (
            not isinstance(step, dict)
            or set(step) != {
                "id", "capability_id", "instruction",
                "depends_on", "inputs", "mappings",
            }
            or not isinstance(step["id"], str)
            or not ID_PATTERN.fullmatch(step["id"])
            or step["id"] in step_ids
        ):
            raise WorkflowError("Invalid workflow step.")

        capability_id = step["capability_id"]
        capability = capabilities.get(capability_id)
        instruction = step["instruction"]
        dependencies = step["depends_on"]
        inputs = step["inputs"]
        mappings = step["mappings"]
        if capability is None or not capability["workflow_supported"]:
            raise WorkflowError("Unknown or unsupported workflow capability.")
        if (
            not isinstance(instruction, str)
            or not instruction.strip()
            or len(instruction) > 2000
            or not isinstance(dependencies, list)
            or any(not isinstance(item, str) for item in dependencies)
            or not isinstance(inputs, dict)
            or not isinstance(mappings, dict)
        ):
            raise WorkflowError("Invalid workflow step instructions or inputs.")
        if len(dependencies) != len(set(dependencies)):
            raise WorkflowError("Workflow dependencies must be unique.")

        instruction_references = INPUT_REFERENCE.findall(instruction)
        for reference in instruction_references:
            if reference not in parameter_ids:
                raise WorkflowError("Workflow instruction references an unknown input.")
        referenced_parameters.update(instruction_references)
        if "{{input." in instruction and not INPUT_REFERENCE.search(instruction):
            raise WorkflowError("Invalid workflow input reference.")

        if any(dependency not in step_ids for dependency in dependencies):
            raise WorkflowError(
                "Workflow dependencies must reference earlier steps."
            )

        schema = capability["input_schema"]
        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            raise WorkflowError("Capability input schema is invalid.")
        if set(inputs) - set(properties) or set(mappings) - set(properties):
            raise WorkflowError("Workflow contains an unknown capability input.")

        clean_inputs = {}
        for field, value in inputs.items():
            field_schema = properties[field]
            if not isinstance(field_schema, dict):
                raise WorkflowError("Capability input schema is invalid.")
            if isinstance(value, str) and "{{input." in value:
                references = INPUT_REFERENCE.findall(value)
                if not references or any(ref not in parameter_ids for ref in references):
                    raise WorkflowError("Workflow input references an unknown parameter.")
                referenced_parameters.update(references)
                if field_schema.get("type") != "string":
                    raise WorkflowError(
                        "Workflow parameters can only fill string capability inputs."
                    )
            else:
                _validate_schema_value(value, field_schema)
            clean_inputs[field] = value

        clean_mappings = {}
        for field, mapping in mappings.items():
            if (
                field in inputs
                or not isinstance(mapping, dict)
                or set(mapping) != {"from_step"}
                or not isinstance(mapping["from_step"], str)
                or mapping["from_step"] not in dependencies
            ):
                raise WorkflowError("Invalid workflow output mapping.")
            source_step = prior_steps.get(mapping["from_step"])
            if (
                source_step is None
                or source_step["output_type"] != "string"
                or properties[field].get("type") != "string"
            ):
                raise WorkflowError(
                    "Workflow output mappings require compatible string outputs."
                )
            clean_mappings[field] = {"from_step": mapping["from_step"]}

        step_id = step["id"]
        step_ids.add(step_id)
        prior_steps[step_id] = {
            "capability_id": capability_id,
            "output_type": capability["output_schema"].get("type"),
        }
        clean_steps.append({
            "id": step_id,
            "capability_id": capability_id,
            "instruction": instruction.strip(),
            "depends_on": list(dependencies),
            "inputs": clean_inputs,
            "mappings": clean_mappings,
        })

    if any(
        parameter["id"] in referenced_parameters
        and not parameter["required"]
        for parameter in clean_parameters
    ):
        raise WorkflowError(
            "Workflow inputs referenced by steps must be required."
        )

    return {
        "version": WORKFLOW_VERSION,
        "name": name.strip(),
        "description": description.strip(),
        "parameters": clean_parameters,
        "steps": clean_steps,
    }


def workflow_revision(definition):
    serialized = json.dumps(
        definition, sort_keys=True, ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def validate_workflow_inputs(definition, inputs):
    if not isinstance(inputs, dict):
        raise WorkflowError("Workflow inputs must be an object.")
    parameters = {parameter["id"]: parameter for parameter in definition["parameters"]}
    if set(inputs) - set(parameters):
        raise WorkflowError("Unknown workflow input.")
    clean = {}
    for parameter_id, parameter in parameters.items():
        if parameter_id not in inputs:
            if parameter["required"]:
                raise WorkflowError(
                    f"Provide a value for {parameter['label']}."
                )
            continue
        value = inputs[parameter_id]
        expected = parameter["type"]
        valid = (
            isinstance(value, str) if expected == "string"
            else type(value) is int if expected == "integer"
            else type(value) in {int, float} and math.isfinite(value)
            if expected == "number"
            else type(value) is bool
        )
        if not valid:
            raise WorkflowError(
                f"Invalid value for workflow input {parameter['label']}."
            )
        if isinstance(value, str) and len(value) > 4000:
            raise WorkflowError("Workflow input is too long.")
        clean[parameter_id] = value
    return clean


def workflow_apps(definition, tool_definitions):
    capabilities = capability_lookup(tool_definitions)
    return sorted({
        capabilities[step["capability_id"]]["app_id"]
        for step in definition["steps"]
    })


def build_workflow_prompt(definition, inputs):
    def replace_reference(match):
        return str(inputs[match.group(1)])

    lines = [
        f"Run the saved workflow: {definition['name']}.",
        "Follow the declared steps in dependency order. Use only the "
        "capabilities listed below. Existing chat approval cards and "
        "confirmation requirements still apply; never bypass them.",
        "If resuming, use conversation history to avoid repeating steps "
        "that already completed, then continue with the first incomplete step.",
    ]
    if definition["description"]:
        lines.append("Workflow purpose: " + definition["description"])
    for step in definition["steps"]:
        instruction = INPUT_REFERENCE.sub(replace_reference, step["instruction"])
        lines.extend([
            f"\nStep {step['id']} (capability {step['capability_id']}):",
            instruction,
        ])
        if step["inputs"]:
            arguments = {
                key: INPUT_REFERENCE.sub(replace_reference, value)
                if isinstance(value, str) else value
                for key, value in step["inputs"].items()
            }
            lines.append("Use these capability inputs where applicable: " + json.dumps(
                arguments, ensure_ascii=False
            ))
        for field, mapping in step["mappings"].items():
            lines.append(
                f"Set input {field} from the complete result of prior step "
                f"{mapping['from_step']}."
            )
        if step["depends_on"]:
            lines.append("Depends on: " + ", ".join(step["depends_on"]) + ".")
    return "\n".join(lines)
