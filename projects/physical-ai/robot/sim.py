"""되먹임 보행 제어기(SIMBICON 방식) + 실제 로봇 조건(센서 잡음·지연·모터 응답·토크 한계).

  python sim.py            → 되먹임 보행 12초(7초에 밀기) + 기록 재생 비교, sim_out.json 저장
제어 주기 1 kHz, 물리 1 kHz.
"""
import json
import math
import sys
from collections import deque

import mujoco
import numpy as np

from biped import mjcf, JOINT, MASS, torque_limit

DT_CTRL = 0.001
LATENCY = 0.001          # 센서→명령 지연 1 ms (버티는 한계는 robot_spec.json)
MOTOR_TAU = 0.001        # 모터 전류 루프 1차 지연 1 ms
NOISE = dict(q=0.0005, dq=0.01, pitch=0.003, gyro=0.01, vcom=0.02)
PUSH_T, PUSH_F, PUSH_DT = 7.0, 420.0, 0.1   # 42 N·s
T_END, FPS = 12.0, 30

# 걸음 상태 기계: 0 = 흔들다리 들기(시간), 1 = 흔들다리 내리기(발이 닿을 때까지)
P = dict(
    # 기본 걸음: 걷기 4 km/h, 더미 설계 무게 67.1 kg (opt3.py). 속도별·뛰기 값은 사이트 g/<id>/params.json.
    # 찾은 순서: 회수율 5% → 50% (opt.py), 이동 비용 3.2 → 1.0, 사람 같은 걸음(무릎 펴기),
    # 그다음 opt3.py로 목표 속도 유지 + 실제 로봇 조건(지연·모터 응답 12 ms, 잡음 10배, 밀기) + 착지 충격 2.5배 이하.
    dt0=0.333,
    swh=(0.641, -0.051),
    swk=(-1.515, -0.069),
    swa=(0.347, 0.265),
    stk=(-0.086, -0.241),
    sta=(0.244, -0.394),
    cd=(0.856, 0.214),
    cv=(0.366, 0.16),
    torso=-0.027,
    smooth=0.098,
    kp=dict(hip=360, knee=300, ankle=250, torso=1400),
    kd=dict(hip=36, knee=24, ankle=20, torso=140),
    gs=dict(hip=0.491, knee=1.408, ankle=1.356, torso=1.037),
    ksw=(0.621, 1.155),
    kst=(173.79, 226.972),
    po=31.086,
    kstk=(0.574, 1.202),
    vx0=1.087,
)


