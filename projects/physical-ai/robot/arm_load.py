"""팔(어깨·팔꿈치) 모터에 필요한 토크·속도. 팔은 뷰어와 같은 동작(반대쪽 다리의 0.7배로 흔듦)을 하고, 어깨는 몸통과 함께 움직인다.
2분절 역동역학(라그랑주) + 회전자 반사 관성. 사용: python arm_load.py"""
import json, sys, numpy as np
import motors
JS, JE = (motors.ARM[k]["J"] * motors.ARM[k]["N"] ** 2 for k in ("shoulder", "elbow"))
G = 9.81; L1 = .29
K = {1: np.array([-1, 8, 0, -8, 1]) / 12, 2: np.array([2, -1, -2, -1, 2]) / 7}
A = json.load(open("design_mass.json")).get("arm")      # mass_props.py 가 새 설계에서 쓴다: {uarm|farm: {m, c, I}} (어깨/팔꿈치에서의 거리 m)
(m1, c1, I1), (m2, c2, I2) = ([A[k][q] for q in ("m", "c", "I")] for k in ("uarm", "farm"))
def tau(th1, th2, w1, w2, a1, a2, ax, az):
    """절대각 th(아래=0, 앞=+), 어깨 가속도 ax,az → 어깨·팔꿈치 토크"""
    gz = az + G
    # 분절 2 무게중심 가속도
    sx = ax + L1 * (a1 * np.cos(th1) - w1 ** 2 * np.sin(th1)); sz = gz + L1 * (a1 * np.sin(th1) + w1 ** 2 * np.cos(th1))
    x2 = sx + c2 * (a2 * np.cos(th2) - w2 ** 2 * np.sin(th2)); z2 = sz + c2 * (a2 * np.sin(th2) + w2 ** 2 * np.cos(th2))
    te = I2 * a2 + m2 * c2 * (x2 * np.cos(th2) + z2 * np.sin(th2))
    x1 = ax + c1 * (a1 * np.cos(th1) - w1 ** 2 * np.sin(th1)); z1 = gz + c1 * (a1 * np.sin(th1) + w1 ** 2 * np.cos(th1))
    ts = te + I1 * a1 + m1 * c1 * (x1 * np.cos(th1) + z1 * np.sin(th1)) + m2 * L1 * (x2 * np.cos(th1) + z2 * np.sin(th1))
    return ts, te
def loads(d):
    """sim_out → {shoulder, elbow: rms, p99, peak (N·m), rpm}"""
    F = d["fb"]; dt = 1 / d["fps"]; P = [f["pts"] for f in F]; ph = np.array([f["pitch"] for f in F])
    D = lambda y, n: np.convolve(y, K[n], 'same') / dt ** n          # Savitzky–Golay(5점, 3차) 미분
    sh = np.array([p["hat"] for p in P]) + .47 * np.stack([-np.sin(ph), np.cos(ph)], 1); ax, az = D(sh[:, 0], 2), D(sh[:, 1], 2); r = []
    for o in "LR":
        v = np.array([np.array(p[o + "shank"]) - np.array(p[o + "thigh"]) for p in P])
        run = "run2" in d.get("params", {}); a = .7 * np.arctan2(v[:, 0], -v[:, 1]) + (-.25 if run else .03); b = a + (1.5 + np.maximum(0, a) * .3 if run else .25 + np.maximum(0, a) * .6); t1, t2 = a + ph, b + ph
        ts, te = tau(t1, t2, D(t1, 1), D(t2, 1), D(t1, 2), D(t2, 2), ax, az)
        r.append((ts + JS * D(a, 2), te + JE * D(b - a, 2), D(a, 1), D(b - a, 1)))
    q = [np.concatenate([x[i][6:-6] for x in r]) for i in range(4)]
    f = lambda t, w: dict(rms=round(float(np.sqrt((t ** 2).mean())), 1), p99=round(float(np.percentile(abs(t), 99)), 1), peak=round(float(abs(t).max()), 1), rpm=round(float(abs(w).max()) * 30 / np.pi))
    return dict(shoulder=f(q[0], q[2]), elbow=f(q[1], q[3]))
def hold(kg):
    """팔을 앞으로 곧게 뻗고 손에 kg 을 들 때 (어깨, 팔꿈치) N·m"""
    return round(G * (m1 * c1 + m2 * (L1 + c2) + kg * (L1 + .327)), 1), round(G * (m2 * c2 + kg * .327), 1)
if __name__ == "__main__":
    print(m1, m2, [hold(k) for k in (0, 1, 2, 3)])
    for g in "w3 w4 w5 w6 r9 r12 r15".split(): print(g, loads(json.load(open(f"sets/{g}/sim_out.json"))))
