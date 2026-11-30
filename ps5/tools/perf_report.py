"""Reads the logs a Longshot PS5 title wrote and says what happened in them: the frame rate, the slow frames, the memory, and why the
game closed, if it did.

    python3 -I ps5/tools/perf_report.py <logs folder or log files...> [--out report.md] [--compare other_logs_folder]

Take the folder /data/homebrew/PPSA99198/logs from the console (FTP) and give it here. Text only: no game content is read or written.
It reads what the title logs by itself (the fps line every 120 presents, the memory watch, crash_trace.txt) and, when the folder was
built in developer mode (builder: Developer mode), the slow-frame lines and the profiles too. dev_info.json, beside logs/ or in it, says
what the folder was built for.

Written for the lines of host/ps5/win32_ps5.c and gpu/vk/vk_replay.cpp: when those change, so must the patterns here (tests/test_perf_report.py).
"""
import argparse
import glob
import json
import os
import re
import statistics
import sys

FPS = re.compile(r"vk: (\d+) presents, ([\d.]+) fps; a frame: ([\d.]+) draws.*?GPU-bound wait ([\d.]+) ms.*?(\d+) textures \((\d+) MB\)")
SLOW = re.compile(r"vk: slow frame at present (\d+): ([\d.]+) ms; submit ([\d.]+), draw ([\d.]+), descriptors ([\d.]+), pipelines ([\d.]+), "
                  r"programs ([\d.]+), commands ([\d.]+), memory sync ([\d.]+), queue submit ([\d.]+), slot wait ([\d.]+); "
                  r"(\d+) draws, (\d+) new pipelines, (\d+) new programs, (\d+) uploads")
SLOW_PARTS = ("submit", "draw", "descriptors", "pipelines", "programs", "commands", "memory sync", "queue submit", "slot wait")
WATCH = re.compile(r"\[ps5\] memory floor: (\d+) MiB of direct memory free in (\d+) pieces \(the title closes under (\d+)")
CLOSING = re.compile(r"\[ps5\] memory floor: (\d+) MiB free \(largest piece (\d+) MiB, (\d+) pieces\) is under the floor of (\d+) MiB: "
                     r"closing the title.*?\(direct memory (\d+) MiB: guest pages (\d+) MiB, heap (\d+) MiB, the driver's buffers (\d+) MiB\)")
DIRECT = re.compile(r"\[ps5\] direct memory: (\d+) MiB taken, (\d+) free in (\d+) pieces; the driver's buffers (\d+) MiB")
SHORT_TEX = re.compile(r"vk: memory short \((\d+) MB free, (\d+) kept for the game\): ASTC textures made at (\d+) texels at most")
SHORT_EVICT = re.compile(r"vk: memory short \((\d+) MB free\): textures unused")
FRAMEGEN = re.compile(r"vk: frame interpolation by the memory left: (\S+) \((\d+) MiB free\)")
TRACE = re.compile(r"\[PS5-TRACE\] (\S+) \| present=(-?\d+) \| free_mem=(\d+) MiB \| zone_boost=(-?\d+)")
PASS = re.compile(r"vk:\s+([\d.]+) ms a frame in all")
OPTION = re.compile(r"^([A-Z][A-Z0-9_]+)=(.*)$")


def read_texts(paths):
    """[(name, text)] of the log files (longshot_log*.txt, crash_trace.txt, any .txt in a folder), oldest run last in the name order"""
    files = []
    for p in paths:
        if os.path.isdir(p):
            files += sorted(glob.glob(os.path.join(p, "*.txt")))
        elif os.path.exists(p):
            files.append(p)
    out = []
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as fh:
            out.append((os.path.basename(f), fh.read()))
    return out


def find_info(paths):
    """dev_info.json and longshot_env.txt next to the logs (in the folder, or the one above it)"""
    info, env = None, {}
    for p in paths:
        d = p if os.path.isdir(p) else os.path.dirname(p)
        for base in (d, os.path.dirname(os.path.abspath(d))):
            f = os.path.join(base, "dev_info.json")
            if info is None and os.path.exists(f):
                try:
                    info = json.load(open(f, encoding="utf-8"))
                except ValueError:
                    pass
            f = os.path.join(base, "longshot_env.txt")
            if not env and os.path.exists(f):
                for line in open(f, encoding="utf-8", errors="replace"):
                    m = OPTION.match(line.strip())
                    if m:
                        env[m.group(1)] = m.group(2)
    return info, env


