# My AI Agent

**AI doesn't always need to be smarter. Sometimes, it just needs to understand you better.**

People ask AI to correct an essay, explain a lesson, write an email, or plan their day—and often get an answer that is technically reasonable but not what they actually wanted. The problem is frequently not the model's intelligence. It's that the person and the AI are not on the same page.

Most people should not have to learn prompt engineering to get useful results from AI.

**My AI Agent is built around a simple idea: understand the person before instructing the model.**

Instead of immediately sending a broad or incomplete request to an AI model, the agent should help uncover what the person really means, ask a few focused questions when important details are missing, and turn the answers into clear instructions the model can follow.

For example, "Can you correct my essay?" could mean fixing grammar while preserving the student's own voice—or giving detailed feedback against a specific assignment rubric. Those are different jobs. The agent should find out which one the person wants instead of guessing.

## The idea

1. **Understand the intention.** Identify what the person is trying to accomplish, not just the literal words they typed.
2. **Don't assume.** Notice important missing details and ask targeted questions only when the answers could change the result.
3. **Break down ambiguity.** Turn a broad request into smaller, answerable questions instead of overwhelming the user with a long questionnaire.
4. **Translate intent into instructions.** Give the selected AI model the context, preferences, constraints, and desired outcome it needs.
5. **Use the right model for the job.** Everyday tasks often do not need the most powerful or expensive model. Better instructions can help capable, affordable models deliver more useful results.

## Human-like understanding: clarify when it matters

A good human assistant does not blindly act on the first interpretation of a request. They figure out what the person actually wants.

If someone asks, "Can you correct my essay?", the useful response may be: "Would you like me to revise the whole essay, or only point out issues and suggest improvements?" The person might want grammar corrections while keeping their own voice—not a complete rewrite. Those outcomes require different instructions, so the agent should clarify before choosing one.

But clarification should be purposeful, not automatic. If someone asks, "What is 15% of 80?", just answer. There is no meaningful ambiguity to resolve.

**Human-like does not mean talking more. It means understanding when clarification is necessary.**

The agent should ask the smallest number of useful questions needed to get on the same page, then turn the clarified request into a small, well-defined task the model can handle reliably. It should not burden people with unnecessary questions or make simple interactions complicated.

The goal is not to make people better at talking to AI. **The goal is to make AI better at understanding people.**

My AI Agent is designed for everyday AI users—not for developers who want a sophisticated coding agent or another vibe-coding platform. It aims to make ordinary tasks easier for people who use tools like ChatGPT and Gemini but don't want to become prompt-engineering experts.

This is the product direction and guiding philosophy. The application is being developed toward that experience; the features below describe capabilities currently available in the project.

## Current application

My AI Agent is a Python/FastAPI AI assistant with a browser frontend, provider selection, MCP tools, Google integrations, conversation history, usage tracking, and an optional Tauri desktop application.

## Requirements

- macOS
- Python 3.12 (project virtual environment)
- Node.js and npm for Tauri tooling
- Rust toolchain for desktop builds
- API credentials for whichever AI providers and integrations you use

## Web development setup

Create and activate a virtual environment, then install dependencies:

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt

Configure provider credentials in the runtime environment file. See `.env.example` for supported variable names. Never commit credentials.

Start the web application:

    ./scripts/start-web.sh

The development server uses `127.0.0.1:8000`.

## Features

- Streaming AI chat with provider and model selection.
- Conversation history and SQLite persistence.
- MCP tool discovery and execution.
- Google Calendar, Google Tasks, and Gmail integrations.
- User approval workflows for Calendar changes and Gmail sending.
- Local file and document browsing.
- Usage tracking.
- Optional Tauri desktop packaging.

Conversation titles are short summaries of each chat and update as the discussion develops. Empty drafts are not saved, so refreshing the page does not create blank history entries. Scroll **Recent** to reopen a conversation; on a phone, use **History**.

See [the feature guide](docs/FEATURE_GUIDE.md) for implementation locations.

## Image Attachments and Vision Support

### Application upload limits

Per chat message:

- Maximum 4 images.
- Maximum 6 MB per image.
- Maximum 16 MB combined.
- Supported formats: PNG, JPEG, and WEBP.
- Images are stored with the conversation in SQLite.

There is no application-enforced daily image-upload limit. Providers may impose separate quotas, token limits, image-size limits, and model-specific restrictions.

### Vision behavior

Images are sent directly to the selected model as data URLs in an OpenAI-compatible multimodal message format.

