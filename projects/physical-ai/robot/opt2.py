"""목표 속도·걸음새(걷기/뛰기)에 맞는 제어 매개변수 찾기: (1+λ) 진화 전략.
  python opt2.py --tag w4 --v 1.111 --gait walk --start params.json --gens 60 [--seed 1] [--big]
점수 = −(이동 비용 + 사람 걸음과의 차이 벌점 + 속도 벌점). 넘어지거나 토크 한계 포화 2% 이상이면 탈락."""
import argparse, copy, json, numpy as np
from multiprocessing import Pool
import sim, opt
from biped import JOINT, MASS

ap = argparse.ArgumentParser()
ap.add_argument("--tag"); ap.add_argument("--v", type=float); ap.add_argument("--gait", default="walk")
ap.add_argument("--start"); ap.add_argument("--gens", type=int, default=60); ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--sec", type=float, default=1e9)
ap.add_argument("--procs", type=int, default=10)
ap.add_argument("--big", action="store_true")
ap.add_argument("--robust", action="store_true", help="지연 12 ms·모터 응답 12 ms·잡음 10배에서도 넘어지지 않아야 통과")
A = ap.parse_args() if __name__ == "__main__" else None

SPACE = opt.SPACE + [(("vx0",), 0.6, 3.5, 0.1), (("kstk", 0), 0.1, 2.0, 0.1), (("kstk", 1), 0.1, 2.0, 0.1)]
opt.SPACE[:] = SPACE                      # mutate()가 이 목록을 쓰도록


def load(f):
    P = copy.deepcopy(opt.BASE)
    P.setdefault("kstk", (1.0, 1.0))
    P.update({k: tuple(v) if isinstance(v, list) else v for k, v in json.load(open(f)).items()})
    return P


def measure(rec):
    r = [x for x in rec if x["t"] >= 2.0]
    v = (r[-1]["com"][0] - r[0]["com"][0]) / (r[-1]["t"] - r[0]["t"])
    flight = np.mean([x["grf"]["L"][1] < 30 and x["grf"]["R"][1] < 30 for x in r])
    return v, float(flight)


def penalty(rec, gait, vt):
    g = opt.gait(rec)
    v, flight = measure(rec)
    pen = 6.0 * max(0.0, abs(v - vt) - 0.03)
    if gait == "walk":
        st = 0.55 * (1.111 / vt) ** 0.4                     # 사람의 속도별 한 걸음 시간(대략)
        pen += (0.10 * max(0.0, g["knee"] - 8) + 0.05 * max(0.0, g["land"] - 8) + 0.02 * max(0.0, 55 - g["swing"])
                + 0.05 * max(0.0, abs(g["pitch"]) - 4) + 3.0 * max(0.0, abs(g["step"] - st) - 0.04)
                + 2.0 * max(0.0, 0.30 - opt.recovery(rec)) + 3.0 * max(0.0, flight - 0.02))
        # 착지 충격: 사람 뒤꿈치 착지는 체중의 약 1.2배. 딱딱한 발이 쿵 하고 떨어지면 감속기가 망가지므로 2.5배를 넘으면 벌점
        r = [x for x in rec if x["t"] >= 2.0]
        peak = max(max(x["grf"]["L"][1], x["grf"]["R"][1]) for x in r) / (MASS * 9.81)
        pen += 0.3 * max(0.0, peak - 2.5)
    else:   # 뛰기
        # 한 번 디딜 때 발이 땅에서 튀었다 다시 닿으면(되튐) 벌점, 지면반력이 체중의 3배를 넘으면 벌점(사람은 약 2.5~3배)
        r = [x for x in rec if x["t"] >= 2.0]
        seg = {"L": 0, "R": 0}
        for side in "LR":
            on = [x["grf"][side][1] > 30 for x in r]
            seg[side] = sum(1 for a_, b_ in zip(on, on[1:]) if b_ and not a_)
        bounce = (seg["L"] + seg["R"]) / max(1, sum(1 for a_, b_ in zip(r, r[1:]) if a_["stance"] != b_["stance"])) - 1
        peak = max(max(x["grf"]["L"][1], x["grf"]["R"][1]) for x in r) / (MASS * 9.81)
        pen += 1.5 * max(0.0, bounce) + 0.3 * max(0.0, peak - 3.0)
        # 두 발이 모두 뜨는 구간(체공)이 있고, 흔들다리 무릎을 깊게 접고, 몸통은 조금만 숙임
        pen += (4.0 * max(0.0, 0.20 - flight) + 0.02 * max(0.0, 85 - g["swing"]) + 0.05 * max(0.0, abs(g["pitch"]) - 8)
                + 3.0 * max(0.0, g["step"] - 0.40) + 3.0 * max(0.0, 0.28 - g["step"]))
    return pen, g, v, flight


