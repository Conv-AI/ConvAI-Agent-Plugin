# Convai Agent Authoring

Create, edit, review and release [Convai](https://convai.com) conversational agents from Claude Code. Ask Claude to list your agents, write or generate a backstory, pick a voice and language, design narrative sections and triggers, connect existing knowledge documents, and compare or release agent versions.

Some tools return text written by another AI model, not by Claude. Convai runs those models; see [Text written by other AI models](#text-written-by-other-ai-models).

## Install

```text
/plugin marketplace add Conv-AI/ConvAI-Agent-Plugin
/plugin install convai-agent-authoring@convai
/mcp        # convai -> Authenticate
```

Sign in with your Convai account when the browser opens, then approve access. You need a Convai account; create one at https://convai.com.

## Skills

- **agent-inspect**: read-only lookup and summaries of your agents.
- **agent-author**: create, edit, clone or delete agents and their narrative. Asks before every write.
- **agent-version-review**: diff versions, release, promote, roll back or discard draft changes.
- **agent-knowledge**: connect or disconnect existing knowledge bank documents. The hosted connection cannot browse or search your knowledge library, so give the document ID (or pick the document in the [Convai dashboard](https://convai.com/dashboard)); Claude cannot find a document by name alone.

## What the plugin connects to and sends

The plugin contains only skills (Markdown instructions) and one remote MCP server. It runs no local code, hooks or scripts.

- **MCP server**: `https://mcp-api.convai.com/mcp`, operated by Convai. Claude sends tool requests there, including the agent details you ask it to create or change (names, backstories, voice and narrative settings) and identifiers of agents, versions and knowledge documents.
- **Sign-in**: OAuth 2.1 with PKCE through `https://login.convai.com`. Claude identifies itself with its Client ID Metadata Document, so the plugin ships no client ID, key or other credential; Claude stores the issued token.
- **Scopes requested**: `character:read`, `character:write`, `backstory:generate`, `chat-history:read`, `knowledge-bank:read`, `knowledge-bank:write`.
- Changes are written to your Convai account. The plugin cannot upload or delete knowledge documents, run custom functions, or make purchases.

## Text written by other AI models

Most tools read or change your agent's settings. These tools instead pass your request to another AI model, and that model, not Claude, writes the text you get back:

- **Backstory and starter-conversation generation** (`generate_character_backstory`, `generate_starter_conversation`): Convai sends your brief to a large language model from Google (Gemini, on Google Cloud Vertex AI) or OpenAI and returns the text that model writes.
- **Test conversations with an agent** (`talk_to_character`, when your connection has the `character:interact` permission): the agent's reply is written by the language model selected for that agent. Convai offers models from OpenAI, Anthropic, Google and the Llama family; `list_supported_models` shows the ones available to your account.

Convai (Convai Technologies Inc.) operates these services and calls the model providers on its own servers. Your prompts and the generated text are handled under Convai's [Privacy Policy](https://convai.com/privacy-policy).

A generated backstory or starter conversation is not saved to an agent until you approve it. A test conversation is a real conversation turn and counts against your Convai usage.

## Support

support@convai.com · https://convai.com

## License

Proprietary (`LicenseRef-Convai-Proprietary`), Copyright Convai.
