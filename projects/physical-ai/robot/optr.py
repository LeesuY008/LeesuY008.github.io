"""사람 같은 뛰기 찾기: CMA-ES + run2 제어기. python optr.py --tag T --v 2.5 [--start a.json] --sec 60 --procs 2 --stage 1|2|3
1 = 밀지 않고 버티기+속도+모양, 2 = 떠밀려도 버티기 추가, 3 = 관절 한계·모터·충격을 더 엄하게"""
import argparse, copy, json, os, time, numpy as np
from multiprocessing import Pool
import biped, sim, fast, run2, human_run, motors, opt2
from biped import JOINT, MASS
fast.LOG = 100
RATED = {j: motors.M[n]["rated"] for j, n in zip(("hip", "knee", "ankle"), biped.MOTORS.split(","))}; NZ = dict(sim.NOISE)
WALK = os.environ.get("WALK"); STOP = {"hip": (.17, 1500, 60), "ankle": (.10, 1500, 30)}
#            최소 최대 변화폭
B = dict(T=(.55, .85, .03), v0=(1.5, 7, .2), cv=(0, .5, .04), cx=(-1, 1, .1), torso=(-.35, .05, .03), kpT=(200, 2500, 150), kdT=(20, 300, 15), kpH=(80, 1200, 60), kdH=(5, 80, 4), kpK=(50, 1200, 60), kdK=(1, 40, 2),
         kpk=(30, 600, 30), kdk=(1, 30, 1.5), kpA=(30, 900, 50), kdA=(1, 30, 1.5), kpa=(20, 300, 15), kda=(1, 15, .7), po=(0, 170, 12), poc=(.15, .4, .02), pow=(.04, .16, .01), kf=(-60, 170, 12), kfc=(.05, .35, .02), kfw=(.04, .16, .01),
         hf=(-80, 80, 8), gv=(-.5, 1.5, .1), smooth=(.003, .05, .004), fl=(.25, .5, .03), ft=(0, 1, .15), ta=(0, 1, .12))
B["ds"] = B["ct"] = (0, .001, .0001); PKL = 3
if WALK: B.update(T=(.8, 2.2, .04), v0=(.4, 3, .1), poc=(.3, .65, .02), kf=(-60, 60, 6), kfc=(.05, .6, .03), ds=(0, 2.5, .1), ct=(0, 1.2, .08), cv=(0, .8, .04)); PKL = 1.5; STOP["knee"] = (.03, 1500, 20)
NP = len(run2.NAMES)
LO, HI, SC = (np.array([B[k][i] for k in run2.NAMES] + [x for x in ((-.9, -2.1, -.7), (1.2, .1, .6), (.05, .06, .05))[i] for _ in range(10)]) for i in range(3))


def unvec(x):
    q = dict(zip(run2.NAMES, map(float, x[:NP]))); q.update({c: [float(a) for a in x[NP + 10 * i:NP + 10 + 10 * i]] for i, c in enumerate(run2.CURV)}); return q


def shape(rec):
    """주기별 평균 곡선(50칸)과 접지비·걸음 수·오르내림. 착지 = 지면반력이 30 N을 넘는 순간."""
    r = [x for x in rec if x["t"] >= 3]; t = np.array([x["t"] for x in r]); cs, duty, per, bad = [], [], [], 0
    for s in "LR":
        on = np.array([x["grf"][s][1] > 30 for x in r]); up = np.where(on[1:] & ~on[:-1])[0] + 1; keep = []
        for i in up:
            if keep and t[i] - t[keep[-1]] < .3: bad += 1
            else: keep.append(i)
        A = np.degrees(np.array([[x["pitch"] + x["joints"][s + "hip"][0], -x["joints"][s + "knee"][0], x["joints"][s + "ankle"][0]] for x in r]))
        for a, b in zip(keep, keep[1:]):
            g = np.linspace(t[a], t[b], 50, endpoint=False); cs.append([np.interp(g, t, A[:, k]) for k in range(3)]); duty.append(on[a:b].mean()); per.append(t[b] - t[a])
    if len(cs) < 8: return None
    z = np.array([x["com"][1] for x in r]); n = max(5, int(np.mean(per) * 50)); osc = np.mean([np.ptp(z[i:i + n]) for i in range(0, len(z) - n, n)])
    return dict(c=np.mean(cs, 0), sd=float(np.mean(np.std(cs, 0))), duty=float(np.mean(duty)), spm=120 / float(np.mean(per)), osc=100 * float(osc), bad=bad / len(cs), lean=float(-np.degrees(np.mean([x["pitch"] for x in r]))),
                flight=float(np.mean([x["grf"]["L"][1] < 30 and x["grf"]["R"][1] < 30 for x in r])))