class Robot:
    def __init__(self, seed=0):
        self.m = mujoco.MjModel.from_xml_string(mjcf())
        self.d = mujoco.MjData(self.m)
        self.rng = np.random.default_rng(seed)
        m = self.m
        self.qadr = {n: m.jnt_qposadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)] for n in
                     ["rootx", "rootz", "rooty"] + [s + k for s in "LR" for k in ("hip", "knee", "ankle")]}
        self.vadr = {n: m.jnt_dofadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)] for n in self.qadr}
        self.act = {s + k: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, s + k + "_m") for s in "LR" for k in ("hip", "knee", "ankle")}
        self.geom = {g: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, g) for g in ["Lheel", "Ltoe", "Rheel", "Rtoe", "floor"]}
        self.body = {b: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, b) for b in ["hat", "Lthigh", "Lshank", "Lfoot", "Rthigh", "Rshank", "Rfoot"]}
        self.hat = self.body["hat"]
        self.jac = np.zeros((3, m.nv))
        self.foot_of = {self.geom[g]: g[0] for g in ("Lheel", "Ltoe", "Rheel", "Rtoe")}

    def reset(self, vx=1.1):
        d, q = self.d, self.qadr
        mujoco.mj_resetData(self.m, d)
        d.qpos[q["rooty"]] = -0.05
        d.qpos[q["Lhip"]], d.qpos[q["Lknee"]], d.qpos[q["Lankle"]] = -0.20, -0.05, 0.15
        d.qpos[q["Rhip"]], d.qpos[q["Rknee"]], d.qpos[q["Rankle"]] = 0.10, -0.60, 0.0
        d.qvel[self.vadr["rootx"]] = vx
        mujoco.mj_forward(self.m, d)
        low = min(d.geom_xpos[self.geom[g]][2] for g in ["Lheel", "Ltoe", "Rheel", "Rtoe"]) - 0.02
        d.qpos[q["rootz"]] -= low
        mujoco.mj_forward(self.m, d)

    # ---- 측정 ----
    def foot_forces(self):
        """발바닥 접촉력 [Fx, Fz] (바닥이 발을 미는 힘)."""
        F = {"L": np.zeros(2), "R": np.zeros(2)}
        f6 = np.zeros(6)
        for i in range(self.d.ncon):
            c = self.d.contact[i]
            g = c.geom2 if c.geom1 == self.geom["floor"] else c.geom1
            side = self.foot_of.get(g)
            if side is None:
                continue
            mujoco.mj_contactForce(self.m, self.d, i, f6)
            frame = c.frame.reshape(3, 3)
            w = frame.T @ f6[:3]
            if c.geom1 != self.geom["floor"]:
                w = -w
            F[side] += np.array([w[0], w[2]])
        return F

    def com(self):
        # 몸 전체 = hat 아래 전부. 한 번에 구한다(몸마다 따로 더하던 것과 같은 값)
        m, d = self.m, self.d
        mujoco.mj_jacSubtreeCom(m, d, self.jac, self.hat)
        return d.subtree_com[self.hat].copy(), self.jac @ d.qvel

    def true_state(self):
        d, q, v = self.d, self.qadr, self.vadr
        qp, qv = d.qpos.tolist(), d.qvel.tolist()
        st = {n: qp[i] for n, i in q.items()}
        st.update({"d" + n: qv[i] for n, i in v.items()})
        p, vc = self.com()
        st["comx"], st["vcom"] = p[0], vc[0]
        st["ankle"] = {s: d.xpos[self.body[s + "foot"]][0] for s in "LR"}
        return st


