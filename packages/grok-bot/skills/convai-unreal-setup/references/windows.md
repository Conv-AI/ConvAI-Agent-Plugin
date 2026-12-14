# Connect an Unreal project on Windows

Run `scripts/unreal.py` from the installed skill with Python 3.11+ or the selected engine's bundled Python. Quote the full `.uproject` path. For background work, use the assigned private launch environment on every start or restart. Offscreen rendering alone does not isolate dialogs.

## Project and SDK

| Command | When to use it |
|---|---|
| `list` | Find open projects. If Windows blocks process inspection, request that permission for this command. |
| `create "<project>"` | Create a Blueprint project in the user's chosen empty location. Pass `--engine-version 5.9` for UE 5.9. Without a version, the helper uses the supplied `--engine` installation or defaults to 5.8. |
| `sdk-options "<project>"` | Check the project and engine Plugins folders, including Marketplace. Only when missing, look up compatible [GitHub releases](https://github.com/Conv-AI/Convai-UnrealEngine-SDK-V4/releases). |
| `status "<project>"` | Recheck local installation and editor state. Supply `--engine` for custom engines. |
| `install-sdk "<project>" --github TAG` | After the user chooses GitHub, use the returned release tag. The helper verifies the download and installs into the closed project's Plugins folder. |
| `enable-plugins "<project>" --enable-plugin NAME` | Enable an installed dependency in a closed project. The option also works with `create`. |
| `connect "<project>"` | Open or reuse that editor, verify its listener, and read QuickStart. |

Reuse a compatible installation. If an existing copy is incompatible, explain why and ask before changing anything.

If missing, offer [Fab](https://www.fab.com/listings/ba3145af-d2ef-434a-8bc3-f3fa1dfe7d5c). When GitHub returns a matching release, also offer to install that tag for this project. Wait for the user's choice. For Fab, have the user choose **Install to Engine** for this Unreal version and tell you when done. Distinguish a failed lookup from a missing release. If neither source supports the engine, ask for a compatible build or another engine version.

After either route, rerun `status` and confirm compatibility before connecting. Reserve plain `install-sdk` for explicitly requested pinned builds. Use `--cloud-avatars` when cloud import is needed.

## Connect and author

Use `setup-codex "<project>"` on a closed project for persistent setup when `nativeCodexSetup` is available. The SDK handles plugin enablement and port selection. Keep fixed ports intact. On older builds, `connect` can start a session server. Persistent setup is in **Convai Settings → Set Up AI Coding (MCP) → Codex**. For a running editor without a route, use its returned Cmd command. Let the user save and restart an editor they already had open. After reconnecting, verify that the requested plugin or toolset loaded in that project.

`skills "<project>" --skill "<class path>"` reads instructions from the live catalog. Repeat `--skill` as needed. `call "<project>" list_toolsets` discovers native tools. Check the advertised schema before calling one.

Load `ConvaiQuickStart` from the selected editor. Its Unreal skills cover assets, characters, scene design and Play.

## If the editor stops responding

If `status` reports `editorProgress`, Unreal is preparing assets. Let `connect` wait. It can extend the wait while recent compilation continues. A missing repair token by itself does not identify a dialog.

Check the selected editor's status and startup log. **Convai MetaHuman Animations** comes from the Convai plugin. Identify its installation. Yes retargets and saves animations for this project's skeleton. Shared installations affect other projects. No skips repair for this startup. Leave open waits. If the user has not already decided for this run and installation, ask and continue independent work. Never carry consent across runs.

For an answer listed in `animationRepairCliChoices`, run `answer-animation-repair "<project>" --prompt "<token>" --choice yes` or use `--choice no`. Use this occurrence's `animationRepairPrompt` token. If repair is still running, repeat the same command for the saved and failed counts. Older SDKs may require the native dialog.

## Runtime sign-in

The authoring connection manages hosted characters. Unreal needs its own runtime access. As soon as the project connects, check `GetConvaiRuntimeStatus`. If Missing or Rejected, call `OpenConvaiSignIn` once in the visible editor. On Welcome, ask the user to click **Connect Convai Account** in Unreal and finish in their browser. If already authenticating, wait. If already configured, skip the prompt. Follow ConvaiProjectSetup for other states. Keep credentials in the native flow.

While waiting, continue independent work. Recheck after sign-in or a restart. Bind the intended character ID, reopen the saved level and verify a real reply and the requested actions in Play. If blocked, explain what remains untested.
