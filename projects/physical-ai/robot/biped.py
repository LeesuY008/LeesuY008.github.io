"""사람 크기 평면(시상면) 보행 로봇 모델 — MuJoCo MJCF.

실제 로봇에 옮길 때 그대로 쓰는 값만 넣는다:
  - 조각 질량·무게중심·관성: 3D Builds 더미 설계에서 계산(design_mass.json, 3d/cad/mass_props.py). 팔은 내린 자세로 몸통에 포함
    (모터·배터리는 설계의 가정 밀도. 사람 표준값으로 돌리던 옛 판은 human70/)
  - 관절: 엉덩이·무릎·발목 x 2 (6개 구동), 관절 각도 한계
  - 구동기: 토크 한계, 모터 반사 관성(armature), 점성 마찰(damping), 쿨롱 마찰(frictionloss)
  - 접촉: 발바닥 앞·뒤 두 점(구), 바닥 마찰 1.0
몸통은 앞뒤(x)·위아래(z)·숙임(pitch)만 움직이는 평면 로봇이다.
실험실의 붐(boom) 보행 로봇(RABBIT, MABEL, ATRIAS 초기형)과 같은 조건.
"""
import json
import os

DESIGN = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "design_mass.json")))
MASS = DESIGN["total"]
_TARGET = {k: dict(DESIGN[k]) for k in ("hat", "thigh", "shank", "foot")}
_HUMAN = {"hat": dict(m=47.46, x=0.0, z=0.2992, Ipitch=1.69), "thigh": dict(m=7.0, x=0.0, z=-0.19485, Ipitch=0.1267),
          "shank": dict(m=3.255, x=0.0, z=-0.19485, Ipitch=0.05696), "foot": dict(m=1.015, x=0.065, z=-0.042, Ipitch=0.005)}


def set_mix(a):
    """걸음 탐색용: 옛 사람 무게(a=0)에서 더미 설계 무게(a=1)로 조금씩 옮긴다."""
    for k in _TARGET:
        DESIGN[k] = {q: (1 - a) * _HUMAN[k][q] + a * _TARGET[k][q] for q in _TARGET[k]}


# (질량 비율, 길이 m)
SEG = {k: (DESIGN[k]["m"] / MASS, L) for k, L in (("hat", 0.80), ("thigh", 0.45), ("shank", 0.45), ("foot", 0.25))}
ANKLE_H = 0.07     # 발목 관절 높이
FOOT_BACK = 0.06   # 발목에서 뒤꿈치까지

# 관절 한계(rad, 설계값: 엉덩이 -50~75°, 무릎 0~105°, 발목 -35~30°) 와 구동기 한계(N·m) — 사람 보행 최대값의 약 2배 여유
JOINT = {
    #         범위(rad)              토크 한계  armature damping frictionloss
    # armature = 모터 회전자 관성 × 감속비² (예: 1.2e-4 kg·m² × 50² ≈ 0.3)
    "hip":   ((-0.873, 1.309),          250,      0.30,    1.0,    0.5),
    "knee":  ((-1.833, 0.0),          250,      0.25,    1.0,    0.5),
    "ankle": ((-0.611, 0.524),          200,      0.15,    1.0,    0.5),
}
CURVE = {}                    # 관절별 토크-속도 곡선. 비어 있으면 속도와 무관한 토크 한계
# 기본은 설계에 넣은 실제 모터(엉덩이 X12-320, 무릎·발목 AKE90-8). 다른 조합은 환경변수 MOTORS=엉덩이,무릎,발목, 옛 가상 모터는 MOTORS=none
MOTORS = os.environ.get("MOTORS") or DESIGN.get("real_motors", "none")
if MOTORS != "none":
    import motors
    CURVE = motors.apply(MOTORS.split(","), JOINT, DESIGN)
    MASS = DESIGN["total"]
    SEG = {k: (DESIGN[k]["m"] / MASS, v[1]) for k, v in SEG.items()}


GUIDE = DESIGN.get("guide")   # 옆 지지 팔: 앞뒤·위아래·숙임은 자유롭고, 무게 조금과 움직이는 질량만 더한다
if GUIDE:
    MASS = MASS + GUIDE["m"]; SEG = {k: (DESIGN[k]["m"] / MASS, v[1]) for k, v in SEG.items()}


def torque_limit(j, tau, om):
    """관절 j가 각속도 om(rad/s)에서 낼 수 있는 토크로 자른다. 브레이크 방향은 최대 토크까지 낼 수 있다고 본다."""
    lim = JOINT[j][1]
    if j in CURVE and tau * om > 0:
        w = abs(om) * 9.549296585513721; c = CURVE[j]; l = 0.0
        for (a, x), (b, y) in zip(c, c[1:]):
            if a <= w <= b:
                l = x + (y - x) * (w - a) / (b - a); break
        lim = min(lim, l)
    return min(lim, max(-lim, tau))



def seg_mass(k):
    return SEG[k][0] * MASS


