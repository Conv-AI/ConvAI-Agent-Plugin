# Check the view in Unreal

Run `python scripts/viewport.py "<project.uproject>" "<new image.png>"` from the setup skill and inspect the image. Let the view settle after material, lighting or camera changes. Temporary Game View hides editor icons; restore the user's previous setting afterward.

For gameplay, capture from the possessed player's camera. If the native capture still shows the editor, send `Shot filename="<absolute PNG path>" -nosuffix` through the PIE player controller and inspect the saved frame.

For movement, compare successive steps and turns with travel direction and the active animation instances. For conversation, move the player, watch the eyes track the new position, and listen to the live reply. Report the visitor input and character audio actually observed.
