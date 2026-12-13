---
name: convai-unreal-setup
description: Open, create or connect to a Windows Unreal Engine 5.8 or 5.9 project with Convai.
---

1. Offer an open project, a project on disk, or a new project where the user chooses. Use its full path.
2. Run [sdk-options](references/windows.md). Reuse a compatible Convai plugin. If missing, offer Fab or, when available, the latest compatible GitHub package. Wait for the user's choice.
3. Enable Convai and connect to that project. Reuse its server or start it on a free port. Wait for assets to finish loading.
4. Preserve other editors and unsaved work. For animation repair, use the user's explicit choice for the affected installation or ask.
5. Read the selected editor's `availableSkills`, load `ConvaiQuickStart`, and follow its guidance.
6. Use the workspace authoring skill for the hosted character. Reuse the chosen connection. Follow its account guidance before presenting a choice. For live speech, offer Unreal's separate [runtime sign-in](references/windows.md#runtime-sign-in).
