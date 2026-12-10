# Connect an Unreal project on Windows

Run `scripts/unreal.py` from the installed skill with Python 3.11+ or UE 5.8's bundled Python. Quote the full `.uproject` path. For background work, use the assigned private launch environment on every start or restart. Offscreen rendering alone does not isolate dialogs.

## Project and SDK

| Command | When to use it |
|---|---|
| `list` | Find open projects. If Windows blocks process inspection, request that permission for this command. |
| `create "<project>"` | Create a Blueprint project in the user's chosen empty location. |
| `status "<project>"` | Identify the selected editor, SDK and native setup capabilities. A custom engine can be supplied with `--engine`. |
| `install-sdk "<project>"` | Install the supported SDK with the editor closed. Ask before replacing an existing incompatible SDK. |
| `enable-plugins "<project>" --enable-plugin NAME` | Enable an installed dependency in a closed project. The option also works with `create`. |
| `connect "<project>"` | Open or reuse that editor, verify its listener, and read QuickStart. |

For a specific SDK release, compare status with the requested version. For “latest,” check the [official releases](https://github.com/Conv-AI/Convai-UnrealEngine-SDK-V4/releases). Use `--require-release` for the helper's supported version or `--cloud-avatars` when cloud import is needed.

## Connect and author

Use `setup-codex "<project>"` on a closed project for persistent setup when `nativeCodexSetup` is available. The SDK handles plugin enablement and port selection. Keep fixed ports intact. On older builds, `connect` can start a session server. Persistent setup is in **Convai Settings → Set Up AI Coding (MCP) → Codex**. For a running editor without a route, use its returned Cmd command. Let the user save and restart an editor they already had open. After reconnecting, verify that the requested plugin or toolset loaded in that project.

`skills "<project>" --skill "<class path>"` reads instructions from the live catalog. Repeat `--skill` as needed. `call "<project>" list_toolsets` discovers native tools. Check the advertised schema before calling one.

### Inside the running editor

Create new maps with the Unreal level tool or the editor Python API, `unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level("/Game/<map>")`. Use `new_level_from_template` for a template. Protect existing work before replacing the active level. Verify the named map on disk, place the requested actors, save, and reopen it to check their placement. Derive navigation bounds from the walkable area.

For downloaded Bridge content, check the configured library or the user's Documents/Megascans Library. Match the asset name and type in Downloaded/UAssets metadata to its installed files. Bridge exposes its export queue through the reflected `/Script/Bridge.BrowserBinding:ExportDataToMSPlugin` function via `call_method`. Use the installed importer's schema and verify the package and dependencies actually loaded.

## If the editor stops responding

If `status` reports `editorProgress`, Unreal is preparing assets. Let `connect` wait. It can extend the wait while recent compilation continues. A missing repair token by itself does not identify a dialog.

Check the selected editor's status and startup log. **Convai MetaHuman Animations** comes from the Convai plugin. Identify its installation. Yes retargets and saves animations for this project's skeleton. Shared installations affect other projects. No skips repair for this startup. Leave open waits. If the user has not already decided for this run and installation, ask and continue independent work. Never carry consent across runs.

For an answer listed in `animationRepairCliChoices`, run `answer-animation-repair "<project>" --prompt "<token>" --choice yes` or use `--choice no`. Use this occurrence's `animationRepairPrompt` token. If repair is still running, repeat the same command for the saved and failed counts. Older SDKs may require the native dialog.

## Runtime sign-in

Workspace sign-in enables hosted authoring. For speech, check the project's Convai account when Unreal opens. If needed, invite the user to click **Sign in** in the Convai window. Continue independent scene work while they sign in. Bind the intended character ID and verify a real reply in Play. Keep credentials in the native sign-in flow.
