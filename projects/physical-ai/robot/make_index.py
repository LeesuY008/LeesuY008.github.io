"""사이트 g/index.json 만들기: 속도별 걸음 목록 + 비교 수치.
  python make_index.py <site g 폴더> w3:walk:3 w4:walk:4 ... r9:run:9"""
import sys, json, os
import sim, opt, opt2
from biped import DESIGN
MASS = DESIGN["total"]

out, items = sys.argv[1], sys.argv[2:]
gaits = []
for it in items:
    gid, kind, kmh = it.split(":")
    P = opt2.load(os.path.join(out, gid, "params.json"))
    sim.P.clear(); sim.P.update(P)
    rec, *_ = sim.run("fb", seed=0, push=False)
    g = opt.gait(rec); v, flight = opt2.measure(rec)
    r = [x for x in rec if x["t"] >= 2.0]
    peak = max(max(x["grf"]["L"][1], x["grf"]["R"][1]) for x in r) / (MASS * 9.81)
    double = sum(x["grf"]["L"][1] > 30 and x["grf"]["R"][1] > 30 for x in r) / len(r)
    gaits.append({"id": gid, "kind": kind, "kmh": float(kmh), "v": round(v, 3),
                  "cot": round(opt.cot(rec), 2), "rec": round(float(opt.recovery(rec)), 2),
                  "knee": round(g["knee"], 1), "land": round(g["land"], 1), "swing": round(g["swing"], 1),
                  "pitch": round(g["pitch"], 1), "step": round(g["step"], 3),
                  "flight": round(flight, 3), "double": round(double, 3), "peak_bw": round(peak, 2)})
    print(gaits[-1])
json.dump({"default": "w4" if any(g["id"] == "w4" for g in gaits) else gaits[0]["id"], "gaits": gaits}, open(os.path.join(out, "index.json"), "w"), ensure_ascii=False, indent=1)
