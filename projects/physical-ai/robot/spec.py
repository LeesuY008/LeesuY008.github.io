"""시뮬레이션 결과로 실제 로봇 요구 사양을 뽑는다 → robot_spec.json

1) 관절별 최대·평균(RMS) 토크, 최대 각속도, 최대 출력, 토크-속도 점
2) 하드웨어 한계 시험: 제어 지연, 모터 토크 한계, 센서 잡음을 바꿔 가며 계속 걷는지(멈춰 서도 실패)
3) 크기 바꾸기(프루드 상사): 사람 크기 결과를 작은 로봇으로 옮긴 값
"""
import copy
import json
from multiprocessing import Pool

import numpy as np

import biped
import sim
from biped import JOINT, MASS, SEG, ANKLE_H
ROBOT_KG = biped.DESIGN["total"]      # 로봇만의 무게. MASS 에는 로봇에 얹히는 옆 지지 팔 몫이 더 들어 있다

JN = [s + k for s in "LR" for k in ("hip", "knee", "ankle")]


def requirements(rec):
    out = {}
    for k in ("hip", "knee", "ankle"):
        tau = np.array([r["joints"][s + k][2] for r in rec for s in "LR"])
        om = np.array([r["joints"][s + k][1] for r in rec for s in "LR"])
        pw = tau * om
        out[k] = dict(
            peak_torque=round(float(np.abs(tau).max()), 1),
            rms_torque=round(float(np.sqrt((tau ** 2).mean())), 1),
            peak_speed=round(float(np.abs(om).max()), 2),
            peak_speed_rpm=round(float(np.abs(om).max() * 60 / (2 * np.pi)), 1),
            peak_power=round(float(np.abs(pw).max()), 1),
            p99_torque=round(float(np.percentile(np.abs(tau), 99)), 1),
            mean_pos_power=round(float(np.clip(pw, 0, None).mean()), 1),
            mean_abs_power=round(float(np.abs(pw).mean()), 1),
            range=[round(float(min(r["joints"][s + k][0] for r in rec for s in "LR")), 2),
                   round(float(max(r["joints"][s + k][0] for r in rec for s in "LR")), 2)],
            limit=JOINT[k][1],
            ts=[[round(float(a), 2), round(float(b), 1)] for a, b in zip(om[::3], tau[::3])],
        )
    return out


LIM0 = {k: JOINT[k][1] for k in JOINT}     # 원래 토크 한계 (시험마다 여기서 다시 시작)


def keeps_walking(rec, fall, v0):
    """넘어지지 않고 마지막 2.5초를 기준 속도(v0, 보통 조건·안 밀었을 때)의 75~140%로 걷는지. 제자리에 멈춰 선 것은 통과가 아니다."""
    if fall is not None:
        return False
    a = next(r for r in rec if r["t"] >= sim.T_END - 2.5); b = rec[-1]
    return 0.75 * v0 <= (b["com"][0] - a["com"][0]) / (b["t"] - a["t"]) <= 1.4 * v0


def steady(rec):
    r = [x for x in rec if x["t"] >= 2]
    return (r[-1]["com"][0] - r[0]["com"][0]) / (r[-1]["t"] - r[0]["t"])


def trial(args):
    kind, val, P, v0 = args
    s = sim
    s.P.clear(); s.P.update(P)
    s.LATENCY, s.MOTOR_TAU = 0.001, 0.001
    noise0 = dict(q=0.0005, dq=0.01, pitch=0.003, gyro=0.01, vcom=0.02)
    s.NOISE.update(noise0)
    lim0 = LIM0
    for k in JOINT:
        JOINT[k] = (JOINT[k][0], lim0[k]) + JOINT[k][2:]
    if kind == "latency":
        s.LATENCY = val
    elif kind == "motor":
        s.MOTOR_TAU = val
    elif kind == "noise":
        s.NOISE.update({k: v * val for k, v in noise0.items()})
    elif kind == "torque":
        for k in JOINT:
            JOINT[k] = (JOINT[k][0], lim0[k] * val) + JOINT[k][2:]
    ok = 0
    for seed in range(3):
        r_, _, fall, _, _ = s.run("fb", seed=seed, t_end=12)
        ok += keeps_walking(r_, fall, v0)
    return kind, val, ok


def froude(req, lam):
    """길이 λ배, 밀도 같음(질량 λ³배): 시간 √λ, 각속도 1/√λ, 토크 λ⁴, 출력 λ^3.5"""
    out = {}
    for k, r in req.items():
        out[k] = dict(
            peak_torque=round(r["peak_torque"] * lam ** 4, 2),
            rms_torque=round(r["rms_torque"] * lam ** 4, 2),
            peak_speed_rpm=round(r["peak_speed_rpm"] / lam ** 0.5, 1),
            peak_power=round(r["peak_power"] * lam ** 3.5, 2),
        )
    return out


