"""사람 달리기의 대략 목표(교과서적인 일반 범위, 특정 논문 값이 아님). 주기 0 = 착지, 도 단위. 허벅지는 수직 기준(앞 +), 무릎은 굽힘 +, 발목은 발등 쪽 +."""
import numpy as np
#             0    .1   .2   .3   .4   .5   .6   .7   .8   .9
H = {2.5: dict(thigh=[25, 21, 8, -8, -20, -17, 2, 22, 33, 32], knee=[15, 34, 40, 28, 18, 38, 70, 85, 66, 27], ankle=[4, 13, 21, 10, -16, -12, 0, 3, 4, 5], osc=8, duty=.42, spm=166, lean=7),
     3.333: dict(thigh=[27, 21, 5, -13, -24, -17, 6, 27, 37, 34], knee=[16, 37, 40, 25, 18, 46, 82, 93, 68, 26], ankle=[4, 15, 21, 5, -20, -12, 0, 3, 4, 5], osc=8, duty=.36, spm=172, lean=8),
     4.167: dict(thigh=[29, 21, 1, -19, -26, -14, 12, 33, 42, 37], knee=[18, 39, 39, 21, 20, 56, 92, 99, 70, 27], ankle=[4, 16, 20, -2, -21, -11, 0, 3, 4, 5], osc=8, duty=.32, spm=178, lean=9)}
# 걷기(일반적으로 알려진 범위). 두 발이 함께 닿는 시간 = 2*duty-1 ≈ 20~26%
def _w(k, spm, duty, osc): return dict(thigh=[a * k for a in (25, 22, 13, 4, -5, -13, -13, 3, 19, 27)], knee=[5, 13 + 4 * (k - 1) * 5, 16 + 4 * (k - 1) * 5, 11, 6, 10, 36, 60, 48, 17], ankle=[0, -5, 2, 6, 9, 8, -14 * k, -9, 0, 1], osc=osc, duty=duty, spm=spm, lean=2)
H.update({.8333: _w(.85, 92, .65, 2.8), 1.1111: _w(1., 104, .63, 3.6), 1.3889: _w(1.1, 114, .615, 4.4), 1.6667: _w(1.2, 124, .60, 5.2)})
def target(v): return H[min(H, key=lambda k: abs(k - v))]
def start(v):
    h = target(v); W = v < 2; r = lambda x, s=1: [s * float(np.radians(a)) for a in x]
    q = dict(T=120 / h["spm"], v0=v, cv=.10, cx=0., torso=-np.radians(h["lean"]), kpT=900., kdT=90., kpH=350., kdH=20., kpK=350., kdK=8., kpk=150., kdk=6., kpA=250., kdA=6., kpa=80., kda=4.,
                po=70., poc=.27, pow=.10, kf=50., kfc=.2, kfw=.1, hf=0., gv=.3, smooth=.01, thigh=r(h["thigh"]), knee=r(h["knee"], -1), ankle=r(h["ankle"]))
    if W: q.update(ds=1., po=50., poc=.52, pow=.08, kf=0., cv=.2, kpA=200., gv=.5, kpT=1200., kdT=120., kpK=300., kdK=12.)
    return q
