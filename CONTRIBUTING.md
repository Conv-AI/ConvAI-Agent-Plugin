# Contributing

This repository holds one Convai plugin, packaged for each supported AI app. Creating and managing
Convai agents is its core. Add workflows for a game engine or another tool as skills in this plugin,
not as a separate plugin.

This repository is public. Keep credentials, customer data, internal links and non-production
endpoints out of files, commits and pull requests.

## Where changes go

| Change | Location |
| --- | --- |
| Skill instructions | `shared/skills/<skill>/` |
| Platforms that receive a skill | `shared/skill-targets.json` |
| Starter prompts and review scenarios | `shared/review-cases.json` |
| Listing text, icons and version | `packages/<platform>/` |
| MCP server URL and sign-in settings | The MCP file in `packages/<platform>/` |
| Claude Code and Cursor marketplace entries | `.claude-plugin/` and `.cursor-plugin/` |
| MCP tools and their behavior | The hosted Convai MCP service, not this repository |

Do not edit `packages/*/skills/`. The build replaces those folders with copies from `shared/skills/`.

## Add or change a skill

1. Create or edit `shared/skills/<skill>/SKILL.md`. The `name` in its frontmatter must match the
   folder name, and the `description` can have up to 1,024 characters.
2. Use only tools that the hosted MCP server offers. Ask for confirmation before any step that
   changes a user's data.
3. If the skill does not suit every platform, list the ones that should receive it in
   `shared/skill-targets.json`. Skills not listed there go to every platform.

   ```json
   {
     "example-engine-setup": ["openai", "claude"]
   }
   ```

   The platform names are `openai`, `claude`, `grok-bot` and `antigravity`.
4. Run `python3 scripts/build.py` and commit the generated copies with your change.
5. Describe the change under `Unreleased` in `CHANGELOG.md`.

### Skills that run local programs

Agent authoring must keep working on the web, without a game engine or other local software.

- Put local steps in their own skill, and have it check that the required software is available.
- Do not set `requires_local_executor` in the OpenAI package. It marks the whole plugin as desktop-only.
- OpenAI treats [plugins that call local programs](https://developers.openai.com/plugins/deploy/desktop-only)
  as desktop-only. Ask a maintainer to confirm how the listing will be affected before adding such a
  skill to the `openai` platform.

## Check your change

Use Python 3.10 or later and the Claude Code CLI. From the repository root, run:

```bash
python3 scripts/build.py
python3 scripts/validate.py
python3 -m unittest discover -s tests
claude plugin validate packages/claude --strict
claude plugin validate .
```

If you changed the Antigravity package and have its CLI, also run
`agy plugin validate --strict packages/antigravity`. CI does not run this check.

CI also checks tool names in skills against the MCP catalog when it has access to it. Pull requests
from forks skip that check.

## Open a pull request

Branch from `main` and open the pull request against `main`. Say what changed, why, and how you tested
it. A code owner reviews every change.

## Release

Convai maintainers handle releases. Merging a pull request does not update the ChatGPT listing.

1. Set the same new version in every package manifest and in `.claude-plugin/marketplace.json`.
   `scripts/validate.py` fails if they differ. Move the `Unreleased` notes under that version.
2. After the pull request merges, build the archives with `python3 scripts/build.py --zip` and check
   the contents of each ZIP in `dist/`.
3. Push a `v<version>` tag. CI creates a GitHub release with the ZIPs.
4. Submit the matching ZIP to each plugin directory that needs an update. Update the existing listing;
   do not create a second one. A GitHub release does not publish to a directory.

For the OpenAI listing, follow the
[submission guide](https://developers.openai.com/plugins/deploy/submission). If only skills or listing
text changed, publish the metadata and skills without an MCP update. Publishing an MCP update makes
users who signed in with OAuth reconnect.