def mjcf(push_body="hat"):
    L_hat, L_th, L_sh, L_ft = (SEG[k][1] for k in ("hat", "thigh", "shank", "foot"))
    hip_h = L_th + L_sh + ANKLE_H

    def inertial(k):
        """설계에서 구한 질량·무게중심·pitch 관성. 평면 모델이라 나머지 두 축 관성은 결과에 영향이 없다."""
        D = DESIGN[k]; I = D["Ipitch"]
        return f'<inertial pos="{D["x"]:.4f} 0 {D["z"]:.4f}" mass="{D["m"]:.4f}" diaginertia="{I:.5f} {I:.5f} {I:.5f}"/>'

    def joint(name, kind):
        (lo, hi), _, arm, damp, fric = JOINT[kind]
        return (f'<joint name="{name}" type="hinge" axis="0 -1 0" range="{lo} {hi}" limited="true" '
                f'armature="{arm}" damping="{damp}" frictionloss="{fric}"/>')

    def leg(s, y):
        return f"""
      <body name="{s}thigh" pos="0 {y} 0">
        {joint(s + 'hip', 'hip')}
        {inertial("thigh")}
        <geom type="capsule" fromto="0 0 0 0 0 -{L_th}" size="0.065" contype="0" conaffinity="1" rgba=".7 .7 .7 1"/>
        <body name="{s}shank" pos="0 0 -{L_th}">
          {joint(s + 'knee', 'knee')}
          {inertial("shank")}
          <geom type="capsule" fromto="0 0 0 0 0 -{L_sh - 0.08:.3f}" size="0.05" contype="0" conaffinity="1" rgba=".7 .7 .7 1"/>
          <body name="{s}foot" pos="0 0 -{L_sh}">
            {joint(s + 'ankle', 'ankle')}
            {inertial("foot")}
            <geom name="{s}heel" type="sphere" contype="0" conaffinity="1" pos="-{FOOT_BACK} 0 -{ANKLE_H - 0.02}" size="0.02" friction="1.0 0.02 0.002" rgba=".2 .2 .2 1"/>
            <geom name="{s}toe" type="sphere" contype="0" conaffinity="1" pos="{L_ft - FOOT_BACK - 0.02:.3f} 0 -{ANKLE_H - 0.02}" size="0.02" friction="1.0 0.02 0.002" rgba=".2 .2 .2 1"/>
            <site name="{s}sole" pos="{(L_ft / 2 - FOOT_BACK):.3f} 0 -{ANKLE_H}"/>
          </body>
        </body>
      </body>"""

    guide = (f'<body name="guide" pos="{GUIDE["x"]} 0 {GUIDE["z"]}"><inertial pos="0 0 0" mass="{GUIDE["m"]}" diaginertia=".002 .002 .002"/></body>' if GUIDE else "")
    acts = "\n".join(
        f'    <motor name="{s}{k}_m" joint="{s}{k}" ctrlrange="-{JOINT[k][1]} {JOINT[k][1]}" ctrllimited="true"/>'
        for s in "LR" for k in ("hip", "knee", "ankle"))
    return f"""<mujoco model="physical_ai_biped">
  <compiler angle="radian"/>
  <option timestep="0.001" gravity="0 0 -9.81" integrator="implicitfast"/>
  <default><geom condim="3" solref="0.005 1" solimp="0.95 0.99 0.001"/></default>
  <worldbody>
    <geom name="floor" type="plane" size="200 5 0.1" friction="1.0 0.02 0.002" rgba=".2 .3 .3 1"/>
    <body name="hat" pos="0 0 {hip_h:.4f}">
      <joint name="rootx" type="slide" axis="1 0 0" armature="{GUIDE['ax'] if GUIDE else 0}"/>
      <joint name="rootz" type="slide" axis="0 0 1" armature="{GUIDE['az'] if GUIDE else 0}"/>
      <joint name="rooty" type="hinge" axis="0 -1 0"/>
      {inertial("hat")}
      <geom type="capsule" fromto="0 0 0.05 0 0 {L_hat - 0.25}" size="0.13" contype="0" conaffinity="1" rgba=".8 .8 .8 1"/>
      <geom type="sphere" pos="0 0 {L_hat - 0.11}" size="0.11" contype="0" conaffinity="1" rgba=".8 .8 .8 1"/>
      <site name="imu" pos="0 0 0.25"/>
      {guide}
      {leg('L', 0.09)}
      {leg('R', -0.09)}
    </body>
  </worldbody>
  <actuator>
{acts}
  </actuator>
  <sensor>
    <framequat name="imu_quat" objtype="site" objname="imu"/>
    <gyro name="imu_gyro" site="imu"/>
    <accelerometer name="imu_acc" site="imu"/>
  </sensor>
</mujoco>
"""


if __name__ == "__main__":
    import mujoco
    xml = mjcf()
    open("biped.xml", "w").write(xml)
    m = mujoco.MjModel.from_xml_string(xml)
    print("bodies", m.nbody, "dof", m.nv, "actuators", m.nu, "total mass", round(sum(m.body_mass), 2))