class Controller:
    """SIMBICON: 몸통 숙임은 디딤 엉덩이로, 균형은 흔들다리 놓는 위치(무게중심 위치·속도 되먹임)로 잡는다."""

    def __init__(self, p=P):
        self.p = p
        self.stance, self.state, self.t_state = "L", 0, 0.0
        self.steps = 0
        self.air = False          # 뛰기: 디딤 발이 떨어진 뒤(체공)인지

    def __call__(self, s, contact, dt):
        p = self.p
        if "run2" in p:                       # 사람처럼 땅을 차는 뛰기(run2.py)
            if not hasattr(self, "r2"):
                import run2
                self.r2 = run2.Run2(p["run2"])
            self.r2.steps = self.steps
            tau = self.r2(s, contact, dt)
            self.steps, self.stance, self.state = self.r2.steps, self.r2.stance, self.r2.state
            return self.guard(tau, s)
        st, sw = self.stance, "R" if self.stance == "L" else "L"
        self.t_state += dt
        if self.state == 0 and self.t_state >= p["dt0"]:
            self.state, self.t_state = 1, 0.0
        elif self.state == 1 and contact[sw] and self.t_state > 0.03:
            self.stance, self.state, self.t_state = sw, 0, 0.0
            self.steps += 1
            st, sw = sw, st
        k = self.state
        # 빠른 뛰기(air): 디딤 발이 땅에서 떨어지면 다음 착지를 기다리지 않고 바로 뒷다리를 접어 앞으로 가져온다
        ar = p.get("air")
        if k == 0 or ar is None:
            self.air = False
        elif not contact[st] and not self.air:
            self.air = True
            self.tgt["ah"] = s["rooty"] + s[st + "hip"]
        dx = s["comx"] - s["ankle"][st]
        tau = {}
        # 이득 배율(gs): 관절을 덜 뻣뻣하게 하면 모터가 서로 버티느라 쓰는 일이 줄어든다
        gs = p.get("gs", {})
        kp = {j: v * gs.get(j, 1.0) for j, v in p["kp"].items()}
        kd = {j: v * gs.get(j, 1.0) ** 0.5 for j, v in p["kd"].items()}
        # 목표 각도는 상태가 바뀔 때 계단처럼 튀지 않도록 1차 필터로 부드럽게 따라간다(시상수 p["smooth"])
        raw = {
            "swh": p["swh"][k] + p["cd"][k] * dx + p["cv"][k] * s["vcom"],
            sw + "knee": p["swk"][k], st + "knee": ar[1] if self.air else p["stk"][k],
            sw + "ankle": p["swa"][k], st + "ankle": p["sta"][k],
        }
        if not hasattr(self, "tgt") or self.tgt.get("_st") != st:
            prev = getattr(self, "tgt", {})
            # 디딤이 바뀌면 각 관절의 현재 각을 출발점으로 삼는다
            self.tgt = {"_st": st, "swh": s["rooty"] + s[sw + "hip"]}
            self.tgt["ah"] = s["rooty"] + s[st + "hip"]
            for j in (sw + "knee", st + "knee", sw + "ankle", st + "ankle"):
                self.tgt[j] = s[j]
        a = min(1.0, dt / p["smooth"])
        for j, v in raw.items():
            self.tgt[j] += a * (v - self.tgt[j])
        # 흔들다리 엉덩이: 세계 기준 허벅지 각 = 몸통 숙임 + 엉덩이 각
        th = s["rooty"] + s[sw + "hip"]
        dth = s["drooty"] + s["d" + sw + "hip"]
        tau[sw + "hip"] = kp["hip"] * (self.tgt["swh"] - th) - kd["hip"] * dth
        # 무릎·발목: 관절 기준
        # 흔들다리 무릎은 상태별 배율(ksw)로 느슨하게: 정강이가 진자처럼 저절로 펴지게 둔다
        ks = p.get("ksw", (1.0, 1.0))[k]
        j = sw + "knee"
        tau[j] = ks * kp["knee"] * (self.tgt[j] - s[j]) - ks ** 0.5 * kd["knee"] * s["d" + j]
        # 디딤 무릎: 상태별 이득 배율(kstk). 뛰기에서는 착지 순간 무릎을 스프링처럼 낮게 받아 충격을 줄인다
        j = st + "knee"
        kk = p.get("kstk", (1.0, 1.0))[k]
        tau[j] = kk * kp["knee"] * (self.tgt[j] - s[j]) - kk ** 0.5 * kd["knee"] * s["d" + j]
        j = sw + "ankle"
        tau[j] = kp["ankle"] * (self.tgt[j] - s[j]) - kd["ankle"] * s["d" + j]
        # 디딤 발목: 디딤 초반에는 느슨하게 풀어 몸이 진자처럼 발 위를 넘어가게 하고(kst[0]),
        # 흔들다리를 내리는 동안(디딤 후반) 발끝으로 땅을 차서(po, 발바닥 굽힘 토크) 다음 걸음 에너지를 넣는다
        j = st + "ankle"
        kst = p.get("kst", (p["kp"]["ankle"], p["kp"]["ankle"]))[k] * gs.get("ankle", 1.0)
        tau[j] = kst * (self.tgt[j] - s[j]) - kd["ankle"] * (kst / kp["ankle"]) ** 0.5 * s["d" + j] + (p.get("po", 0.0) if k == 1 else 0.0)
        # 몸통: 원하는 숙임을 만드는 토크를 디딤 엉덩이가 낸다 (τ_디딤 = −τ_몸통 − τ_흔들)
        t_torso = kp["torso"] * (p["torso"] - s["rooty"]) - kd["torso"] * s["drooty"]
        tau[st + "hip"] = -t_torso - tau[sw + "hip"]
        if self.air:
            self.tgt["ah"] += a * (ar[0] - self.tgt["ah"])
            tau[st + "hip"] = kp["hip"] * (self.tgt["ah"] - s["rooty"] - s[st + "hip"]) - kd["hip"] * (s["drooty"] + s["d" + st + "hip"])
            tau[st + "ankle"] -= p.get("po", 0.0)
        elif k == 1:
            tau[st + "knee"] += p.get("kf", 0.0)      # 디딤 끝에 무릎을 펴며 땅을 차는 힘
        return self.guard(tau, s)

    def guard(self, tau, s):
        # 관절 끝 보호(stop): 한계 각도 앞 m rad 부터 되미는 스프링과, 끝 쪽으로 움직일 때만 드는 감쇠
        for j, (m, K, D) in self.p.get("stop", {}).items():
            lo, hi = JOINT[j][0]
            for sd in "LR":
                q, w = s[sd + j], s["d" + sd + j]
                if q > hi - m:
                    tau[sd + j] -= K * (q - hi + m) + D * max(w, 0.0)
                elif q < lo + m:
                    tau[sd + j] += K * (lo + m - q) + D * max(-w, 0.0)
        return tau


