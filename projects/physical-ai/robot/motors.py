"""실제 구동기 사양(2026-12-22 확인)과 관절 배치. 환경변수 MOTORS=엉덩이,무릎,발목 (예: X12,AKE90,AKE90) 이면 biped.py 가 이 값으로 모델을 만든다.
curve: 구동 방향의 최대 토크(N·m) 대 출력 속도(rpm). X 시리즈는 곡선이 공개되지 않아 (정격점, 무부하점)을 지나는 직선으로 보수적으로 잡았다.
J: 회전자 관성(kg·m², 모터 쪽), N: 감속비, back: 역구동(마찰) 토크. AKE90 back 은 공개값이 없어 1.0 으로 가정."""
M = {
  "X12":   dict(name="MyActuator RMD-X12-P20-320-E", N=20, J=12.9e-4, back=3.8, rated=85, peak=320, kg=2.37, d=124, l=85, V=48, curve=[(0, 320), (31, 320), (100, 85), (125, 0)]),
  "X15":   dict(name="MyActuator RMD-X15-P20-450-E", N=20.25, J=31.6e-4, back=4.0, rated=145, peak=450, kg=3.5, d=166, l=69, V=72, curve=[(0, 450), (77, 450), (98, 145), (108, 0)]),
  "X8":    dict(name="MyActuator RMD-X8-P20-120-E", N=19.612, J=1.5e-4, back=3.2, rated=43, peak=120, kg=1.40, d=96, l=76, V=48, curve=[(0, 120), (71, 120), (127, 43), (158, 0)]),
  "AKE90": dict(name="CubeMars AKE90-8 KV35", N=8, J=3377.08e-7, back=1.0, rated=55, peak=170, kg=1.40, d=107.5, l=43.5, V=48, curve=[(0, 170), (33, 170), (65, 152), (77, 140), (92, 120), (106, 100), (135, 60), (170, 20), (198, 0)]),
}
# 팔 모터 (2026-12-23). RS02 의 J 는 공개값이 없어 0.8e-4 로 가정, X6 은 도면 값
ARM = {
  "shoulder": dict(name="MyActuator RMD-X6-P20-60", N=19.63, J=0.66e-4, rated=20, peak=60, rpm0=176, kg=0.82),
  "elbow": dict(name="RobStride 02", N=7.75, J=0.8e-4, rated=6, peak=17, rpm0=410, kg=0.405),
}
STALL = {"X12": [(150, 10), (200, 8), (250, 7), (300, 3)], "X15": [(217.5, 15), (290, 10), (362.5, 8), (435, 5)], "X8": [(64.5, 15), (86, 10), (107.5, 8), (129, 5)]}   # 멈춘 채 버티는 시간(초), 제조사 표


def hold(n, tau):
    """멈춘 채 토크 tau 를 버티는 시간(초). 정격 안이거나 표가 없으면 None. 표보다 작은 토크는 첫 칸 값(적게 잡음)."""
    if tau <= M[n]["rated"] or n not in STALL: return None
    t = STALL[n]
    if tau <= t[0][0]: return t[0][1]
    for (a, x), (b, y) in zip(t, t[1:]):
        if tau <= b: return round(x + (y - x) * (tau - a) / (b - a), 1)
    return t[-1][1]


OLD_KG = dict(hip=2.37, knee=1.40, ankle=1.40)      # 설계(design_mass.json)에 이미 들어 있는 모터 무게. 다른 모터를 시험할 때만 차이를 더한다


def apply(names, JOINT, DESIGN):
    """JOINT(토크 한계·반사 관성·마찰)와 DESIGN(무게·무게중심·관성)을 실제 구동기 값으로 바꾸고 토크-속도 곡선을 돌려준다."""
    cur = {}
    for j, n in zip(("hip", "knee", "ankle"), names):
        m = M[n]; r = JOINT[j]; JOINT[j] = (r[0], float(m["peak"]), m["J"] * m["N"] ** 2, r[3], m["back"]); cur[j] = m["curve"]
        s, z, k = dict(hip=("hat", 0.0, 2), knee=("thigh", -.45, 1), ankle=("shank", -.45, 1))[j]; dm = (m["kg"] - OLD_KG[j]) * k; D = DESIGN[s]
        M0 = D["m"]; M1 = M0 + dm; z1 = (M0 * D["z"] + dm * z) / M1; x1 = M0 * D["x"] / M1
        D["Ipitch"] += M0 * ((D["z"] - z1) ** 2 + (D["x"] - x1) ** 2) + dm * ((z - z1) ** 2 + x1 ** 2); D.update(m=M1, z=z1, x=x1)
    DESIGN["total"] = DESIGN["hat"]["m"] + 2 * sum(DESIGN[k]["m"] for k in ("thigh", "shank", "foot"))
    return cur
