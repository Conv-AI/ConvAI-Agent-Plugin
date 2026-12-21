# Convai Agent Authoring

Create, edit, review and release [Convai](https://convai.com) conversational agents from Antigravity. Ask the agent to list your Convai agents, write or generate a backstory, pick a voice and language, design narrative sections and triggers, connect existing knowledge documents, and compare or release agent versions.

## Setup

You need a Convai account; create one at https://convai.com. When the `convai` server first connects, Antigravity opens your browser. Sign in with your Convai account, review the requested access and approve it. No API key or local server is needed.

## Skills

- **agent-inspect**: read-only lookup and summaries of your agents.
- **agent-author**: create, edit, clone or delete agents and their narrative. Asks before every write.
- **agent-version-review**: diff versions, release, promote, roll back or discard draft changes.
- **agent-knowledge**: connect or disconnect existing knowledge bank documents. The hosted connection cannot browse or search your knowledge library, so give the document ID (or pick the document in the [Convai dashboard](https://convai.com/dashboard)); the agent cannot find a document by name alone.

## Example requests

- "List my Convai agents and summarize each one in a sentence."
- "Create a Convai agent named Captain Mira, a retired starship pilot who runs a spaceport cafe."
- "What changed in my agent's draft since the last released version?"

## What the plugin connects to and sends

The plugin contains only skills (Markdown instructions) and one remote MCP server. It runs no local code, hooks or scripts.

- **MCP server**: `https://mcp-api.convai.com/mcp`, operated by Convai. Antigravity sends tool requests there, including the agent details you ask it to create or change (names, backstories, voice and narrative settings) and identifiers of agents, versions and knowledge documents.
- **Sign-in**: OAuth 2.1 with PKCE through `https://login.convai.com`, using the public client `antigravity`. The plugin holds no credentials; Antigravity stores the issued token.
- Changes are written to your Convai account. The plugin cannot upload or delete knowledge documents, run custom functions, or make purchases.

## Text written by other AI models

Most tools read or change your agent's settings. These tools instead pass your request to another AI model, and that model, not the Antigravity agent, writes the text you get back:

- **Backstory and starter-conversation generation** (`generate_character_backstory`, `generate_starter_conversation`): Convai sends your brief to a large language model from Google (Gemini, on Google Cloud Vertex AI) or OpenAI and returns the text that model writes.
- **Test conversations with an agent** (`talk_to_character`, when your connection has the `character:interact` permission): the agent's reply is written by the language model selected for that agent. Convai offers models from OpenAI, Anthropic, Google and the Llama family; `list_supported_models` shows the ones available to your account.

Convai (Convai Technologies Inc.) operates these services and calls the model providers on its own servers. Your prompts and the generated text are handled under Convai's [Privacy Policy](https://convai.com/privacy-policy).

A generated backstory or starter conversation is not saved to an agent until you approve it. A test conversation is a real conversation turn and counts against your Convai usage.

## Support

support@convai.com · https://forum.convai.com

## License

Proprietary (`LicenseRef-Convai-Proprietary`), Copyright Convai.
