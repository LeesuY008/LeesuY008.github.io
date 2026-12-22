"""에너지 회수율을 올리는 제어 매개변수 찾기: (1+λ) 진화 전략.
조건: 잡음 씨앗 2개에서 넘어지지 않고, 평균 속도 0.9~1.4 m/s, 토크 한계 포화 2% 미만."""
import copy, json, sys, numpy as np
from multiprocessing import Pool
import sim
from biped import JOINT, MASS

BASE = copy.deepcopy(sim.P)
BASE.setdefault("kst", (250, 250)); BASE.setdefault("po", 0.0)
BASE.setdefault("gs", dict(hip=1.0, knee=1.0, ankle=1.0, torso=1.0)); BASE.setdefault("ksw", (1.0, 1.0))
MODE = "nat" if "--nat" in sys.argv else "cot" if "--cot" in sys.argv else "rec"   # nat: 사람 같은 걸음 + 이동 비용   # rec: 회수율 최대, cot: 이동 비용 최소(회수율 0.4 이상 유지)


def gait(rec, t0=1.0):
    """사람 걸음과 비교할 값: 디딤 무릎 평균·착지 무릎·흔들 무릎 최대(도), 몸통 숙임(도), 한 걸음 시간(초)."""
    r = [x for x in rec if x["t"] >= t0 and x["stance"]]
    st_knee = np.degrees(np.mean([-x["joints"][x["stance"] + "knee"][0] for x in r]))
    sw = "R"
    land, swing_pk, cur = [], [], []
    for a, b in zip(r, r[1:]):
        o = "R" if a["stance"] == "L" else "L"
        cur.append(-a["joints"][o + "knee"][0])
        if b["stance"] != a["stance"]:
            land.append(-b["joints"][b["stance"] + "knee"][0]); swing_pk.append(max(cur)); cur = []
    n = sum(1 for a, b in zip(r, r[1:]) if a["stance"] != b["stance"])
    return dict(knee=float(st_knee), land=float(np.degrees(np.mean(land))), swing=float(np.degrees(np.mean(swing_pk))),
                pitch=float(np.degrees(-np.mean([x["pitch"] for x in r]))), step=(r[-1]["t"] - r[0]["t"]) / max(n, 1))


def nat_penalty(g):
    return (0.10 * max(0.0, g["knee"] - 8) + 0.05 * max(0.0, g["land"] - 8) + 0.02 * max(0.0, 55 - g["swing"])
            + 0.05 * max(0.0, abs(g["pitch"]) - 4) + 3.0 * max(0.0, g["step"] - 0.58) + 3.0 * max(0.0, 0.48 - g["step"]))


def cot(rec, M=MASS, t0=1.0):
    r = [x for x in rec if x["t"] >= t0]
    w = sum(max(0.0, v[3]) for x in r for v in x["joints"].values()) / 30
    return w / (M * (r[-1]["com"][0] - r[0]["com"][0]))
# (경로, 최소, 최대, 변화 폭)
SPACE = [
    (("swh", 0), 0.2, 0.9, 0.06), (("swh", 1), -0.2, 0.6, 0.06),
    (("swk", 0), -1.6, -0.6, 0.08), (("swk", 1), -0.4, 0.0, 0.04),
    (("swa", 0), -0.1, 0.4, 0.05), (("swa", 1), -0.2, 0.3, 0.05),
    (("stk", 0), -0.3, 0.05, 0.03), (("stk", 1), -0.3, 0.05, 0.03),
    (("sta", 0), -0.3, 0.3, 0.04), (("sta", 1), -0.5, 0.3, 0.05),
    (("cd", 0), 0.0, 1.0, 0.08), (("cd", 1), 0.0, 1.5, 0.1),
    (("cv", 0), 0.0, 0.5, 0.04), (("cv", 1), 0.0, 0.5, 0.04),
    (("kst", 0), 5, 250, 20), (("kst", 1), 5, 250, 20),
    (("po",), -120, 40, 10),
    (("gs", "hip"), 0.3, 1.5, 0.08), (("gs", "knee"), 0.2, 3.0, 0.1), (("gs", "ankle"), 0.3, 1.5, 0.08), (("gs", "torso"), 0.4, 1.5, 0.08),
    (("ksw", 0), 0.05, 1.5, 0.08), (("ksw", 1), 0.05, 1.5, 0.08), (("smooth",), 0.02, 0.15, 0.01), (("dt0",), 0.15, 0.4, 0.02), (("torso",), -0.25, 0.05, 0.02),
]


