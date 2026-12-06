# Review visual changes in Unreal

Frame the affected area in the chosen project's level viewport. Run `python scripts/viewport.py "<project.uproject>" "<new image.png>"` from the setup skill folder. Open the saved PNG with the host's image viewer so you can inspect the actual pixels. Each capture uses Unreal's native tool and the same project verification as other editor calls.

For a gameplay-style image, actor icons can still appear when capture UI is hidden. In the selected editor, get `unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)`, record its `editor_get_game_view()` value, then call `editor_set_game_view(True)`. Allow rendering and exposure to settle before capturing. Restore the previous value on the user's editor after the review. If important surfaces lose detail in white highlights or dark shadows, inspect their materials and lighting from the intended camera, adjust them, and capture again.

After a meaningful group of visual edits, allow the editor to render and inspect the result from the intended camera. For a material change, check the affected surface, scale and neighbouring surfaces. If the result is wrong, inspect the selected component and its material slots, change the relevant assignment, and capture again.

For movement or a conversation, inspect the runtime view during Play. Compare successive poses and positions, the character's facing relative to travel, and the camera framing. Check the active animation instances and actual audio playback when those behaviors are requested. A still from the level editor only verifies its visible state.
