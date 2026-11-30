# Developer mode and performance report

## Why
Some scenes at maximum graphics close the game. That is not a random crash: the title has a **memory watch** (`HOS_PS5_MEM_FLOOR_MB`, 220 MiB by default) that closes it on purpose when the console's direct memory is nearly gone, before the console itself runs out. Developer mode records what is needed to see what filled the memory and where the frames are lost.

## In the builder
Field **Developer mode**:
- **Off**: nothing extra.
- **Measure**: the game logs its fps, slow frames and memory. Light; fine to play with.
- **Full**: also CPU and GPU profiles. Slower; use it to find *where* a scene is slow, not to judge speed.

The build writes `dev_info.json` (builder version, profile, mode) and `longshot_env.txt` next to the title.

## After playing
1. Play until the problem happens (or the game closes).
2. Copy `/data/homebrew/PPSA99198/logs` from the console (FTP) to the PC.
3. Run: `python3 perf_report.py <logs folder> --out report.md` (the script is in the builder's folder, and in `ps5/tools/`).
4. Send me `report.md`, plus the logs folder if you can (text only; no game content).

The report says: fps (median, worst 5 %, start/middle/end), the slowest frames and what they spent time in, the lowest free memory, who held the memory when the game closed (the game's pages, the heap or the driver's buffers), and the exit reason from `crash_trace.txt`. `--compare other_logs_folder` compares two runs (for example max graphics vs lowered).

## What to send with it
Write down: the console profile, the scene or place, and the settings you changed. For a fair comparison change **one** thing per run and play the same route.

## Limits
The report reads the logs only. A gain smaller than the spread between samples is not a gain.