WARM = 4.0          # 출발 보조(갠트리) 구간: 처음 몇 걸음은 몸통을 매달아 잡아 주다가 서서히 놓는다


def gantry(r, t, z0, phi0):
    """실험실 체중 지지대처럼 몸무게 일부를 위로 받쳐 주고 몸통 숙임을 잡아 준다.
    t<0 에서만 작동하고 -1.5초부터 0초까지 서서히 놓는다."""
    if t >= 0:
        return
    w = 1.0 if t < -1.5 else -t / 1.5
    d, q, v = r.d, r.qadr, r.vadr
    d.qfrc_applied[v["rootz"]] += w * (0.4 * MASS * 9.81 - 300 * d.qvel[v["rootz"]])
    d.qfrc_applied[v["rooty"]] += w * (3000 * (phi0 - d.qpos[q["rooty"]]) - 300 * d.qvel[v["rooty"]])


def run(mode="fb", seed=0, replay=None, vx=None, push=True, t_end=T_END, verbose=False, start=None, kick=0.0, stop=False):
    """mode='fb' 되먹임, mode='open' 기록된 모터 명령을 그대로 재생.
    start: 되먹임 실행이 0초에 남긴 상태(재생은 같은 자세·속도에서 출발), kick: 재생 출발 속도에 더할 차이(m/s)."""
    r = Robot(seed)
    m, d = r.m, r.d
    if vx is None:
        vx = P.get("vx0", 1.1)          # 출발 속도(뛰기는 빠르게 출발)
    ctrl = Controller()
    names = list(r.act)
    delay = deque(maxlen=int(round(LATENCY / DT_CTRL)) + 1)
    cmd = {n: 0.0 for n in names}
    applied = {n: 0.0 for n in names}
    sub = int(round(DT_CTRL / m.opt.timestep))
    alpha = 1 - math.exp(-m.opt.timestep / MOTOR_TAU)
    hat_id = r.hat
    if start is None:
        r.reset(vx)
        t0 = -WARM
        z0 = d.qpos[r.qadr["rootz"]] - 0.02
    else:
        d.qpos[:] = start["qpos"]; d.qvel[:] = start["qvel"]
        d.qvel[r.vadr["rootx"]] += kick
        applied = dict(start["applied"])
        mujoco.mj_forward(m, d)
        t0 = 0.0
        z0 = 0
    rec, cmds, state0 = [], [], None
    next_log, fall_t = 0.0, None
    nstep = int(round((t_end - t0) / m.opt.timestep))
    for i in range(nstep):
        t = t0 + i * m.opt.timestep
        if state0 is None and t >= -1e-9:
            state0 = dict(qpos=d.qpos.copy(), qvel=d.qvel.copy(), applied=dict(applied))
            ctrl.steps = 0
        if i % sub == 0:
            F = r.foot_forces()
            contact = {s: F[s][1] > 30 for s in "LR"}
            if mode == "fb":
                st = r.true_state()
                n = r.rng.standard_normal(2 * len(names) + 3).tolist()
                nq, nd = NOISE["q"], NOISE["dq"]
                for i_, j in enumerate(names):
                    st[j] += nq * n[2 * i_]; st["d" + j] += nd * n[2 * i_ + 1]
                st["rooty"] += NOISE["pitch"] * n[-3]; st["drooty"] += NOISE["gyro"] * n[-2]
                st["vcom"] += NOISE["vcom"] * n[-1]
                delay.append((st, dict(contact)))
                s_d, c_d = delay[0]
                tau = ctrl(s_d, c_d, DT_CTRL)
                for j in names:
                    cmd[j] = torque_limit(j[1:], float(tau[j]), float(d.qvel[r.vadr[j]]))
                if t >= -1e-9:
                    cmds.append(dict(cmd))
            else:
                k = min(int(round(t / DT_CTRL)), len(replay) - 1)
                cmd = replay[k]
        for j in names:                      # 모터 전류 루프 지연
            applied[j] += alpha * (cmd[j] - applied[j])
        d.ctrl[:] = [applied[j] for j in names]          # names = 구동기 순서
        d.xfrc_applied[hat_id] = 0
        d.qfrc_applied[:] = 0
        gantry(r, t, z0, P["torso"])
        if push and PUSH_T <= t < PUSH_T + PUSH_DT:
            d.xfrc_applied[hat_id][0] = PUSH_F
        mujoco.mj_step(m, d)
        if t < 0:
            continue
        if fall_t is None and (d.xpos[hat_id][2] < 0.6 or abs(d.qpos[r.qadr["rooty"]]) > 0.9):
            fall_t = t
            if stop:                      # 탐색 중에는 넘어지면 바로 끝낸다
                break
        if t + 1e-9 >= next_log:
            next_log += 1 / FPS
            rec.append(snapshot(r, t, ctrl if mode == "fb" else None, applied))
    if verbose:
        x0 = rec[0]["com"][0]
        print(f"[{mode}] fall={fall_t} steps={ctrl.steps} dist={rec[-1]['com'][0] - x0:.2f} vavg={(rec[-1]['com'][0] - x0) / t_end:.2f}")
    return rec, cmds, fall_t, ctrl.steps, state0


