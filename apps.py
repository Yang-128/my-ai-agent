"""App-level capability registry for built-in and MCP-backed integrations."""

APP_DEFINITIONS = {
    "calculations": {
        "name": "Calculations",
        "description": "Exact-decimal calculations, percentages, and unit conversions.",
    },
    "google_calendar": {
        "name": "Google Calendar",
        "description": "Search, inspect, and propose changes to calendar events.",
    },
    "google_tasks": {
        "name": "Google Tasks",
        "description": "Find task lists and tasks, then prepare task changes for approval.",
    },
    "gmail": {
        "name": "Gmail",
        "description": "Search and read messages, and prepare email for approval.",
    },
    "web": {
        "name": "Web",
        "description": "Search the web and retrieve public webpages.",
    },
    "local_files": {
        "name": "Local files",
        "description": "Find and read files in the user's local workspace.",
    },
    "documents": {
        "name": "Documents",
        "description": "Create documents in the user's documents folder.",
    },
    "writing": {
        "name": "Writing",
        "description": "Summarize source material and draft text from explicit instructions.",
    },
    "conversation_memory": {
        "name": "Conversation memory",
        "description": "Search and retrieve the user's previous conversations.",
    },
    "system": {
        "name": "System",
        "description": "Read the current local time and system information.",
    },
    "other": {
        "name": "Other connected capabilities",
        "description": "Capabilities not yet assigned to a supported app.",
    },
}

_APP_TOOL_NAMES = {
    "calculations": {"calculate_decimal", "summarize_decimal_rows"},
    "google_calendar": {
        "create_calendar_events",
        "search_calendar_events",
        "get_calendar_event_details",
        "update_calendar_event",
        "delete_calendar_event",
    },
    "google_tasks": {
        "list_google_task_lists",
        "propose_google_task_change",
        "search_google_tasks",
    },
    "gmail": {
        "search_gmail_messages",
        "get_gmail_message",
        "get_gmail_thread",
        "send_gmail_message",
    },
    "web": {"web_search", "web_fetch"},
    "local_files": {
        "read_text_file",
        "mac_list_files",
        "mac_search_files",
        "mac_read_file",
        "mac_search_file_contents",
    },
    "documents": {"mac_create_document"},
    "writing": {"summarize_text", "draft_text"},
    "conversation_memory": {
        "search_conversations",
        "get_conversation_history",
    },
    "system": {"get_current_time", "mac_get_system_info"},
}

_APPROVAL_REQUIRED = {
    "create_calendar_events",
    "update_calendar_event",
    "delete_calendar_event",
    "propose_google_task_change",
    "send_gmail_message",
    "mac_create_document",
}


def _tool_name(name):
    return name.removeprefix("mcp_").removeprefix("app_")


def app_id_for_tool(name):
    normalized = _tool_name(name)
    for app_id, tool_names in _APP_TOOL_NAMES.items():
        if normalized in tool_names:
            return app_id
    return "other"


def capability_id_for_tool(name):
    normalized = _tool_name(name)
    return f"{app_id_for_tool(name)}.{normalized}"


def capability_requires_approval(name):
    return _tool_name(name) in _APPROVAL_REQUIRED


def get_app_catalog(tool_definitions):
    capabilities_by_app = {app_id: [] for app_id in APP_DEFINITIONS}
    seen_capabilities = set()

    for tool in tool_definitions:
        function = tool.get("function", {})
        name = function.get("name", "")
        if not name:
            continue

        app_id = app_id_for_tool(name)
        normalized = _tool_name(name)
        capability_id = capability_id_for_tool(name)
        if capability_id in seen_capabilities:
            continue
        seen_capabilities.add(capability_id)
        capabilities_by_app[app_id].append({
            "id": capability_id,
            "name": normalized.replace("_", " "),
            "tool_name": name,
            "description": function.get("description", ""),
            "input_schema": function.get("parameters", {}),
            "output_schema": {"type": "string"},
            "requires_approval": capability_requires_approval(name),
            "workflow_supported": app_id != "other",
        })

    return [
        {
            "id": app_id,
            **definition,
            "capabilities": capabilities_by_app[app_id],
        }
        for app_id, definition in APP_DEFINITIONS.items()
        if capabilities_by_app[app_id]
    ]


def get_app_owned_tool_definitions():
    return [
        {
            "type": "function",
            "function": {
                "name": "app_summarize_text",
                "description": (
                    "Summarize supplied source text while preserving its "
                    "important facts, dates, and constraints."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "text": {
                            "type": "string",
                            "description": "Source material to summarize.",
                        },
                        "focus": {
                            "type": "string",
                            "description": "Optional focus for the summary.",
                        },
                    },
                    "required": ["text"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "app_draft_text",
                "description": (
                    "Draft text from supplied source material and explicit "
                    "instructions without sending or publishing it."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "source": {
                            "type": "string",
                            "description": "Source material for the draft.",
                        },
                        "instructions": {
                            "type": "string",
                            "description": "What the draft should accomplish.",
                        },
                        "audience": {
                            "type": "string",
                            "description": "Intended audience, if known.",
                        },
                        "tone": {
                            "type": "string",
                            "description": "Requested tone, if known.",
                        },
                    },
                    "required": ["source", "instructions"],
                    "additionalProperties": False,
                },
            },
        },
    ]
