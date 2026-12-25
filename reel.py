import argparse
import base64
import json
import random
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path
from config import config


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")


def plan(root, scores, top, pick, codec):
    rows = [row for f in sorted(scores.glob("*.json")) for row in read(f)]
    if not rows or min(top, pick) < 1:
        raise ValueError("Need scored events and positive counts")
    if len({(r["steamid"], r["mode"]) for r in rows}) != 1:
        raise ValueError("Use one player and mode per batch")
    rows = sorted(rows, key=lambda r: -r["p"])[:top]
    for i, r in enumerate(rows, 1):
        r["r"] = i
    random.SystemRandom().shuffle(rows)
    root.mkdir(parents=True)
    (root / "jobs").mkdir()
    groups = {}
    for r in rows:
        groups.setdefault(r["file"], []).append(r)
    for i, (file, group) in enumerate(groups.items(), 1):
        folder = root / "render" / str(i)
        folder.mkdir(parents=True)
        for r in group:
            r["job"] = i
        cfg = config(file, group, folder, r["steamid"], codec)
        (root / "jobs" / f"{i}.json").write_text(
            json.dumps(cfg, indent=2).replace("#", r"\u0023").replace("/", r"\u002f"),
            encoding="utf8",
        )
    key = "duel-" + secrets.token_hex(8)
    write(root / "index.json", dict(batch=key, rows=rows))
    data = base64.b64encode(
        json.dumps([dict(p=r["p"], r=r["r"]) for r in rows]).encode()
    ).decode()
    html = Path(__file__).with_name("review.html").read_text(encoding="utf8")
    (root / "review.html").write_text(
        html.replace("duel-__KEY__", key)
        .replace("__COUNT__", str(len(rows)))
        .replace("__PICK__", str(min(pick, len(rows))))
        .replace("__DATA__", data),
        encoding="utf8",
    )


def find(folder, start, end):
    files = list(folder.rglob(f"*tick-{start}-to-{end}.mp4"))
    if len(files) > 1:
        raise ValueError(f"Ambiguous clips: {files}")
    return files[0] if files and files[0].stat().st_size > 0 else None


def record(root):
    for job in sorted((root / "jobs").glob("[0-9]*.json")):
        cfg = read(job)
        folder = Path(cfg["outputFolderPath"])
        missing = [
            s
            for s in cfg["sequences"]
            if not find(folder, s["startTick"], s["endTick"])
        ]
        if not missing:
            continue
        if not Path(cfg["demoPath"]).is_file():
            raise FileNotFoundError(cfg["demoPath"])
        for i, s in enumerate(missing, 1):
            s["number"] = i
        cfg["sequences"] = missing
        resume = job.with_name("resume-" + job.name)
        resume.write_text(
            json.dumps(cfg).replace("#", r"\u0023").replace("/", r"\u002f"),
            encoding="utf8",
        )
        subprocess.run(["csdm", "video", "--config-file", str(resume)], check=True)


def collect(root):
    rows = read(root / "index.json")["rows"]
    clips = root / "clips"
    clips.mkdir(exist_ok=True)
    for i, r in enumerate(rows, 1):
        src = find(root / "render" / str(r["job"]), r["start"], r["end"])
        if not src:
            raise FileNotFoundError(f"Missing clip {i} at tick {r['t']}")
        shutil.copyfile(src, clips / f"{i:02}.mp4")


def cut(root, selection, hold, output):
    index = read(root / "index.json")
    rows = index["rows"]
    ids = sorted(range(1, len(rows) + 1), key=lambda i: rows[i - 1]["r"], reverse=True)
    if selection:
        chosen = read(selection)
        if chosen["batch"] != index["batch"]:
            raise ValueError("Wrong selection batch")
        ids = chosen["chosen"]
    if (
        not ids
        or len(set(ids)) != len(ids)
        or any(type(i) != int or not 1 <= i <= len(rows) for i in ids)
    ):
        raise ValueError("Invalid clip IDs")
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        tmp = Path(tmp)
        for j, i in enumerate(ids):
            r = rows[i - 1]
            src = root / "clips" / f"{i:02}.mp4"
            frames = round((r["t"] - r["start"]) * 60 / 64) + hold
            trim = ["-t", str(frames / 60)] if hold >= 0 and r["mode"] == "loss" else []
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-xerror",
                    "-i",
                    str(src),
                    *trim,
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0",
                    "-vf",
                    "fps=60",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "18",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-b:a",
                    "192k",
                    str(tmp / f"{j}.mp4"),
                ],
                check=True,
            )
        manifest = tmp / "list.txt"
        manifest.write_text(
            "".join(f"file {j}.mp4\n" for j in range(len(ids))), encoding="ascii"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-n",
                "-f",
                "concat",
                "-i",
                str(manifest),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(output),
            ],
            check=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["plan", "record", "collect", "cut"])
    p.add_argument("run", type=Path)
    p.add_argument("--scores", type=Path, default=Path("scores"))
    p.add_argument("--top", type=int, default=50)
    p.add_argument("--pick", type=int, default=20)
    p.add_argument(
        "--codec", default="libx264", choices=["libx264", "h264_amf", "h264_nvenc"]
    )
    p.add_argument("--selection", type=Path)
    p.add_argument(
        "--hold",
        type=int,
        default=9,
        help="Frames after estimated death, -1 keeps full clip",
    )
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    root = a.run.resolve()
    if a.action == "plan":
        plan(root, a.scores, a.top, a.pick, a.codec)
    elif a.action == "record":
        record(root)
        collect(root)
    elif a.action == "collect":
        collect(root)
    else:
        cut(root, a.selection, a.hold, a.output or root / "reel.mp4")
