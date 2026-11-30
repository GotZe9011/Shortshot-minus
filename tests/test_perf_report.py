"""ps5/tools/perf_report.py against lines made in the formats the title logs (host/ps5/win32_ps5.c, gpu/vk/vk_replay.cpp), no game.

python -I -B tests/test_perf_report.py
"""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("perf_report", ROOT / "ps5/tools/perf_report.py")
pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pr)


def fps_line(n, fps, wait=2.5, mb=900):
    return ("vk: %d presents, %.1f fps; a frame: 1200 draws (300 skipped), 40 dispatches, 12 passes, 30 barriers, 3 submits, 2.0 uploads "
            "(1.5 MB), 10 ub updates (4 overlays), GPU-bound wait %.1f ms (recording slots only); 4000 pipelines (120 ms), 900 programs "
            "(0 failed), 1500 textures (%d MB)" % (n, fps, wait, mb))


SLOW = ("vk: slow frame at present 5000: 180.0 ms; submit 2.0, draw 10.0, descriptors 3.0, pipelines 140.0, programs 1.0, commands 5.0, "
        "memory sync 1.0, queue submit 2.0, slot wait 4.0; 900 draws, 2 new pipelines, 0 new programs, 3 uploads")
WATCH = "[ps5] memory floor: 640 MiB of direct memory free in 12 pieces (the title closes under 220)"
CLOSING = ("[ps5] memory floor: 180 MiB free (largest piece 60 MiB, 40 pieces) is under the floor of 220 MiB: closing the title before the "
           "console runs out (direct memory 12016 MiB: guest pages 6100 MiB, heap 1500 MiB, the driver's buffers 3900 MiB)")
TRACE = "[PS5-TRACE] MEMORY_FLOOR_EXIT | present=9100 | free_mem=180 MiB | zone_boost=1 | last_gfx=0000000000000001 (s0=1, s1=2) | last_cs=3 | is_compute=0 | prog_key=4"


class PerfReport(unittest.TestCase):
    def folder(self, log, trace=None, env=None, info=None):
        d = tempfile.mkdtemp()
        logs = os.path.join(d, "logs")
        os.makedirs(logs)
        open(os.path.join(logs, "longshot_log.txt"), "w").write("\n".join(log) + "\n")
        if trace:
            open(os.path.join(logs, "crash_trace.txt"), "w").write(trace + "\n")
        if env:
            open(os.path.join(d, "longshot_env.txt"), "w").write(env)
        if info:
            json.dump(info, open(os.path.join(d, "dev_info.json"), "w"))
        return logs

    def test_memory_floor_exit_is_explained(self):
        logs = self.folder([fps_line(120, 33.0), WATCH, fps_line(240, 31.0), CLOSING], TRACE,
                           env="RX_VK_TEX_MAX_DIM=1024\nHOS_PS5_RENDER_MB=3584\n",
                           info={"builder_version": "v0.1.9", "kit": "k", "model": "pro", "dev_mode": "measure", "art": "art", "built": "now"})
        text = pr.report([logs])
        self.assertIn("closed on purpose", text)
        self.assertIn("guest pages 6100 + heap 1500", text)
        self.assertIn("the game's own pages (6100 MiB)", text)
        self.assertIn("RX_VK_TEX_MAX_DIM=1024", text)
        self.assertIn("developer mode **measure**", text)
        self.assertIn("MEMORY_FLOOR_EXIT", text)

    def test_fps_numbers(self):
        logs = self.folder([fps_line(120 * i, f) for i, f in enumerate((30.0, 40.0, 20.0, 50.0), 1)])
        r = pr.analyse(pr.read_texts([logs]))
        self.assertEqual([f for _, f in r["fps"]], [30.0, 40.0, 20.0, 50.0])
        text = pr.report([logs])
        self.assertIn("| 4 | 35.0 |", text)
        self.assertIn("Nothing wrong", text)

    def test_slow_frames_and_stalls(self):
        logs = self.folder([fps_line(120, 24.0, wait=9.0), SLOW],
                           "[PS5-TRACE] GPU_FREEZE_2S | present=777 | free_mem=900 MiB | zone_boost=0 | last_gfx=1 (s0=1, s1=2) | last_cs=3 | is_compute=0 | prog_key=4")
        text = pr.report([logs])
        self.assertIn("'pipelines'", text)
        self.assertIn("first-sight stutters", text)
        self.assertIn("GPU_FREEZE_2S", text)
        self.assertIn("waiting on the GPU", text)

    def test_memory_short_lines(self):
        logs = self.folder(["vk: memory short (700 MB free, 1800 kept for the game): ASTC textures made at 512 texels at most for now",
                            "vk: memory short (650 MB free): textures unused for a second go (12 frames of it so far)", fps_line(120, 40.0)])
        text = pr.report([logs])
        self.assertIn("cut its textures to 512", text)
        self.assertIn("dropped 1 time", text)

    def test_compare(self):
        a = self.folder([fps_line(120 * i, 30.0) for i in range(1, 5)])
        b = self.folder([fps_line(120 * i, 36.0) for i in range(1, 5)])
        self.assertIn("Difference -6.0 fps", pr.report([a], compare=b))

    def test_no_logs_stops(self):
        with self.assertRaises(SystemExit):
            pr.report([tempfile.mkdtemp()])


if __name__ == "__main__":
    unittest.main()
