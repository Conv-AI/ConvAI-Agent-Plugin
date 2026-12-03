---
name: convai-unreal-setup
description: Open, create, or connect to a local Unreal Engine 5.8 project on Windows so Codex can build or edit it using the project's Unreal and Convai editor tools.
---
Use [the Windows helper](references/windows.md) to list open projects by full path. Use the user's chosen project, or offer an open project, a project on disk, or a new project in their chosen folder.
Check its engine and Convai SDK, matching any requested release. Install the SDK if needed and enable the request's installed plugin dependencies before launch. Let the user save and restart a pre-existing editor.
Connect to the selected project's verified listener or launch its editor on a free port. Keep the selected project path on every helper call.
Read the live ConvaiQuickStart and discover the editor skills and toolsets relevant to the user's request. Use the workspace authoring skills when the request involves a hosted Convai agent.
Inspect the current project, then use the editor tools to make the requested changes. Resolve asset paths and spatial measurements from that project.
Verify the requested result in the editor. For runtime behavior, exercise that behavior in Play and report what was observed.
