---
name: convai-unreal-setup
description: Open, create, or connect to a local Unreal Engine 5.8 project on Windows so Codex can build or edit it using the project's Unreal and Convai editor tools.
---
Use [the Windows helper](references/windows.md) to list open projects by full path. Use the user's chosen project, or offer an open project, a project on disk, or a new project in their chosen folder.
Check its engine and Convai SDK, matching any requested release. Install the SDK if needed and enable the request's installed plugin dependencies before launch. Let the user save and restart a pre-existing editor.
Use the SDK's native setup when configuring a new project or enabling its installed Convai plugin for Codex. Reuse the project's configured listener on later connections. Keep the selected project path on every helper call.
Connect first. Read the live ConvaiQuickStart and match the request to the descriptions in `availableSkills`. Before planning or editing the scene, run `unreal.py skills "<project>" --skill "<returned class path>"` for the relevant skills. Repeat `--skill` to read several together. Follow their native workflows for the requested behavior. Use the workspace authoring skills when the request involves a hosted Convai agent.
Inspect the current project, then use the editor tools to make the requested changes. Resolve asset paths and spatial measurements from that project.
Put project-specific graphs and changes in project-owned child Blueprints, copies or level assets under `/Game`. Preserve shipped SDK examples and use the native retarget workflow when the character setup skill calls for it.
Verify the requested result in the editor. Use the [viewport capture workflow](references/viewport.md) for visual evidence. For runtime behavior, exercise that behavior in Play and report what was observed.
