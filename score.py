import argparse, sys, os, json
from pathlib import Path

parser = argparse.ArgumentParser(
    description="Score CS2 duels with a local CS-NET checkout"
)
parser.add_argument("net", type=Path)
parser.add_argument("weights", type=Path)
parser.add_argument("steamid")
parser.add_argument("out", type=Path)
parser.add_argument("demo", type=Path, nargs="+")
parser.add_argument("--mode", choices=["loss", "upset"], default="loss")
args = parser.parse_args()
sid = args.steamid
if not sid.isdigit() or len(sid) != 17:
    parser.error("Expected SteamID64")
args.out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(args.net.resolve(strict=True)))
os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"
from tools.demo_extract.extract import extract
from app.ai.features import build_round_tensors
from app.ai.service import duel_windows, plan_duels, probe_value, _round_kills
from app.ai.stats import kill_probes
from training.calibration import load_inference
import torch, numpy as np

torch.set_num_threads(7)
model = load_inference("aim", args.weights, device="cpu")


@torch.inference_mode()
def process(f):
    print("extract", f.name, flush=True)
    data = extract(f)
    me = next(i for i, p in enumerate(data["players"]) if str(p["steamid"]) == sid)
    print(
        "map",
        data["meta"]["map"],
        len(data["players"]),
        len(data["rounds"]),
        me,
        flush=True,
    )
    rows = []
    for ri, r in enumerate(data["rounds"]):
        if not any(
            k.get("v" if args.mode == "loss" else "a") == me for k in _round_kills(r)
        ):
            continue
        t = build_round_tensors(data, ri)
        runs = plan_duels(t, [d for d in duel_windows(t, r) if me in (d.a, d.b)])
        if not runs:
            continue
        arrays, _, _ = t.aim_arrays([(i.duel.i1, i.duel.a, i.duel.b) for i in runs])
        probs = (
            model.probs(
                {
                    k: torch.from_numpy(np.ascontiguousarray(v))
                    for k, v in arrays.items()
                }
            )
            .float()
            .cpu()
            .numpy()
        )
        for q in kill_probes(t, r):
            if q["v" if args.mode == "loss" else "a"] != me:
                continue
            p = probe_value(runs, q, probs)
            if p is None:
                continue
            rows.append(
                dict(
                    mode=args.mode,
                    steamid=sid,
                    file=str(f),
                    map=data["meta"]["map"],
                    round=ri + 1,
                    t=q["t"],
                    p=float(p),
                    start=max(r["ticks"][0], q["t"] - 288),
                    end=q["t"] + (45 if args.mode == "loss" else 96),
                )
            )
        print("round", ri + 1, len(rows), flush=True)

    with (args.out / (f.stem + ".json")).open("x", encoding="utf8") as fp:
        json.dump(rows, fp, allow_nan=False)


for f in args.demo:
    process(f.resolve(strict=True))
