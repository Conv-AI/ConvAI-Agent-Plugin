# Build a guided scene

Check the current map, its actors and the project's assets. An empty `/Game` search covers only project assets. Query the editor for plugin content paths. In the ConvAI mount, look for `BP_ConvaiSamplePlayer` and `BP_SampleGameMode`. Read the editor's ConvaiPlayerAndInput skill for how they fit together. Use the exact object paths returned by this editor.

When asked to build in an empty project, prepare the player side while the user chooses a character or supplies machine content. Use the asset toolset to duplicate the sample player into a user-owned gameplay folder, unless a suitable project pawn already exists. Inspect the duplicate and use the advertised Convai setup operation if its player component is missing. Use the game mode's actual default pawn when setting up possession. Save and query the resulting assets. Report separately what exists on disk, what is assigned in the level, and what was exercised in Play.

For the guide, read ConvaiMetahumanSetup and ConvaiFaceAndAnimation; inspect the avatar's actual body, clothes and shoes. Bind the authorized character ID on the project Blueprint. For walking, discover the Convai setup and action toolsets and read ConvaiActions. Verify movement, navigation and the action handler on the chosen level. Ground explanations in the actual machine or supplied material. Ask for the missing asset or reference when it changes what can be built.

Give the guide an opening question and a reason to walk to each station. In Play, observe the dressed avatar, ask an unscripted question, listen for a relevant reply, and check face motion and walking. Keep configuration, scripted playback and observed live behavior distinct in the handoff.
