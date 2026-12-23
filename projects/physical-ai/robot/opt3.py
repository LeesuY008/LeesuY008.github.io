"""걸음 찾기 3판: CMA-ES + C 시뮬레이션(fast.py). 나쁜 조건(밀기·지연 12 ms·모터 12 ms·잡음 10배)에서도 넘어지지 않고 *목표 속도로 계속 걸어야* 좋은 점수.
  python opt3.py --tag w4 --v 1.111 --gait walk --start a.json[,b.json] --sec 500 --procs 2 → opt3_<tag>.json"""
import argparse, copy, json, os, time, numpy as np
from multiprocessing import Pool
import biped, sim, fast, opt, opt2
from biped import JOINT
RATED = {}
if biped.MOTORS != "none":
    import motors
    RATED = {j: motors.M[n]["rated"] for j, n in zip(("hip", "knee", "ankle"), biped.MOTORS.split(","))}
LIM = {k: v[1] for k, v in JOINT.items()}
if os.environ.get("WIDE"):                          # 빠른 뛰기: 다리를 더 크게·빨리 휘두르고 몸을 더 숙일 수 있게 범위를 넓힌다
    W = {("swh", 0): (.2, 1.3), ("swk", 0): (-1.8, -.6), ("cv", 0): (0, .7), ("cv", 1): (0, .7), ("dt0",): (.10, .4), ("torso",): (-.4, .05), ("smooth",): (.01, .15),
         ("vx0",): (.6, 5), ("kst", 0): (5, 400), ("kst", 1): (5, 400), ("po",): (-160, 60), ("sta", 1): (-.6, .3), ("gs", "hip"): (.3, 3), ("gs", "ankle"): (.3, 2.5), ("gs", "torso"): (.4, 2.5)}
    if os.environ["WIDE"] == "2": opt.SPACE += [(("air", 0), -.5, .6, .08), (("air", 1), -1.8, -.2, .08), (("kf",), -30, 200, 15)]
    opt.SPACE[:] = [(p, *W.get(p, (a, b)), c) for p, a, b, c in opt.SPACE]
SP = opt.SPACE; LO = np.array([s[1] for s in SP]); HI = np.array([s[2] for s in SP]); SC = np.array([s[3] for s in SP]); NZ = dict(sim.NOISE)
# (이름, 지연, 모터 응답, 잡음 배율, 토크 한계 비율, 잡음 씨앗). 모두 7초에 42 N·s로 민다. 사양표(spec.py)는 씨앗 0~2를 쓰므로 여기서는 다른 씨앗을 쓴다
CONDS = [("밀기", .001, .001, 1, 1, 11), ("지연12", .012, .001, 1, 1, 12), ("모터12", .001, .012, 1, 1, 13), ("잡음10", .001, .001, 10, 1, 14),
         ("지연5", .005, .001, 1, 1, 15), ("지연10", .010, .001, 1, 1, 16), ("토크85", .001, .001, 1, .85, 17), ("모터5", .001, .005, 3, 1, 18),
         ("밀기2", .001, .001, 1, 1, 19), ("지연8", .008, .001, 1, 1, 20)]

if os.environ.get("LAT4"):                          # 실제 로봇에 흔한 지연 4 ms 를 여러 잡음으로 (씨앗 하나에만 맞춰지는 것을 막는다)
    CONDS = [("밀기", .001, .001, 1, 1, 11), ("잡음10", .001, .001, 10, 1, 14), ("토크85", .001, .001, 1, .85, 17), ("모터10", .001, .010, 1, 1, 13)] + \
            [(f"지연4{c}", .004, .001, 1, 1, 21 + i) for i, c in enumerate("abcd")] + [("지연7", .007, .001, 1, 1, 25), ("잡음10b", .001, .001, 10, 1, 26)]

if os.environ.get("ROB"):                           # 통과율 자체를 올린다: 자주 만나는 조건을 여러 잡음으로 (시험용 씨앗 1000~1039 와 겹치지 않게)
    CONDS = [(f"{n}{i}", l, .001, z, 1, 2000 + 10 * j + i) for i in range(6) for j, (n, l, z) in enumerate((("보통", .001, 1), ("지연2", .002, 1), ("지연3", .003, 1), ("잡음10", .001, 10)))]

if os.environ.get("HARD"):                          # 더 센 떠밀림(50 N·s)과 늦은 제어(5~6 ms)도 버티게. 이름에 힘을 적는다
    CONDS = [(n + str(i), l, .001, z, 1, 3000 + 10 * j + i) for i in range(4) for j, (n, l, z) in enumerate((("보통", .001, 1), ("F500 ", .001, 1), ("지연5 ", .005, 1), ("F460 지연3 ", .003, 1), ("지연6 ", .006, 1), ("잡음10 ", .001, 10)))]


