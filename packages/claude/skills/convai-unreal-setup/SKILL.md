---
name: convai-unreal-setup
description: Open, create or connect to a Windows Unreal Engine 5.8 project with Convai.
---

## Outcome
Connect Codex to the user's chosen project and verify the requested behavior in Play.

## Constraints
Offer an open project, a project on disk or a new project in the user's chosen folder. Use its full path throughout. Preserve other editors and unsaved work. For animation repair, verify the affected installation. Use an explicit choice scoped to this run or ask Yes, No or leave open.

## Tools
The [Windows CLI](references/windows.md) starts or reuses the project's MCP server. Read live ConvaiQuickStart and relevant `availableSkills`. Identify the active map. For a new scene, check that its named map is active and saved on disk before placing actors. Save and reopen to verify placement. Use [viewport captures](references/viewport.md) to check Play.

## Coordination
For speech, the workspace authoring skill handles the hosted agent. Unreal needs its own [runtime sign-in](references/windows.md#runtime-sign-in).