def get(P, path):
    if len(path) > 1 and isinstance(path[1], str):
        return P[path[0]].get(path[1], 1.0)
    v = P[path[0]]
    return v[path[1]] if len(path) > 1 else v


def put(P, path, x):
    if isinstance(path[1:] and path[1], str):
        d = dict(P[path[0]]); d[path[1]] = x; P[path[0]] = d
        return
    if len(path) == 1:
        P[path[0]] = x
    else:
        t = list(P[path[0]]); t[path[1]] = x; P[path[0]] = tuple(t)


def recovery(rec, M=MASS, g=9.81, t0=2.0):
    r = [x for x in rec if x["t"] >= t0]
    vx = np.array([x["vcom"][0] for x in r]); vz = np.array([x["vcom"][1] for x in r]); z = np.array([x["com"][1] for x in r])
    ke, pe = 0.5 * M * (vx ** 2 + vz ** 2), M * g * z
    pos = lambda a: np.clip(np.diff(a), 0, None).sum()
    wk, wp, we = pos(ke), pos(pe), pos(ke + pe)
    return (wk + wp - we) / (wk + wp)


def evaluate(P, seeds=(0, 1), t_end=8.0, push=False):
    sim.P.clear(); sim.P.update(P)
    out = []
    for sd in seeds:
        rec, cmds, fall, steps, _ = sim.run("fb", seed=sd, t_end=t_end, push=push)
        if fall is not None:
            return None
        v = (rec[-1]["com"][0] - rec[0]["com"][0]) / t_end
        sat = np.mean([abs(c[j]) >= JOINT[j[1:]][1] - 1e-6 for c in cmds[::10] for j in c])
        if not ((1.0 if MODE == "nat" else 0.9) <= v <= (1.6 if MODE != "rec" else 1.4)) or sat > 0.02:
            return None
        knee = np.mean([-x["joints"][x["stance"] + "knee"][0] for x in rec if x["t"] >= 1 and x["stance"]])
        # 디딤 무릎이 평균 12°보다 더 굽으면 1°마다 0.05 J/(kg·m)씩 벌점 (쪼그린 걸음 막기)
        if MODE == "nat":
            out.append((recovery(rec), v, sat, cot(rec) + nat_penalty(gait(rec))))
        else:
            out.append((recovery(rec), v, sat, cot(rec) + 0.05 * max(0.0, np.degrees(knee) - 12)))
    rec_ = float(min(o[0] for o in out)); c = float(max(o[3] for o in out))
    if MODE in ("cot", "nat"):
        if rec_ < (0.35 if MODE == "nat" else 0.4):
            return None
        return -c, rec_
    return rec_, float(np.mean([o[1] for o in out]))


def mutate(P, rng, scale):
    Q = copy.deepcopy(P)
    for path, lo, hi, s in SPACE:
        if rng.random() < 0.4:
            put(Q, path, float(np.clip(get(Q, path) + rng.normal(0, s * scale), lo, hi)))
    return Q


def job(a):
    P, seed = a
    return evaluate(P, t_end=12.0, push=True)


if __name__ == "__main__":
    rng = np.random.default_rng(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    best = copy.deepcopy(BASE)
    if "--resume" in sys.argv:
        best.update({k: tuple(v) if isinstance(v, list) else v for k, v in json.load(open("opt_best_1.json")).items()})
    fb = evaluate(best, t_end=12.0, push=True)
    print("base", fb, flush=True)
    score = fb[0] if fb else -1e9
    with Pool(8) as pool:
        for gen in range(int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 60):
            scale = (0.6 if gen < 30 else 0.35) if "--resume" in sys.argv else 1.5 if gen < 15 else 1.0 if gen < 40 else 0.6
            kids = [mutate(best, rng, scale) for _ in range(16)]
            res = pool.map(job, [(k, i) for i, k in enumerate(kids)])
            ok = [(r[0], r[1], k) for r, k in zip(res, kids) if r]
            if ok:
                r0, v, k = max(ok, key=lambda x: x[0])
                if r0 > score:
                    score, best = r0, k
            print(gen, f"ok {len(ok)}/16 best {score:.3f}", flush=True)
            json.dump(best, open("opt_best.json", "w"))
    print(json.dumps(best))