Vision-capable models can interpret image contents alongside the user's text. Text-only models cannot interpret images; the application checks model capability and rejects unsupported image requests.

There is no automatic image-to-text fallback. The application does not first send images to a separate vision service to generate descriptions for a text-only model.

## Files, tools, and free models

**Files** opens My AI Agent Documents. Select a folder to browse it or a file to preview it. Use **Attach text to chat** to send extracted text from one document with your next message. The selected model provider receives that text. Use **Download original** to open the actual file in an app, including formats that do not have a text preview. **Tools** groups related actions together. Expand a group to enable or disable it, or expand an individual operation to inspect its parameters and try it. The chat picker uses the same groups and respects disabled operations.

The provider picker’s **Find new provider…** checks the Models.dev directory for explicitly free text-chat models with zero listed input and output prices. Built-in providers can be selected directly. External listings link to the provider and require checking their terms.

Kilo Gateway and OpenCode can be added from their discovery cards. Choose **Add provider** for the official setup link and the key variable to set in the server’s `.env`. Restart the app after saving the key. The provider then appears in the chat picker and loads models listed as free in the directory. Confirm free eligibility with the provider before using it.

Each provider card names a representative free model, its practical strengths, and its usage limits. The finder chooses the best model-and-quota combination for each provider. Tool calling, reasoning, image input and long context make up 60% of the ranking; daily allowance makes up 40%, with diminishing returns up to 1,000 requests per day. Where a token cap also applies, the estimate assumes 2,000 tokens per request and uses the tighter limit. Gemini figures are app reference values; check the linked provider page for your account. Providers without a comparable daily cap appear separately, ordered by capabilities.

**Check for free models…** checks the selected provider: Groq’s Free Plan limits, Google’s Gemini free-tier pricing, or OpenRouter’s zero-price chat catalog. For connected Groq and Gemini accounts, results must also appear in the account’s model list. Free-tier eligibility depends on the account plan. Manual model choices outside the verified free list are labeled **check pricing**.

**Default (best available)** automatically resolves to the highest-ranked free model on the selected connected provider. The practical ranking favors tool calling, image input, project recommendations, then context length up to 131,072 tokens and recency where available. Manual selection overrides the default for the session.

Open **Connect an API key** for official provider links and the matching environment variable. The in-app connection form keeps a key temporary by default; on macOS, select **Remember this API key in macOS Keychain** to persist it. Alternatively, save the key in the server’s local `.env` file and restart the app. Packaged installations use the app’s data directory for this file.

## Experimental GitHub issue coding (local development only)

See [the coding mode guide](docs/CODING_MODE.md). The first version uses the configured Gemini 3.5 Flash-Lite account to retrieve an open issue, inspect and edit a committed source snapshot in a local isolated Docker worker, run checks and produce a reviewable patch. It is opt-in and does not apply patches, commit, push, or restart the live application. Docker setup and an explicitly authorized local coding session are required.

## Testing

After installing the project requirements, run the checks with Node.js 22 on your PATH.

    .venv/bin/python scripts/check.py

GitHub Actions runs the same command on pushes and pull requests. It checks Python and browser JavaScript syntax and runs the unit tests in `tests/` with a temporary application data directory. Add new unit tests in files named `test_*.py`. An empty suite fails the check.

For a live MCP integration smoke test, use the project environment to discover tools and call the current-time tool.

    .venv/bin/python test_mcp.py

## Developer documentation

Start with [AGENTS.md](AGENTS.md) for universal contributor and coding-agent instructions, then read [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) for durable project context. The [`scripts/export_ai_context.py`](scripts/export_ai_context.py) exporter, described in `PROJECT_CONTEXT.md`, can prepare a reviewed, committed-document context packet for a chat model.

- [Documentation index](docs/README.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Repository map](docs/REPOSITORY_MAP.md)
- [Function index](docs/FUNCTION_INDEX.md)
- [Dependency map](docs/DEPENDENCY_MAP.md)
- [Data flow](docs/DATA_FLOW.md)
- [Feature guide](docs/FEATURE_GUIDE.md)
- [Cleanup audit](docs/CLEANUP_AUDIT.md)
- [Development log](docs/DEVELOPMENT_LOG.md)

Regenerate the repository indexes after source changes:

    .venv/bin/python scripts/generate_code_map.py

Never commit `.env`, OAuth tokens, local databases, pending-action files, or personal data.

## Contributing

See [Contributing](CONTRIBUTING.md) for issue reports, branches, checks, and pull requests.

The Calculations tool handles sums, averages, division, percentages, and common length, mass, and time conversions using decimal arithmetic.