def cond(c, gait, vt):
    """0 = 통과. 넘어지면 3~5, 마지막 2.5초 속도가 목표의 75% 아래(또는 140% 위)면 모자란 만큼."""
    nm, lat, mot, nz, tq, sd = c; sim.PUSH_F = float(nm[1:4]) if nm[0] == "F" else 420.
    sim.LATENCY, sim.MOTOR_TAU = lat, mot; sim.NOISE.update({k: v * nz for k, v in NZ.items()})
    for k in JOINT: JOINT[k] = (JOINT[k][0], LIM[k] * tq) + JOINT[k][2:]
    try: rec, _, fall = fast.run(sd, True, lite=True)
    finally:
        for k in JOINT: JOINT[k] = (JOINT[k][0], LIM[k]) + JOINT[k][2:]
        sim.LATENCY, sim.MOTOR_TAU = .001, .001; sim.NOISE.update(NZ); sim.PUSH_F = 420.
    if fall is not None: return 3 + 2 * (1 - fall / 12)
    a, b = [x for x in rec if x["t"] >= 9.5][0], rec[-1]; q = (b["com"][0] - a["com"][0]) / (b["t"] - a["t"]) / vt
    e = 0.0
    if os.environ.get("LIMP"):                      # 떠밀린 뒤에도 관절이 설계 한계 1° 안쪽에 머물게 (무릎 펴짐은 한계까지)
        x = np.degrees(fast.EXT)
        for i, k in enumerate(("hip", "knee", "ankle")):
            lo, hi = np.degrees(JOINT[k][0]); e += max(0, lo + 1 - x[2 * i]) + max(0, x[2 * i + 1] - (hi - .5 if k == "knee" else hi - 1))
    return min(3.0, 3 * max(0, .75 - q) + 3 * max(0, q - 1.4)) + min(2.5, float(os.environ.get("LIMP", 0)) * e)


def nominal(gait, vt, sd):
    rec, sat, fall = fast.run(sd, False)
    if fall is not None: return 40 - fall, None
    late = [x for x in rec if x["t"] >= 8]; vl = (late[-1]["com"][0] - late[0]["com"][0]) / (late[-1]["t"] - late[0]["t"])
    if not .6 * vt < vl < 1.5 * vt: return 20 + min(8, 5 * abs(vl - vt) / vt), None
    try: pen, g, v, fl = opt2.penalty(rec, gait, vt)
    except Exception: return 28, None
    c = opt.cot(rec); s = c + pen + 6 * max(0, abs(vl - vt) - .05) + 50 * max(0, sat - .01)
    if os.environ.get("FAST"): return .3 * s + 25 * max(0, abs(vl - vt) - .05), dict(g, v=v, vlate=vl, flight=fl, cot=c, rec=opt.recovery(rec), sat=sat)   # 1단계: 속도 먼저
    if os.environ.get("IMP"):                       # 착지 충격(순간 최대 지면반력)이 체중의 3배를 넘으면 추가 벌점
        s += float(os.environ["IMP"]) * max(0, max(max(x["grf"]["L"][1], x["grf"]["R"][1]) for x in rec if x["t"] >= 2) / (biped.MASS * 9.81) - 3)
    s += float(os.environ.get("SPW", 0)) * max(0, abs(vl - vt) - .05)      # 다듬는 동안 속도를 잃지 않게
    if RATED:                                       # 실제 구동기를 쓸 때: RMS 토크가 정격의 85%를 넘으면 벌점(발열)
        for k, r in RATED.items():
            q = np.sqrt(np.mean([x["joints"][a + k][2] ** 2 for x in rec if x["t"] >= 2 for a in "LR"])) / r
            s += (float(os.environ.get("HEAT", 1.5)) if gait == "run" or k == "ankle" and os.environ.get("HEAT") else 8) * max(0.0, q - .85)
    if os.environ.get("STOP"):                      # 멈춤턱까지 남는 각도: 엉덩이·발목·무릎 굽힘 5°, 무릎 펴짐 1°
        for k in ("hip", "knee", "ankle"):
            a = np.degrees([x["joints"][l + k][0] for x in rec if x["t"] >= 2 for l in "LR"]); lo, hi = np.degrees(JOINT[k][0])
            s += float(os.environ["STOP"]) * (max(0, 5 - (a.min() - lo)) + max(0, (1 if k == "knee" else 5) - (hi - a.max())))
    return s, dict(g, v=v, vlate=vl, flight=fl, cot=c, rec=opt.recovery(rec), sat=sat)


