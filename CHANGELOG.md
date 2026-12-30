# Changelog

## Unreleased

## 0.4.0

- The OpenAI package uses its published ID, `convai-character-authoring`, again. The 0.3.0 rename was never published there. Other packages keep `convai-agent-authoring`.
- The OpenAI package declares its sign-in endpoints and uses a client ID metadata document (CIMD), matching the published ChatGPT connection. OpenAI requires the endpoints in every upload.
- The plugin display name is now "Convai" instead of "Convai Agent Authoring". The plugin ID and install commands are unchanged. The ChatGPT listing keeps its old name until an update is published.
- `shared/skill-targets.json` can limit a skill to selected platforms. No skill is limited yet, so package contents are unchanged.
- Added `CONTRIBUTING.md` with the repository layout, skill workflow, checks and release steps.
- Antigravity package (`packages/antigravity`): native `plugin.json` with the Marketplace listing fields, the four skills, a logo, a listing README and `mcp_config.json` with the static OAuth client `antigravity` (Convai Auth has no dynamic client registration). Not submitted to the Antigravity Marketplace yet; `scripts/build.py --zip` now also writes `convai-agent-authoring-antigravity-<version>.zip`.

## 0.3.0

- Plugin ID renamed from `convai-character-authoring` to `convai-agent-authoring` in every package (OpenAI, Claude Code, Grok Bot) and both marketplaces; release ZIPs are now `convai-agent-authoring-<platform>-<version>.zip`. Claude Code users reinstall with `/plugin install convai-agent-authoring@convai`. The ChatGPT listing was approved under the old ID, so check the portal accepts the renamed package before publishing.
- Grok Bot package (`packages/grok-bot`): `.cursor-plugin/plugin.json` (Cursor plugin format, which Grok Bot installs), skills, logo and a root `mcp.json` with the static OAuth client `grok-bot`.
- The Grok Bot package is licensed Apache-2.0 (`packages/grok-bot/LICENSE`), because the Cursor marketplace only lists open-source plugins; the OpenAI and Claude packages stay proprietary.
- `.cursor-plugin/marketplace.json` at the repo root lists `packages/grok-bot`, so Cursor and Grok Bot marketplace submissions find the plugin from the repository link.

## 0.2.9

Approved and published in the ChatGPT plugin directory (2026-10-27). Versions 0.2.0-0.2.8 were OpenAI submission candidates built outside this repository; this release brings the approved package back here.

- Listing and skills use agent terminology: skills are now `agent-inspect`, `agent-author`, `agent-version-review` and `agent-knowledge`; display name "Convai Agent Authoring". The plugin ID and MCP tool names are unchanged.
- Knowledge: hosted OAuth cannot list the knowledge library, so skills read associations from `get_character` and link only known authorized document IDs.
- Skills keep the selected `workspace_id` on every call that accepts it, pass expected draft revision IDs for discard, revert and fork, and stop rather than fall back to Personal when a narrative tool lacks Workspace support.
- External MCP server tools are no longer referenced: the hosted MCP server disables them.
- `mcp.json` declares OAuth with the provided public client `chatgpt` for the OpenAI package.
- `plugin.json` carries the OpenAI release notes. Review-portal metadata (test cases with fixture names, demo recording, reviewer prerequisites) stays in the portal; shared/review-cases.json keeps the five positive and three negative scenarios without fixture details.
- The Claude package and marketplace move to the same version and skills.

## 0.1.5

- Add general-audience authoring, safeguard preservation, untrusted-content handling and data-minimization instructions to the shared skills.
- Apply safety checks to cloning and version activation, and explain downstream effects of function and external-server associations.
- Make automatic asset/Experience creation opt-in in the authoring workflow and make release promotion explicit.
- Clarify listing scope, add safety-focused review cases and preserve additional regression scenarios. Cases are unexecuted until tested against a review account.
- Document backend and submission verification still needed. Skill changes do not implement server-side policy enforcement or guarantee approval.

## 0.1.4

- Skill descriptions and prose no longer say "MCP" or "model" ("external tool servers", "response settings"); tool names are unchanged.

## 0.1.3

- OpenAI subtitle is "Build Convai game characters" ("AI characters" read as a reference to another AI platform); dropped the `conversational-ai` keyword.

## 0.1.2

- OpenAI listing text no longer names models or agents: new About text, plain description, and skill descriptions say "response settings" instead of "model".

## 0.1.1

OpenAI review fixes.

- OpenAI listing category is now Developer Tools; the About text leads with the plugin's purpose and states its limits.
- `character-author` no longer mentions `test_function`; production MCP does not expose function execution.

## 0.1.0

First submission candidate.

- Skills: `character-inspect`, `character-author`, `character-version-review`, `knowledge-association`.
- MCP: `https://mcp-api.convai.com/mcp` (OAuth 2.1 via `https://login.convai.com`).
- Scopes requested: `character:read`, `character:write`, `backstory:generate`, `chat-history:read`, `knowledge-bank:read`, `knowledge-bank:write` (conditional on character writes that touch knowledge associations).
- Record at release: MCP image digest, catalog version, Auth release, client versions tested.
