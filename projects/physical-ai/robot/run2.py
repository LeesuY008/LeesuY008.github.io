"""사람처럼 땅을 차는 뛰기 제어기(2판). P["run2"] 가 있으면 sim.Controller 대신 쓴다. C판(fast.c)과 같은 계산.

다리마다 달리기 한 주기(0 = 착지, 0.5 = 반대 발 착지)의 허벅지·무릎·발목 목표 곡선을 따라가고
  착지: 발이 닿는 순간 주기를 0으로 맞춘다      눌림: 디딤 무릎·발목은 디딤용 스프링·감쇠로 받는다
  차기: 정해진 때에 발목(po)·무릎(kf)이 미는 힘을 더한다(느리면 더, 빠르면 덜)   공중: 두 다리 모두 곡선을 따라 휘두른다
몸통은 디딤 엉덩이로, 속도는 발 놓는 위치(cv)와 차는 세기(gv)로 잡는다."""
import math
NAMES = ["T", "v0", "cv", "cx", "torso", "kpT", "kdT", "kpH", "kdH", "kpK", "kdK", "kpk", "kdk", "kpA", "kdA", "kpa", "kda",
         "po", "poc", "pow", "kf", "kfc", "kfw", "hf", "gv", "smooth",
         "fl", "ft", "ta", "ds", "ct"]  # 발이 떨어질 때 주기를 fl 쪽으로 ft 만큼 맞춤, 공중에서 몸통 세우기 비율, 걷기에서 두 발이 닿은 동안 뒷발이 땅을 미는 비율(뛰기 0), 빨라지면 걸음 박자도 빨라지는 정도(ct)
DEF = dict(fl=.36, ft=0., ta=0., ds=0., ct=0.)
CURV = ["thigh", "knee", "ankle"]; NK = 10


def vec(q): return [float(q.get(k, DEF.get(k))) for k in NAMES] + [float(x) for c in CURV for x in q[c]]


def curve(k, f):
    """주기 f(0~1)에서의 값과 기울기(주기당). 매듭 10개를 도는 캣멀-롬 곡선."""
    u = (f % 1.0) * NK; i = int(u); t = u - i; a, b, c, d = (k[(i + j) % NK] for j in (-1, 0, 1, 2))
    p, q, r = c - a, 2 * a - 5 * b + 4 * c - d, -a + 3 * b - 3 * c + d
    return b + .5 * t * (p + t * (q + t * r)), .5 * (p + t * (2 * q + 3 * t * r)) * NK


def bump(f, c, w): x = (f - c) / w; return math.exp(-x * x)


class Run2:
    def __init__(self, q):
        self.q = q = {**DEF, **q}; self.stance, self.state, self.steps, self.f = "L", 0, 0, .3; self.air = False; self.tg = None

    def __call__(self, s, contact, dt):
        q = self.q; st, sw = self.stance, "R" if self.stance == "L" else "L"
        ev = s["vcom"] - q["v0"]; w = min(1.8, max(.6, 1 + q["ct"] * ev)) / q["T"]; self.f += dt * w
        if contact[sw] and self.f > .25:
            self.stance = sw; st, sw = sw, st; self.f = 0.0; self.air = False; self.steps += 1
        elif not contact[st] and self.f > .15 and not self.air: self.air = True; self.f += q["ft"] * (q["fl"] - self.f)
        self.state = int(self.air); f = self.f; g = min(f + .5, .999); w2 = w if f + .5 < .999 else 0.0
        z = min(1.0, max(0.0, (g - .55) / .3)); z = z * z * (3 - 2 * z)
        ref = {}
        for sd, ph, r in ((st, f, w), (sw, g, w2)):
            for c in CURV: a, b = curve(q[c], ph); ref[sd + c] = [a, b * r]
        ref[sw + "thigh"][0] += z * (q["cv"] * ev + q["cx"] * (s["comx"] - s["ankle"][st]))
        meas = {sd + c: (s["rooty"] + s[sd + "hip"] if c == "thigh" else s[sd + c]) for sd in "LR" for c in CURV}
        if self.tg is None: self.tg = dict(meas)
        a = min(1.0, dt / q["smooth"])
        for k in self.tg: self.tg[k] += a * (ref[k][0] - self.tg[k])
        tau = {}; on = not self.air
        for sd in (st, sw):
            stc = on and sd == st; K = ("K", "A") if stc else ("k", "a"); n = sd + "thigh"
            tau[sd + "hip"] = q["kpH"] * (self.tg[n] - meas[n]) + q["kdH"] * (ref[n][1] - s["drooty"] - s["d" + sd + "hip"])
            for c, x in zip(("knee", "ankle"), K):
                n = sd + c; tau[n] = q["kp" + x] * (self.tg[n] - s[n]) + q["kd" + x] * (ref[n][1] - s["d" + n])
        if q["ds"] and f < .25 and contact[sw] and not self.air:      # 두발 디딤: 뒷발은 떨어질 때까지 디딤용 스프링으로 땅을 민다
            n = sw + "ankle"; h = min(2.0, max(0.0, 1 - q["gv"] * ev))
            tau[n] += q["ds"] * ((q["kpA"] - q["kpa"]) * (self.tg[n] - s[n]) + (q["kdA"] - q["kda"]) * (ref[n][1] - s["d" + n]) - h * q["po"] * bump(f + .5, q["poc"], q["pow"]))
        tt = q["kpT"] * (q["torso"] - s["rooty"]) - q["kdT"] * s["drooty"]
        if not on:
            tau["Lhip"] -= .5 * q["ta"] * tt; tau["Rhip"] -= .5 * q["ta"] * tt
        if on:
            h = min(2.0, max(0.0, 1 - q["gv"] * ev))
            tau[st + "hip"] = -tt - tau[sw + "hip"] + q["hf"]
            tau[st + "ankle"] -= h * q["po"] * bump(f, q["poc"], q["pow"]); tau[st + "knee"] += h * q["kf"] * bump(f, q["kfc"], q["kfw"])
        return tau
