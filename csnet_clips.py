"""Offline CS-NET match stats -> CS Demo Manager configs + POVForge shot lists.

Only writes plans in a new directory. No network, subprocess or game launch.
Use the same original GOTV .dem as the stats. See README.md.
"""

import argparse
import json
import re
from pathlib import Path


def select(data, steamid, threshold, last_tick):
    if data.get("ok") is not True or not isinstance(data.get("kills"), list):
        raise ValueError("Expected the match-level /api/ai/stats JSON")
    matches = [p for p in data["players"] if str(p.get("steamid")) == steamid]
    if len(matches) != 1 or not re.fullmatch(r"[0-9]{17}", steamid):
        raise ValueError("Expected one matching SteamID64 in players")
    player = matches[0]
    idx = player["idx"]
    groups = {"upsets": [], "lost_advantage": []}
    skipped = {"missing_rounds": 0, "unscored": 0}
    for rnd, events in enumerate(data["kills"], 1):
        if events is None:
            skipped["missing_rounds"] += 1
            continue
        for e in events:
            if idx not in (e["a"], e["v"]) or e["a"] == e["v"]:
                continue
            p, pk = e.get("p"), e.get("p_kill")
            if p is None or pk is None:
                skipped["unscored"] += 1
                continue
            if not (0 <= p <= 1 and 0 <= pk <= 1 and abs(p + pk - 1) < 0.0002):
                raise ValueError("Invalid or inconsistent probabilities")
            if p < threshold:
                continue
            win = idx == e["a"]
            group = groups["upsets" if win else "lost_advantage"]
            t = e["t"]
            if (
                type(t) is not int
                or t <= 1
                or (last_tick is not None and t > last_tick)
            ):
                raise ValueError("Check demo and event tick")
            start = max(1, t - 4 * 64)
            end = t + (96 if win else 48)
            if last_tick is not None:
                end = min(end, last_tick)
            # Match the local CS:DM sequence builder's use of absolute demo ticks.
            point = {"tick": t, "player_win_probability": pk if win else p}
            group.append({"round": rnd, "start": start, "end": end, "events": [point]})
    return player, groups, skipped


def merge(clips):
    result = []
    for clip in sorted(clips, key=lambda x: x["start"]):
        if (
            result
            and result[-1]["round"] == clip["round"]
            and clip["start"] <= result[-1]["end"]
        ):
            result[-1]["end"] = max(result[-1]["end"], clip["end"])
            result[-1]["events"].extend(clip["events"])
        else:
            result.append(clip)
    return result


def plans(data, demo, steamid, threshold=0.8, last_tick=None):
    if not 0.5 < threshold <= 1:
        raise ValueError("Use a threshold in (0.5, 1]")
    player, groups, skipped = select(data, steamid, threshold, last_tick)
    files = {}
    index = {
        "steamid": steamid,
        "map": data.get("map"),
        "threshold": threshold,
        "probe_sec": data.get("probe_sec"),
        "skipped": skipped,
        "groups": {},
    }
    for label, items in groups.items():
        clips = merge(items)
        index["groups"][label] = clips
        if not clips:
            continue
        sequences, shots = [], []
        for num, c in enumerate(clips, 1):
            start, end = c["start"], c["end"]
            camera = dict(
                tick=start, playerSteamId=steamid, playerName=player.get("name") or ""
            )
            sequences.append(
                dict(
                    number=num,
                    startTick=start,
                    endTick=end,
                    showXRay=False,
                    showAssists=True,
                    showOnlyDeathNotices=False,
                    playersOptions=[],
                    playerCameras=[camera],
                    cameras=[],
                    playerVoicesEnabled=False,
                    recordAudio=True,
                    deathNoticesDuration=5,
                )
            )
            shot = dict(
                id=f"{label}_{num:03}", start=start, end=end, steamid=steamid, cam="pov"
            )
            if label == "lost_advantage":
                shot["death"] = c["events"][0]["tick"]
            shots.append(shot)
        files[label + ".csdm.json"] = dict(
            demoPath=str(demo),
            recordingSystem="HLAE",
            recordingOutput="video",
            encoderSoftware="FFmpeg",
            trueView=False,
            concatenateSequences=True,
            outputFileName=label,
            sequences=sequences,
        )
        files[label + ".shots.json"] = shots
    files["review.json"] = index
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stats", type=Path)
    parser.add_argument("demo", type=Path)
    parser.add_argument("steamid")
    parser.add_argument("out", type=Path, help="New folder for plans only")
    parser.add_argument(
        "--threshold", type=float, default=0.8, help="Minimum victim win probability"
    )
    parser.add_argument(
        "--last-tick", type=int, help="Last playable tick for end clamping"
    )
    args = parser.parse_args()
    demo = args.demo.resolve(strict=True)
    if not demo.is_file() or demo.suffix != ".dem":
        parser.error("Use the original .dem file (lowercase extension)")
    data = json.loads(args.stats.read_text(encoding="utf-8-sig"))
    files = plans(data, demo, args.steamid, args.threshold, args.last_tick)
    args.out.mkdir(parents=True, exist_ok=False)
    for filename, payload in files.items():
        raw = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
        if filename.endswith(".csdm.json"):
            # CS:DM 3.20.1 strips JSONC comments even inside string values.
            raw = raw.replace("#", r"\u0023").replace("/", r"\u002f")
        (args.out / filename).write_text(raw + "\n", encoding="utf-8")
        print(args.out / filename)


if __name__ == "__main__":
    main()
