"""팔 동작(표시용 + 어깨·팔꿈치 모터 계산용). 어깨에 힘을 뺀 팔: 다리 각도를 베끼지 않고, 걸음 박자만 따라 몸 옆에서 작고 부드럽게 흔들린다.
arm_angles(frames, fps) → {L|R: (위팔, 아래팔)} 몸통 기준 각도(아래=0, 앞=+, rad). 크기는 속도에 따라 조금씩 커진다."""
import numpy as np
#    m/s   흔들림 ±°  가운데°  팔꿈치 굽힘°  앞으로 올 때 더 굽힘°
TAB = ((.8, 6, -3, 14, 3), (1.11, 8, -3, 15, 4), (1.39, 10, -4, 17, 5), (1.67, 12, -4, 20, 6), (2.5, 12, -27, 104, 5), (3.33, 14, -28, 106, 5), (4.17, 16, -28, 107, 6))


def smooth(y, s):
    n = max(1, int(4 * s)); k = np.exp(-.5 * (np.arange(-n, n + 1) / max(s, .3)) ** 2); k /= k.sum(); return np.convolve(np.pad(y, n, "edge"), k, "valid")


def arm_angles(F, fps):
    leg = {}
    for o in "LR":
        v = np.array([np.subtract(f["pts"][o + "shank"], f["pts"][o + "thigh"]) for f in F]); leg[o] = np.arctan2(v[:, 0], -v[:, 1])
    t = np.arange(len(F)) / fps; x = np.array([f["pts"]["hat"][0] for f in F]); m = (t > 2) & (t < 6.8)
    if m.sum() < 10: m = t >= 0
    v = (x[m][-1] - x[m][0]) / max(1e-6, t[m][-1] - t[m][0]); T = np.array(TAB, float); amp, mid, el, ex = (np.radians(np.interp(v, T[:, 0], T[:, i])) for i in range(1, 5))
    d = (leg["R"] - leg["L"]) / 2; z = d[m] - d[m].mean(); per = 2 * m.sum() / fps / max(2, (np.diff(np.sign(smooth(z, .06 * fps))) != 0).sum())   # 두 걸음 시간
    d = smooth(d, .13 * per * fps); d = d / max(1e-6, np.sqrt(2) * d[m].std()); d = 1.35 * np.tanh(d / 1.35) * 1.12       # 한 박자의 둥근 흔들림. 떠밀려도 팔을 휘젓지 않게 눌러 준다
    lag = np.interp(t - .08 * per, t, d); r = {}                          # 아래팔은 조금 늦게 따라온다
    for s, g in (("L", 1), ("R", -1)):
        a = mid + amp * g * d; r[s] = (a, a + el + ex * g * lag)
    return r