if __name__ == "__main__":
    import os, sys
    # python spec.py [매개변수.json 출력폴더]: 걸음새·속도별로 따로 만든다
    if len(sys.argv) > 2:
        P = json.load(open(sys.argv[1]))
        sim.P.clear(); sim.P.update({k: tuple(v) if isinstance(v, list) else v for k, v in P.items()})
        OUT = sys.argv[2]; os.makedirs(OUT, exist_ok=True)
    else:
        OUT = "."
    rec, cmds, fall, steps, s0 = sim.run("fb", seed=0)
    rec_o, _, fall_o, _, _ = sim.run("open", replay=cmds, start=s0, kick=0.01)
    _, _, fall_same, _, _ = sim.run("open", replay=cmds, start=s0)
    json.dump(dict(fb=rec, open=rec_o, fall_fb=fall, fall_open=fall_o, fall_same=fall_same, steps=steps,
                   push=[sim.PUSH_T, sim.PUSH_F * sim.PUSH_DT], fps=sim.FPS, params=sim.P), open(os.path.join(OUT, "sim_out.json"), "w"))
    req = requirements(rec)
    v0 = steady(sim.run("fb", seed=0, push=False)[0])
    trials = ([("latency", v) for v in (0.001, 0.004, 0.01, 0.012, 0.015, 0.02)] +
              [("motor", v) for v in (0.001, 0.004, 0.01, 0.02)] +
              [("noise", v) for v in (1, 3, 10, 30)] +
              [("torque", v) for v in (1.0, 0.9, 0.8, 0.7, 0.6)])
    with Pool(10) as p:
        tr = p.map(trial, [(k, v, dict(sim.P), v0) for k, v in trials])
    push = []
    for F in (200, 420, 500, 600, 700, 800):
        sim.PUSH_F = F
        r_, _, f, _, _ = sim.run("fb", seed=0)
        push.append([F * sim.PUSH_DT, keeps_walking(r_, f, v0)])
    sim.PUSH_F = 420
    dist = rec[-1]["com"][0] - rec[0]["com"][0]
    spec = dict(
        mass=round(ROBOT_KG, 1), leg=SEG["thigh"][1] + SEG["shank"][1] + ANKLE_H, speed=round(dist / sim.T_END, 2), steps=steps,
        fall_open=fall_o, fall_same=fall_same,
        control=dict(rate_hz=round(1 / sim.DT_CTRL), latency_ms=1, motor_ms=1, noise=sim.NOISE),
        req=req, trials=tr, push=push,
        scale={str(l): froude(req, l) for l in (0.5, 0.3)},
        scale_mass={str(l): round(ROBOT_KG * l ** 3, 1) for l in (0.5, 0.3)},
    )
    if biped.MOTORS != "none":
        import motors
        spec["motors"] = {}
        for k, n in zip(("hip", "knee", "ankle"), biped.MOTORS.split(",")):
            m = motors.M[n]; h = motors.hold(n, req[k]["rms_torque"])
            spec["motors"][k] = dict(name=m["name"], N=m["N"], kg=m["kg"], rated=m["rated"], peak=m["peak"], rpm0=m["curve"][-1][0], curve=m["curve"], hold=h)
    if biped.DESIGN.get("arm"):                                      # 팔: 뷰어와 같은 팔 동작을 하려면 필요한 토크(역동역학)와 고른 모터
        import arm_load, motors
        L = arm_load.loads(json.load(open(os.path.join(OUT, "sim_out.json"))))
        spec["arm"] = {k: dict(L[k], motor={q: v for q, v in motors.ARM[k].items() if q != "J"}) for k in L}
        spec["arm_hold"] = {str(k): arm_load.hold(k) for k in (0, 1, 2)}
    v_steady = [r for r in rec if r["t"] >= 2]
    spec["speed_steady"] = round((v_steady[-1]["com"][0] - v_steady[0]["com"][0]) / (v_steady[-1]["t"] - v_steady[0]["t"]), 2)
    json.dump(spec, open(os.path.join(OUT, "robot_spec.json"), "w"), ensure_ascii=False)
    for k, r in req.items():
        print(k, {x: r[x] for x in r if x != "ts"})
    print("trials", tr)
    print("push", push, "speed", spec["speed"], "open fall", fall_o, "same", fall_same)