_T = {}; SH = float(os.environ.get("SHAPE", 1))      # 사람 모양에 주는 비중
def tcurve(v):
    if v not in _T:
        h = human_run.target(v); _T[v] = (np.array([[run2.curve(h[c], f)[0] for f in np.linspace(0, 1, 50, endpoint=False)] for c in run2.CURV]), h)
    return _T[v]


def lims():
    x = np.degrees(fast.EXT); e = 0
    for i, k in enumerate(("hip", "knee", "ankle")):
        lo, hi = np.degrees(JOINT[k][0]); e += max(0, lo + 1 - x[2 * i]) + max(0, x[2 * i + 1] - (hi if k == "knee" else hi - 1))
    return e


def nominal(vt, sd, stage):
    rec, sat, fall = fast.run(sd, False)
    if fall is not None: return 200 - 10 * fall, None
    if len(rec) < 900: return 250, None
    e = lims(); a, b = [x for x in rec if x["t"] >= 6][0], rec[-1]; v = (b["com"][0] - a["com"][0]) / (b["t"] - a["t"]); S = shape(rec)
    if S is None: return 75 + 5 * abs(v - vt), None
    C, h = tcurve(vt); rm = np.sqrt(((S["c"] - C) ** 2).mean(1)); r = [x for x in rec if x["t"] >= 3]; W = MASS * 9.81
    pk = [max(x["grf"][s][1] for x in r) / W for s in "LR"]; pk = max(pk)
    rms = {k: float(np.sqrt(np.mean([x["joints"][s + k][2] ** 2 for x in r for s in "LR"])) / RATED[k]) for k in RATED}
    s = float(os.environ.get("SPD", 24)) * max(0, abs(v - vt) / vt - .02) + SH * (.10 * rm[0] + .07 * rm[1] + .07 * rm[2] + .4 * abs(min(0, S["osc"] - .75 * h["osc"]))) + .4 * max(0, S["osc"] - 1.3 * h["osc"]) + 15 * max(0, abs(S["duty"] - h["duty"]) - .03) \
        + SH * .04 * max(0, abs(S["spm"] - h["spm"]) - 6) + float(os.environ.get("LEAN", .5)) * max(0, abs(S["lean"] - h["lean"]) - 4) + 4 * S["bad"] + .3 * S["sd"] + (1 if stage < 3 else 2.5) * max(0, pk - PKL) + (.3 if stage < 3 else 1) * e + 30 * max(0, sat - .02)
    if WALK:      # 걷기에서 눈에 띄는 곳: 무릎을 펴고 뒤꿈치로 딛기, 발목으로 밀고 떠나기, 다리를 흔들 때 발끝을 너무 들지 않기, 두 발 디딤
        c = S["c"]; k0 = max(c[1][0], c[1][49]); s += SH * (.12 * max(0, k0 - 9) + .08 * max(0, c[1][45] - 25) + .08 * max(0, c[2][28:34].min() + 8) + .06 * max(0, c[2][35:].max() - 6) + .06 * max(0, c[1][25:].max() - 66)) + 25 * max(0, h["duty"] - S["duty"] - .02)
    s += (1 if stage < 3 else 4) * sum(max(0, q - (.95 if k != "hip" else 1.0)) for k, q in rms.items())
    return s, dict(v=v * 3.6, rm=rm.round(1).tolist(), osc=S["osc"], duty=S["duty"], fl=S["flight"], spm=S["spm"], lean=S["lean"], pk=pk, rms={k: round(q, 2) for k, q in rms.items()}, sat=sat, e=e)


FS = [float(x) for x in os.environ.get("PUSH", "420").split(",")]      # 미는 힘(N, 0.1초). 단계적으로 키운다
CONDS = [(l, z, 2000 + 10 * j + i, F) for i in range(int(os.environ.get("NS", 3))) for F in FS for j, (l, z) in enumerate(((.001, 1), (.003, 1), (.001, 10), (float(os.environ.get("LAT4", .002)), 1)))]


def pushed(vt, c):
    lat, nz, sd, sim.PUSH_F = c; fast.LOG = 20; sim.LATENCY = lat; sim.NOISE.update({k: v * nz for k, v in NZ.items()})
    try: rec, _, fall = fast.run(sd, True, lite=True)
    finally: sim.LATENCY = .001; sim.NOISE.update(NZ); sim.PUSH_F = 420.; fast.LOG = 100
    if fall is not None: return 2 + 8 * (1 - fall / 12)
    a, b = [x for x in rec if x["t"] >= 9.5][0], rec[-1]; q = (b["com"][0] - a["com"][0]) / (b["t"] - a["t"]) / vt
    return min(3, 3 * max(0, .75 - q) + 3 * max(0, q - 1.4)) + min(2.5, float(os.environ.get("LIMP", .35)) * lims()) + float(os.environ.get("KN", 0)) * max(0, fast.L.get_impact() / 1000 - 3.9)


