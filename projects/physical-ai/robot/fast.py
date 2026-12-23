"""sim.run("fb") 과 같은 계산을 C로 빠르게 (탐색용). 반환: 기록, 토크 한계 포화 비율, 넘어진 시각
먼저 컴파일: MJ=$(python -c "import mujoco,os;print(os.path.dirname(mujoco.__file__))"); clang -O2 -shared -fPIC -I$MJ/include -o fast.dylib fast.c $MJ/libmujoco.*.dylib -Wl,-rpath,$MJ"""
import ctypes as C, glob, os, numpy as np, mujoco, sim
from biped import JOINT, MASS, CURVE
_d = os.path.dirname(os.path.abspath(__file__)); L = C.CDLL(os.path.join(_d, "fast.dylib"))
D = C.c_double; PD = np.ctypeslib.ndpointer(np.float64, flags="C"); PI = np.ctypeslib.ndpointer(np.int32, flags="C")
L.run.argtypes = [C.c_void_p, C.c_void_p, PD, D, PI, PI, PI, PI, PD, PD, PD, PD, C.c_int, D, D, D, D, C.c_int, D, D, D, C.c_int, PD, PI, C.POINTER(D), C.POINTER(D), PD]
J6 = [s + k for s in "LR" for k in ("hip", "knee", "ankle")]; _R = None
LOG = 30                              # 초당 기록 수
L.set_run2.argtypes = [PD, C.c_int]; L.set_run2.restype = None; L.get_impact.restype = D; L.set_log.argtypes = [D]; L.set_log.restype = None
EXT = np.zeros(6)                     # 넘어지기 전(2초 뒤) 관절별 최소·최대 각도: 엉덩이, 무릎, 발목
_cv = np.zeros(60)
for _i, _k in enumerate(("hip", "knee", "ankle")):
    if _k in CURVE: _p = np.array(CURVE[_k], float).ravel(); _cv[20 * _i:20 * _i + len(_p)] = _p
    else: _cv[20 * _i] = -1


def run(seed=0, push=True, t_end=12.0, stop=True, lite=False):
    global _R
    r = _R = _R or sim.Robot(); p = sim.P; r.reset(p.get("vx0", 1.1)); i32 = lambda a: np.array(a, np.int32)
    ks = ("hip", "knee", "ankle", "torso"); gs = p.get("gs", {}); ka = p["kp"]["ankle"]
    par = np.array([p["dt0"], *p["swh"], *p["swk"], *p["swa"], *p["stk"], *p["sta"], *p["cd"], *p["cv"], p["torso"], p["smooth"],
                    *[p["kp"][k] * gs.get(k, 1.0) for k in ks], *[p["kd"][k] * gs.get(k, 1.0) ** .5 for k in ks],
                    *p.get("ksw", (1, 1)), *p.get("kst", (ka, ka)), p.get("po", 0.0), *p.get("kstk", (1, 1)), float("air" in p), *p.get("air", (0, 0)), p.get("kf", 0.0),
                    *[x for k in ks[:3] for x in (*p.get("stop", {}).get(k, (0, 0, 0)), *JOINT[k][0])]], float)
    if 'run2' in p: import run2; L.set_run2(np.array(run2.vec(p['run2'])), 1)
    else: L.set_run2(np.zeros(59), 0)
    L.set_log(float(LOG))
    N = int(round((t_end + sim.WARM) / r.m.opt.timestep)); noise = np.random.default_rng(seed).standard_normal((N, 15))
    names = J6 + ["rootx", "rootz", "rooty"]; cap = int(t_end * LOG) + 5; rec = np.zeros((cap, 28)); st = np.zeros(cap + 1, np.int32); fall, sat = D(), D()
    EXT[:] = [9, -9] * 3
    n = L.run(r.m._address, r.d._address, par, ka, i32([r.qadr[k] for k in names]), i32([r.vadr[k] for k in names]),
              i32([r.geom[g] for g in ("Lheel", "Ltoe", "Rheel", "Rtoe", "floor")]), i32([r.body[b] for b in ("hat", "Lfoot", "Rfoot")]),
              np.array([JOINT[j[1:]][1] for j in J6], float), _cv, noise, np.array([sim.NOISE[k] for k in ("q", "dq", "pitch", "gyro", "vcom")], float),
              int(round(sim.LATENCY / sim.DT_CTRL)), sim.MOTOR_TAU, MASS, sim.WARM, t_end, int(push), sim.PUSH_T, sim.PUSH_F, sim.PUSH_DT, int(stop), rec, st, C.byref(fall), C.byref(sat), EXT)
    if lite: return [dict(t=a[0], com=a[2:4]) for a in rec[:n].tolist()], sat.value, (None if fall.value < 0 else fall.value)
    out = []
    for a, s in zip(rec[:n].tolist(), st[1:n + 1].tolist()):
        out.append(dict(t=a[0], pitch=a[1], com=a[2:4], vcom=a[4:6], grf={"L": a[6:8], "R": a[8:10]}, stance="LR"[s],
                        joints={j: [a[10 + 3 * i], a[11 + 3 * i], a[12 + 3 * i], a[11 + 3 * i] * a[12 + 3 * i]] for i, j in enumerate(J6)}))
    return out, sat.value, (None if fall.value < 0 else fall.value)