def hard_ok(P, gait):
    """실제 로봇 조건을 나쁘게 해도 버티는지: 지연 12 ms, 모터 응답 12 ms, 센서 잡음 10배 (각각 따로, 잡음 씨앗 2개)."""
    noise0 = dict(q=0.0005, dq=0.01, pitch=0.003, gyro=0.01, vcom=0.02)
    ok = True
    for (lat, mot, nz), sd in [(c, sd) for c in ((0.012, 0.001, 1), (0.001, 0.012, 1), (0.001, 0.001, 10)) for sd in (2, 3)]:
        sim.LATENCY, sim.MOTOR_TAU = lat, mot
        sim.NOISE.update({k: v * nz for k, v in noise0.items()})
        _, _, fall, _, _ = sim.run("fb", seed=sd, t_end=12.0, push=(gait == "walk"), stop=True)
        ok = ok and fall is None
        if not ok:
            break
    sim.LATENCY, sim.MOTOR_TAU = 0.001, 0.001
    sim.NOISE.update(noise0)
    return ok


def evaluate(P, gait, vt, seeds=(0, 1), robust=False, floor=-1e18):
    sim.P.clear(); sim.P.update(P)
    worst = None
    for sd in seeds:
        # 속도·걸음은 밀지 않은 실행에서 잰다 (밀기가 느려지던 걸음을 다시 빠르게 해 주는 착시를 막음)
        rec, cmds, fall, steps, _ = sim.run("fb", seed=sd, t_end=12.0, push=False, stop=True)
        if fall is not None:
            return None
        late = [x for x in rec if x["t"] >= 8.0]
        v_late = (late[-1]["com"][0] - late[0]["com"][0]) / (late[-1]["t"] - late[0]["t"])
        if abs(v_late - vt) > 0.25 * vt:                 # 끝까지 목표 속도를 유지해야 함 (서서히 멈추는 걸음은 탈락)
            return None
        pen, g, v, flight = penalty(rec, gait, vt)
        pen += 6.0 * max(0.0, abs(v_late - vt) - 0.05)
        if -(opt.cot(rec) + pen) <= floor:               # 점수는 씨앗별 최솟값이라 이미 진 후보는 나머지 시험을 건너뛴다
            return None
        if gait == "walk":                               # 밀기는 버티기만 확인
            _, _, fall2, _, _ = sim.run("fb", seed=sd, t_end=12.0, push=True, stop=True)
            if fall2 is not None:
                return None
        sat = np.mean([abs(c[j]) >= JOINT[j[1:]][1] - 1e-6 for c in cmds[::10] for j in c])
        if sat > 0.02:
            return None
        if v < 0.6 * vt or v > 1.6 * vt:                 # 제자리걸음·폭주 같은 엉뚱한 답은 탈락 (이동 비용 계산이 깨짐)
            return None
        sc = -(opt.cot(rec) + pen)
        if worst is None or sc < worst[0]:
            worst = (sc, dict(g, v=v, flight=flight, cot=opt.cot(rec), rec=opt.recovery(rec)))
    if robust and not hard_ok(P, gait):
        return None
    return worst


def job(a):
    return evaluate(*a[:3], floor=a[3])


def robust_job(a):
    P, gait = a
    sim.P.clear(); sim.P.update(P)
    return hard_ok(P, gait)


if __name__ == "__main__":
    import time; T0 = time.time()
    rng = np.random.default_rng(A.seed)
    best = load(A.start)
    res = evaluate(best, A.gait, A.v, robust=A.robust)
    score = res[0] if res else -1e9
    print("base", res, flush=True)
    log = open(f"opt2_{A.tag}.log", "w")
    with Pool(A.procs) as pool:
        for gen in range(A.gens):
            if time.time() - T0 > A.sec:
                break
            scale = (1.5 if gen < A.gens * 0.3 else 1.0 if gen < A.gens * 0.7 else 0.5) if A.big else (0.6 if gen < A.gens / 2 else 0.35)
            kids = [opt.mutate(best, rng, scale) if True else None for _ in range(20)]
            for k in kids:                                  # 출발 속도도 함께 흔든다
                if rng.random() < 0.4:
                    k["vx0"] = float(np.clip(k.get("vx0", 1.1) + rng.normal(0, 0.1 * scale), 0.6, 3.5))
            out = pool.map(job, [(k, A.gait, A.v, score) for k in kids], chunksize=1)
            ok = sorted([(o, k) for o, k in zip(out, kids) if o and o[0] > score], key=lambda x: -x[0][0])
            if A.robust and ok:                              # 더 나은 후보만 나쁜 하드웨어 조건 시험 (시간 절약)
                passed = pool.map(robust_job, [(k, A.gait) for _, k in ok[:10]])
                ok = [c for c, p_ in zip(ok[:10], passed) if p_]
            if ok:
                o, k = ok[0]
                score, best, res = o[0], k, o
            line = f"{gen} ok {len(ok)}/20 best {score:.3f} {json.dumps({a: round(b, 3) for a, b in res[1].items()}) if res else ''}"
            print(line, flush=True); log.write(line + "\n"); log.flush()
            json.dump(best, open(f"opt2_{A.tag}.json", "w"))
