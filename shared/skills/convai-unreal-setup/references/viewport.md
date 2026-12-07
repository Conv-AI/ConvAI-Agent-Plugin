# Review visual changes in Unreal

Frame the affected area in the chosen project's level viewport. Run `python scripts/viewport.py "<project.uproject>" "<new image.png>"` from the setup skill folder. Open the saved PNG with the host's image viewer so you can inspect the actual pixels. Each capture uses Unreal's native tool and the same project verification as other editor calls.

For a gameplay-style image, actor icons can still appear when capture UI is hidden. In the selected editor, get `unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)`, record its `editor_get_game_view()` value, then call `editor_set_game_view(True)`. Allow rendering and exposure to settle before capturing. Restore the previous value on the user's editor after the review. If important surfaces lose detail in white highlights or dark shadows, inspect their materials and lighting from the intended camera, adjust them, and capture again.

After a meaningful group of visual edits, allow the editor to render and inspect the result from the intended camera. For a material change, check the affected surface, scale and neighbouring surfaces. If the result is wrong, inspect the selected component and its material slots, change the relevant assignment, and capture again.

For movement, check the active animation instances in Play and compare successive poses, facing direction and camera framing as the character walks and turns.

For a character speaking to the player, use the project's possessed pawn and active gameplay camera. Move the viewpoint, then inspect the character's eyes while listening and speaking. If the eyes keep aiming at the old position, inspect the shipped animation Blueprint's look-at target and the current camera location. Listen to a live reply and check that the hosted voice fits the user's character brief. Record which visitor input and character audio actually reached the game.

If a capture during Play still shows actor icons or the editor camera, capture from the PIE player's viewport. Resolve the player controller in the PIE world and call `unreal.SystemLibrary.execute_console_command(pie_world, 'Shot filename="<new absolute PNG path>" -nosuffix', player_controller)`. Wait for the new file to finish writing, open it and confirm the player camera's framing. Take another sample at a later point in the action to check movement.
