---
name: convai-unreal-setup
description: Open, create, or connect to a local Unreal Engine 5.8 project on Windows so Codex can build or edit it using the project's Unreal and Convai editor tools.
---
Use [the Windows helper](references/windows.md) to list open projects by full path. Use the user's chosen project, or offer an open project, a project on disk, or a new project in their chosen folder.
Check the engine and requested SDK release. Install the SDK if needed, enable the requested dependencies, and use native Convai setup. Let the user save and restart a pre-existing editor. Keep the selected path on every helper call and reuse its configured listener.
Connect first. Read the live ConvaiQuickStart and match the request to the descriptions in `availableSkills`. Before planning or editing the scene, run `unreal.py skills "<project>" --skill "<returned class path>"` for the relevant skills. Repeat `--skill` to read several together. Follow their native workflows for the requested behavior. Use the workspace authoring skills when the request involves a hosted Convai agent.
When live conversation is requested, check runtime sign-in as soon as the project opens. If needed, invite the user to sign in through Unreal’s Convai window and continue independent scene work. Follow the [sign-in workflow](references/windows.md#runtime-sign-in) before testing speech.
Inspect the project and resolve its asset paths and spatial measurements. Author changes under `/Game` in project-owned Blueprints, copies or level assets. Preserve shipped examples and follow the character skill’s native retarget workflow.
Verify the requested result in the editor. Use the [viewport capture workflow](references/viewport.md) for visual evidence. For runtime behavior, exercise that behavior in Play and report what was observed.