def setp(q, vx=None):
    sim.P.clear(); sim.P.update(copy.deepcopy(opt2.opt.BASE)); sim.P.update(run2=q, vx0=min(q["v0"], 4.5) * .8 if vx is None else vx, torso=q["torso"], stop=STOP)


def f(a):
    x, vt, stage, cut = a; setp(unvec(x)); s, i = nominal(vt, 0, stage)
    if i is None or stage == 1 or s >= cut: return s + (0 if stage == 1 or i is None else 20), i, None
    s2, _ = nominal(vt, 1, stage); s = max(s, s2); h = []
    for c in CONDS:
        h.append(round(float(pushed(vt, c)), 2))
        if s + sum(h) > cut: return s + sum(h) * len(CONDS) / len(h) * .5 + 5, i, None
    return s + sum(h), i, h


def save(tag, x):
    setp(unvec(x)); json.dump(sim.P, open(f"optr_{tag}.json", "w"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--tag"); ap.add_argument("--start", default="")
    for k, d in (("v", 2.5), ("sec", 60.), ("sigma", .5)): ap.add_argument("--" + k, type=float, default=d)
    for k, d in (("procs", 2), ("seed", 0), ("stage", 1), ("lam", 24)): ap.add_argument("--" + k, type=int, default=d)
    A = ap.parse_args(); rng = np.random.default_rng(A.seed); T0 = time.time()
    st = [np.array(run2.vec(json.load(open(x))["run2"] if x else human_run.start(A.v))) for x in A.start.split(",")]; st = [np.clip(x, LO, HI) for x in st]
    with Pool(A.procs) as pool:
        r = pool.map(f, [(x, A.v, A.stage, 1e9) for x in st]); i = int(np.argmin([y[0] for y in r])); best, bs, info = st[i], r[i][0], r[i]; save(A.tag, best); print("start", [round(float(y[0]), 2) for y in r], flush=True)
        n = len(LO); lam = A.lam; mu = lam // 2; w = np.log(mu + .5) - np.log(np.arange(1, mu + 1)); w /= w.sum(); me = 1 / (w ** 2).sum()
        cc = (4 + me / n) / (n + 4 + 2 * me / n); cs = (me + 2) / (n + me + 5); c1 = 2 / ((n + 1.3) ** 2 + me); cm = min(1 - c1, 2 * (me - 2 + 1 / me) / ((n + 2) ** 2 + me)); ds = 1 + cs; chi = n ** .5 * (1 - 1 / (4 * n) + 1 / (21 * n * n))
        m = best / SC; C = np.eye(n); pc = np.zeros(n); ps = np.zeros(n); sg = A.sigma; g = 0
        while time.time() - T0 < A.sec:
            if g % 5 == 0: ev, BB = np.linalg.eigh(C); D = np.sqrt(np.maximum(ev, 1e-12))
            Y = (rng.standard_normal((lam, n)) * D) @ BB.T; X = np.clip((m + sg * Y) * SC, LO, HI)
            if g % 5 == 0: X[-1] = best
            Y = (X / SC - m) / sg; R = pool.map(f, [(x, A.v, A.stage, bs + 6) for x in X], chunksize=1); o = np.argsort([x[0] for x in R])
            if R[o[0]][0] < bs - 1e-9: bs, best, info = R[o[0]][0], X[o[0]], R[o[0]]; save(A.tag, best)
            yw = w @ Y[o[:mu]]; m = m + sg * yw; ps = (1 - cs) * ps + (cs * (2 - cs) * me) ** .5 * (BB @ ((BB.T @ yw) / D)); hs = np.linalg.norm(ps) / (1 - (1 - cs) ** (2 * (g + 1))) ** .5 < (1.4 + 2 / (n + 1)) * chi
            pc = (1 - cc) * pc + hs * (cc * (2 - cc) * me) ** .5 * yw; C = (1 - c1 - cm) * C + c1 * np.outer(pc, pc) + cm * (Y[o[:mu]].T * w) @ Y[o[:mu]]; sg = min(1.2, sg * np.exp((cs / ds) * (np.linalg.norm(ps) / chi - 1))); g += 1
            if g % 20 == 0: print(f"{time.time()-T0:.0f}s g{g} best {bs:.2f} med {R[o[lam//2]][0]:.1f} sg {sg:.2f}", {k: (round(float(v), 2) if not isinstance(v, (list, dict)) else v) for k, v in (info[1] or {}).items()}, info[2], flush=True)
    print("END", g, round(float(bs), 2), {k: (round(float(v), 2) if not isinstance(v, (list, dict)) else v) for k, v in (info[1] or {}).items()}, info[2])