def analyse(texts):
    """a dict of what the logs say"""
    r = {"fps": [], "gpu_wait": [], "textures_mb": [], "slow": [], "watch_free": [], "closing": None, "trace": [], "short_tex": [],
         "short_evict": 0, "framegen": [], "direct": [], "lines": 0, "runs": 0}
    for name, text in texts:
        if "longshot_log" in name:
            r["runs"] += 1
        for line in text.splitlines():
            r["lines"] += 1
            m = FPS.search(line)
            if m:
                r["fps"].append((int(m.group(1)), float(m.group(2))))
                r["gpu_wait"].append(float(m.group(4)))
                r["textures_mb"].append(int(m.group(6)))
                continue
            m = SLOW.search(line)
            if m:
                g = m.groups()
                r["slow"].append({"present": int(g[0]), "ms": float(g[1]), "parts": dict(zip(SLOW_PARTS, map(float, g[2:11]))),
                                  "new_pipelines": int(g[12]), "new_programs": int(g[13]), "uploads": int(g[14])})
                continue
            m = WATCH.search(line)
            if m:
                r["watch_free"].append(int(m.group(1)))
                continue
            m = CLOSING.search(line)
            if m:
                g = list(map(int, m.groups()))
                r["closing"] = dict(zip(("free", "largest", "pieces", "floor", "total", "guest", "heap", "driver"), g))
                continue
            m = DIRECT.search(line)
            if m:
                r["direct"].append(tuple(map(int, m.groups())))
                continue
            m = SHORT_TEX.search(line)
            if m:
                r["short_tex"].append((int(m.group(1)), int(m.group(3))))
                continue
            if SHORT_EVICT.search(line):
                r["short_evict"] += 1
                continue
            m = FRAMEGEN.search(line)
            if m:
                r["framegen"].append((m.group(1), int(m.group(2))))
                continue
            m = TRACE.search(line)
            if m:
                r["trace"].append((m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))))
    return r


def pct(values, p):
    s = sorted(values)
    return s[min(len(s) - 1, max(0, int(round(p / 100 * (len(s) - 1)))))]


def verdicts(r, env):
    """[plain sentences]: what the numbers say, and what to try. Every one names the line it comes from"""
    out = []
    c = r["closing"]
    exits = [t for t in r["trace"] if t[0] == "MEMORY_FLOOR_EXIT"]
    if c or exits:
        if c:
            parts = (("the game's own pages", c["guest"]), ("the heap", c["heap"]), ("the graphics driver's buffers", c["driver"]))
            big = max(parts, key=lambda kv: kv[1])
            out.append("The game closed on purpose: only %d MiB of direct memory were free (the title closes under %d MiB, so the console "
                       "does not run out). Direct memory: %d MiB in all, of it %s." % (c["free"], c["floor"], c["total"],
                                                                                          ", ".join("%s %d MiB" % kv for kv in parts)))
            out.append("The biggest holder is %s (%d MiB). The levers are the ones that hold it: textures (RX_VK_TEX_MAX_DIM, now %s), "
                       "the renderer's reserve (HOS_PS5_RENDER_MB, %s), frame generation, and the render resolution. Max graphics asks for "
                       "all of them at once." % (big[0], big[1], env.get("RX_VK_TEX_MAX_DIM", "?"), env.get("HOS_PS5_RENDER_MB", "?")))
        else:
            out.append("The game closed on purpose (MEMORY_FLOOR_EXIT in crash_trace.txt) with %d MiB free at present %d." % (exits[-1][2], exits[-1][1]))
    freeze = [t for t in r["trace"] if t[0] == "GPU_FREEZE_2S"]
    if freeze:
        out.append("The picture stood still 2 seconds or more %d time(s) (GPU_FREEZE_2S), the last at present %d with %d MiB free: a stall "
                   "(a pipeline built on the spot, a wait for memory), not the memory watch." % (len(freeze), freeze[-1][1], freeze[-1][2]))
    if r["watch_free"]:
        low = min(r["watch_free"])
        if low < 1024:
            out.append("The lowest direct memory free that the watch logged was %d MiB (it logs under 1 GiB). Under ~1.8 GiB the game is already "
                       "shrinking textures." % low)
    if r["short_tex"]:
        out.append("The game cut its textures to %d texels (the least) %d time(s) because memory ran short: that is what keeps it open; the "
                   "price is blurrier textures." % (min(t[1] for t in r["short_tex"]), len(r["short_tex"])))
    if r["short_evict"]:
        out.append("Textures unused for a second were dropped %d time(s) for memory: a sign that the scene wants more than the console gives." % r["short_evict"])
    fps = [f for _, f in r["fps"]]
    if fps and statistics.median(fps) < 30:
        w = statistics.median(r["gpu_wait"]) if r["gpu_wait"] else 0
        out.append("Median %.1f fps. %s" % (statistics.median(fps),
                   "The recordings spend %.1f ms a frame waiting on the GPU: the GPU holds the frame (RX_VK_PASS_TIMING, developer mode 'full', "
                   "says which passes)." % w if w > 4 else "The GPU wait is small (%.1f ms): look at the CPU (HOS_THREAD_TIMES) and the slow frames." % w))
    if r["slow"]:
        by = {}
        for s in r["slow"]:
            k = max(s["parts"], key=s["parts"].get)
            by[k] = by.get(k, 0) + 1
        top = max(by, key=by.get)
        newp = sum(1 for s in r["slow"] if s["new_pipelines"] or s["new_programs"])
        out.append("%d slow frames logged; most were spent in '%s' (%d). %d of them built new pipelines or programs on the spot: those are the "
                   "first-sight stutters (a warm-up of the scene's shaders removes them)." % (len(r["slow"]), top, by[top], newp))
    if not out:
        out.append("Nothing wrong in these logs: the game did not close, and the memory watch did not get close to its floor.")
    return out


