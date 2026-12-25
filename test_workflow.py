import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import reel
from csnet_clips import plans

SID = "0" * 17


class Workflow(unittest.TestCase):
    def test_direction(self):
        data = dict(
            ok=True,
            players=[dict(idx=0, steamid=SID)],
            kills=[
                [
                    dict(a=0, v=1, t=300, p=0.91, p_kill=0.09),
                    dict(a=1, v=0, t=900, p=0.83, p_kill=0.17),
                ]
            ],
        )
        groups = plans(data, "game.dem", SID)["review.json"]["groups"]
        self.assertEqual(
            groups["upsets"][0]["events"][0]["player_win_probability"], 0.09
        )
        self.assertEqual(
            groups["lost_advantage"][0]["events"][0]["player_win_probability"], 0.83
        )

    def test_plan_resume_and_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            demo = folder / "game#1.dem"
            demo.touch()
            rows = [
                dict(
                    file=str(demo),
                    t=t,
                    start=t - 288,
                    end=t + 45,
                    p=p,
                    steamid=SID,
                    mode="loss",
                )
                for t, p in [(1200, 0.95), (600, 0.85), (1800, 0.4)]
            ]
            reel.write(folder / "scores.json", rows)
            root = folder / "run"
            reel.plan(root, folder, 2, 1, "libx264")
            job = reel.read(root / "jobs/1.json")
            self.assertEqual(job["demoPath"], str(demo))
            self.assertEqual([s["startTick"] for s in job["sequences"]], [312, 912])
            self.assertNotIn(
                "__DATA__", (root / "review.html").read_text(encoding="utf8")
            )
            (root / "render/1/sequence-1-tick-312-to-645.mp4").write_bytes(b"fixture")
            with patch("reel.subprocess.run") as run:
                reel.record(root)
                run.assert_called_once()
            self.assertEqual(
                [
                    s["startTick"]
                    for s in reel.read(root / "jobs/resume-1.json")["sequences"]
                ],
                [912],
            )
            with self.assertRaises(FileNotFoundError):
                reel.collect(root)
            reel.write(folder / "selection.json", dict(batch="other", chosen=[1]))
            with self.assertRaises(ValueError):
                reel.cut(root, folder / "selection.json", 9, root / "out.mp4")