def f(a):
    P, gait, vt, cut, full = (*a, False)[:5]; sim.P.clear(); sim.P.update(P); n = [nominal(gait, vt, 0)]
    if n[0][0] < cut: n.append(nominal(gait, vt, 1))
    s = max(x[0] for x in n)
    if s >= cut: return s + 8, None, None          # 나머지 시험을 해도 이길 수 없음
    h = []
    for c in (CONDS if full else CONDS[:12] if os.environ.get("HARD") else CONDS[::2]):      # 탐색 중에는 조건마다 씨앗 하나, 확인(check3.py) 때는 둘 다
        h.append(round(cond(c, gait, vt), 2))
        if s + sum(h) > cut: return s + sum(h) + 4, None, None
    return s + (.5 if os.environ.get("FAST") else 1.0) * sum(h), n[0][1], h


def vec(P): return np.array([float(opt.get(P, s[0])) for s in SP])
def par(P0, x):
    Q = copy.deepcopy(P0)
    for s, v in zip(SP, x): opt.put(Q, s[0], float(v))
    return Q


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("tag", "gait", "start"): ap.add_argument("--" + k)
    ap.add_argument("--v", type=float); ap.add_argument("--sec", type=float, default=500); ap.add_argument("--procs", type=int, default=2); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--sigma", type=float, default=.5); ap.add_argument("--full", action="store_true")
    A = ap.parse_args(); rng = np.random.default_rng(A.seed); T0 = time.time(); starts = [opt2.load(x) for x in A.start.split(",")]
    if os.environ.get("WIDE") == "2":
        for p in starts: p.setdefault("air", (.1, -.9)); p.setdefault("kf", 0.0)
    with Pool(A.procs) as pool:
        r = pool.map(f, [(p, A.gait, A.v, 1e9, A.full) for p in starts]); i = int(np.argmin([x[0] for x in r])); best, bs, info = starts[i], r[i][0], r[i]
        json.dump(best, open(f"opt3_{A.tag}.json", "w"))
        print("start", [round(x[0], 2) for x in r], info[2], flush=True)
        n = len(SP); lam = 20; mu = 10; w = np.log(mu + .5) - np.log(np.arange(1, mu + 1)); w /= w.sum(); me = 1 / (w ** 2).sum()
        cc = (4 + me / n) / (n + 4 + 2 * me / n); cs = (me + 2) / (n + me + 5); c1 = 2 / ((n + 1.3) ** 2 + me); cm = min(1 - c1, 2 * (me - 2 + 1 / me) / ((n + 2) ** 2 + me)); ds = 1 + cs; chi = n ** .5 * (1 - 1 / (4 * n) + 1 / (21 * n * n))
        m = vec(best) / SC; C = np.eye(n); pc = np.zeros(n); ps = np.zeros(n); sg = A.sigma; g = 0
        while time.time() - T0 < A.sec:
            ev, B = np.linalg.eigh(C); D = np.sqrt(np.maximum(ev, 1e-12)); Y = (rng.standard_normal((lam, n)) * D) @ B.T
            X = np.clip((m + sg * Y) * SC, LO, HI); Y = (X / SC - m) / sg; X[-1] = X[-1] if g % 5 else vec(best)
            if not g % 5: Y[-1] = (X[-1] / SC - m) / sg
            K = [par(best, x) for x in X]; R = pool.map(f, [(k, A.gait, A.v, bs + 5, A.full) for k in K], chunksize=1); o = np.argsort([x[0] for x in R])
            if R[o[0]][0] < bs - 1e-9: bs, best, info = R[o[0]][0], K[o[0]], R[o[0]]; json.dump(best, open(f"opt3_{A.tag}.json", "w"))
            yw = w @ Y[o[:mu]]; m = m + sg * yw; ps = (1 - cs) * ps + (cs * (2 - cs) * me) ** .5 * (B @ ((B.T @ yw) / D)); hs = np.linalg.norm(ps) / (1 - (1 - cs) ** (2 * (g + 1))) ** .5 < (1.4 + 2 / (n + 1)) * chi
            pc = (1 - cc) * pc + hs * (cc * (2 - cc) * me) ** .5 * yw; C = (1 - c1 - cm) * C + c1 * np.outer(pc, pc) + cm * (Y[o[:mu]].T * w) @ Y[o[:mu]]; sg = min(1.5, sg * np.exp((cs / ds) * (np.linalg.norm(ps) / chi - 1))); g += 1
            if g % 5 == 0: print(f"{time.time()-T0:.0f}s g{g} best {bs:.2f} med {R[o[lam//2]][0]:.2f} sg {sg:.2f}", {k: round(v, 2) for k, v in (info[1] or {}).items()}, info[2], flush=True)
    print("END", g, bs)
