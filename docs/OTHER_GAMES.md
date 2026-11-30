# Other games (for example Donkey Kong Bananza)

## What the builder already does for any .nup
- Title art: icon, background and name (your pictures, or the game's own icon and name read from the .nup: *Use the game's own icon and name*).
- Packaging, the install folder layout, sending to the console by FTP.
- Developer mode and the performance report (`docs/DEVELOPER.md`).

## What it cannot do alone
The recompiler turns **one game's** code into PS5 code. The Zelda: Ocarina of Time port needs game-specific parts: its build id, its patches, its shader and graphics fixes, and its high-level emulation of what the game asks of the system. They live in `nx2/` (`make_game.py`, `oot_*.py`). A different .nup, such as Donkey Kong Bananza, has none of those: put through the builder it would not produce a working title.

## What a new game port needs
1. The game's build id and an executable the recompiler can read.
2. Its own patches: the places where it differs from what the runtime already handles.
3. Graphics: the shaders and render settings it uses, checked scene by scene.
4. Services it calls (save data, audio, input) that the runtime does not yet answer.
5. A long loop of testing, with developer mode logs from the console.

Without a port for the game, only the art, name and packaging can be customised. Developer mode is what makes that work possible: each run gives the logs that say what to fix next.