def report(paths, compare=None):
    texts = read_texts(paths)
    if not texts:
        sys.exit("no log files found in: %s" % ", ".join(paths))
    info, env = find_info(paths)
    r = analyse(texts)
    L = ["# Longshot PS5: performance report", ""]
    if info:
        L += ["Built by %s, kit %s, console profile **%s**, developer mode **%s**, art %s, built %s." % (
              info.get("builder_version"), info.get("kit"), info.get("model"), info.get("dev_mode"), info.get("art") or "stock", info.get("built")), ""]
    L += ["Read %d log file(s), %d lines (%d run log(s)): %s." % (len(texts), r["lines"], r["runs"], ", ".join(n for n, _ in texts[:8])), ""]
    L += ["## What it says", ""] + ["- " + v for v in verdicts(r, env)] + [""]
    fps = [f for _, f in r["fps"]]
    if fps:
        L += ["## Frame rate (the game's own, one sample per 120 presents)", "",
              "| samples | median | mean | 5th percentile (worst) | min | max |", "|---|---|---|---|---|---|",
              "| %d | %.1f | %.1f | %.1f | %.1f | %.1f |" % (len(fps), statistics.median(fps), statistics.mean(fps), pct(fps, 5), min(fps), max(fps)), ""]
        if len(fps) >= 6:
            third = len(fps) // 3
            L += ["Start, middle, end of the run (median): %.1f, %.1f, %.1f fps." % tuple(statistics.median(x) for x in (fps[:third], fps[third:2 * third], fps[2 * third:])), ""]
    if r["textures_mb"]:
        L += ["Textures resident at the end of each sample: %d to %d MB." % (min(r["textures_mb"]), max(r["textures_mb"])), ""]
    if r["slow"]:
        worst = sorted(r["slow"], key=lambda s: -s["ms"])[:5]
        L += ["## Slowest frames (RX_VK_SLOW_LOG)", "", "| present | ms | main cost | new pipelines | new programs |", "|---|---|---|---|---|"]
        for s in worst:
            k = max(s["parts"], key=s["parts"].get)
            L.append("| %d | %.1f | %s %.1f ms | %d | %d |" % (s["present"], s["ms"], k, s["parts"][k], s["new_pipelines"], s["new_programs"]))
        L.append("")
    if r["watch_free"] or r["direct"] or r["closing"]:
        L += ["## Memory", ""]
        if r["watch_free"]:
            L.append("- Direct memory free, lowest the watch logged: **%d MiB** (it only logs under 1 GiB; %d logged)." % (min(r["watch_free"]), len(r["watch_free"])))
        if r["direct"]:
            last = r["direct"][-1]
            L.append("- Last memory line: %d MiB taken, %d free in %d pieces; the driver's buffers %d MiB." % last)
        if r["closing"]:
            c = r["closing"]
            L.append("- **Closed by the memory watch**: %d MiB free (largest piece %d MiB, %d pieces), floor %d MiB; direct memory %d MiB = guest pages %d + heap %d + driver %d (+ the rest)." % (
                c["free"], c["largest"], c["pieces"], c["floor"], c["total"], c["guest"], c["heap"], c["driver"]))
        L.append("")
    if r["trace"]:
        L += ["## crash_trace.txt (the last entries)", "", "| reason | present | free MiB | zone boost |", "|---|---|---|---|"]
        for t in r["trace"][-8:]:
            L.append("| %s | %d | %d | %d |" % t)
        L.append("")
    if r["framegen"]:
        L += ["Frame interpolation mode by the memory left: %s." % ", ".join("%s at %d MiB free" % x for x in r["framegen"][-4:]), ""]
    if env:
        L += ["## Settings in longshot_env.txt", "", "```", *("%s=%s" % kv for kv in sorted(env.items())), "```", ""]
    if compare:
        o = analyse(read_texts([compare]))
        a, b = [f for _, f in r["fps"]], [f for _, f in o["fps"]]
        if a and b:
            ma, mb = statistics.median(a), statistics.median(b)
            spread = max(max(a) - min(a), max(b) - min(b))
            L += ["## Compared with %s" % compare, "", "| | median fps | samples |", "|---|---|---|", "| this | %.1f | %d |" % (ma, len(a)),
                  "| other | %.1f | %d |" % (mb, len(b)), "",
                  "Difference %+.1f fps (%s)." % (ma - mb, "within the spread of the samples: not a gain" if abs(ma - mb) < spread / 4 else "larger than the spread's quarter"), ""]
    L += ["Memory and fps numbers come from the logs only; nothing was measured outside them."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("logs", nargs="+", help="the logs folder (or log files) from /data/homebrew/PPSA99198/logs")
    ap.add_argument("--out", help="write the report here (default: print it)")
    ap.add_argument("--compare", help="another logs folder to compare the frame rate with")
    a = ap.parse_args()
    text = report(a.logs, a.compare)
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("done: " + a.out)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