def snapshot(r, t, ctrl, applied):
    m, d = r.m, r.d
    F = r.foot_forces()
    p, v = r.com()
    pts = {}
    for b in ["hat", "Lthigh", "Lshank", "Lfoot", "Rthigh", "Rshank", "Rfoot"]:
        pts[b] = d.xpos[r.body[b]][[0, 2]].round(4).tolist()
    for g in ["Lheel", "Ltoe", "Rheel", "Rtoe"]:
        pts[g] = d.geom_xpos[r.geom[g]][[0, 2]].round(4).tolist()
    joints = {}
    for j in r.act:
        q = d.qpos[r.qadr[j]]; dq = d.qvel[r.vadr[j]]
        tau = applied[j]
        joints[j] = [round(float(q), 4), round(float(dq), 3), round(float(tau), 2), round(float(tau * dq), 1)]
    return dict(
        t=round(t, 4), pitch=round(float(d.qpos[r.qadr["rooty"]]), 4), pts=pts, joints=joints,
        com=[round(float(p[0]), 4), round(float(p[2]), 4)], vcom=[round(float(v[0]), 4), round(float(v[2]), 4)],
        grf={s: F[s].round(1).tolist() for s in "LR"},
        stance=ctrl.stance if ctrl else None, state=ctrl.state if ctrl else None,
    )


if __name__ == "__main__":
    rec, cmds, fall, steps, s0 = run("fb", verbose=True)
    if "--quick" in sys.argv:
        sys.exit()
    rec_same, _, fall_same, _, _ = run("open", replay=cmds, start=s0, verbose=True)          # 같은 출발 → 똑같이 재현되는지
    rec_o, _, fall_o, _, _ = run("open", replay=cmds, start=s0, kick=0.01, verbose=True)     # 출발 속도 1 cm/s 차이
    json.dump(dict(fb=rec, open=rec_o, fall_fb=fall, fall_open=fall_o, fall_same=fall_same, steps=steps,
                   push=[PUSH_T, PUSH_F * PUSH_DT]), open("sim_out.json", "w"))
    print("saved sim_out.json", len(rec), "frames")
