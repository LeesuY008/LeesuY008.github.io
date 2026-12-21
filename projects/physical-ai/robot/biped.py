"""사람 크기 평면(시상면) 보행 로봇 모델 — MuJoCo MJCF.

실제 로봇에 옮길 때 그대로 쓰는 값만 넣는다:
  - 조각 질량·길이·관성: Winter(2009) 인체측정 표, 몸무게 70 kg
  - 관절: 엉덩이·무릎·발목 x 2 (6개 구동), 관절 각도 한계
  - 구동기: 토크 한계, 모터 반사 관성(armature), 점성 마찰(damping), 쿨롱 마찰(frictionloss)
  - 접촉: 발바닥 앞·뒤 두 점(구), 바닥 마찰 1.0
몸통은 앞뒤(x)·위아래(z)·숙임(pitch)만 움직이는 평면 로봇이다.
실험실의 붐(boom) 보행 로봇(RABBIT, MABEL, ATRIAS 초기형)과 같은 조건.
"""
import numpy as np

MASS = 70.0
# Winter 표: (질량 비율, 길이 m)
SEG = {
    "hat":   (0.678, 0.80),   # 머리·팔·몸통(Head-Arms-Trunk), 엉덩이에서 머리끝까지
    "thigh": (0.100, 0.45),
    "shank": (0.0465, 0.45),
    "foot":  (0.0145, 0.25),
}
ANKLE_H = 0.07     # 발목 관절 높이
FOOT_BACK = 0.06   # 발목에서 뒤꿈치까지

# 관절 한계(rad, 굽힘 +) 와 구동기 한계(N·m) — 사람 보행 최대값의 약 2배 여유
JOINT = {
    #         범위(rad)              토크 한계  armature damping frictionloss
    # armature = 모터 회전자 관성 × 감속비² (예: 1.2e-4 kg·m² × 50² ≈ 0.3)
    "hip":   ((-0.6, 1.8),           250,      0.30,    1.0,    0.5),
    "knee":  ((-2.4, 0.0),           250,      0.25,    1.0,    0.5),
    "ankle": ((-0.7, 0.6),           200,      0.15,    1.0,    0.5),
}


def seg_mass(k):
    return SEG[k][0] * MASS


def cyl_inertia(m, L, r):
    """막대(원기둥) 관성: 길이축 z."""
    ixx = m * (3 * r * r + L * L) / 12
    izz = m * r * r / 2
    return ixx, ixx, izz


def mjcf(push_body="hat"):
    m_hat, L_hat = seg_mass("hat"), SEG["hat"][1]
    m_th, L_th = seg_mass("thigh"), SEG["thigh"][1]
    m_sh, L_sh = seg_mass("shank"), SEG["shank"][1]
    m_ft, L_ft = seg_mass("foot"), SEG["foot"][1]
    # 질량중심 위치(근위 관절에서): Winter 비율
    c_hat = 0.374 * L_hat * 1.0     # 엉덩이에서 HAT 질량중심 (≈0.30 m)
    c_th = 0.433 * L_th
    c_sh = 0.433 * L_sh
    hip_h = L_th + L_sh + ANKLE_H

    def inertial(m, pos_z, L, r):
        ixx, iyy, izz = cyl_inertia(m, L, r)
        return f'<inertial pos="0 0 {pos_z:.4f}" mass="{m:.4f}" diaginertia="{ixx:.5f} {iyy:.5f} {izz:.5f}"/>'

    def joint(name, kind):
        (lo, hi), _, arm, damp, fric = JOINT[kind]
        return (f'<joint name="{name}" type="hinge" axis="0 -1 0" range="{lo} {hi}" limited="true" '
                f'armature="{arm}" damping="{damp}" frictionloss="{fric}"/>')

    def leg(s, y):
        return f"""
      <body name="{s}thigh" pos="0 {y} 0">
        {joint(s + 'hip', 'hip')}
        {inertial(m_th, -c_th, L_th, 0.07)}
        <geom type="capsule" fromto="0 0 0 0 0 -{L_th}" size="0.065" contype="0" conaffinity="1" rgba=".7 .7 .7 1"/>
        <body name="{s}shank" pos="0 0 -{L_th}">
          {joint(s + 'knee', 'knee')}
          {inertial(m_sh, -c_sh, L_sh, 0.05)}
          <geom type="capsule" fromto="0 0 0 0 0 -{L_sh - 0.08:.3f}" size="0.05" contype="0" conaffinity="1" rgba=".7 .7 .7 1"/>
          <body name="{s}foot" pos="0 0 -{L_sh}">
            {joint(s + 'ankle', 'ankle')}
            <inertial pos="{L_ft / 2 - FOOT_BACK:.4f} 0 -{ANKLE_H * 0.6:.4f}" mass="{m_ft:.4f}" diaginertia="0.001 0.005 0.005"/>
            <geom name="{s}heel" type="sphere" contype="0" conaffinity="1" pos="-{FOOT_BACK} 0 -{ANKLE_H - 0.02}" size="0.02" friction="1.0 0.02 0.002" rgba=".2 .2 .2 1"/>
            <geom name="{s}toe" type="sphere" contype="0" conaffinity="1" pos="{L_ft - FOOT_BACK - 0.02:.3f} 0 -{ANKLE_H - 0.02}" size="0.02" friction="1.0 0.02 0.002" rgba=".2 .2 .2 1"/>
            <site name="{s}sole" pos="{(L_ft / 2 - FOOT_BACK):.3f} 0 -{ANKLE_H}"/>
          </body>
        </body>
      </body>"""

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
      <joint name="rootx" type="slide" axis="1 0 0"/>
      <joint name="rootz" type="slide" axis="0 0 1"/>
      <joint name="rooty" type="hinge" axis="0 -1 0"/>
      {inertial(m_hat, c_hat, 0.6, 0.15)}
      <geom type="capsule" fromto="0 0 0.05 0 0 {L_hat - 0.25}" size="0.13" contype="0" conaffinity="1" rgba=".8 .8 .8 1"/>
      <geom type="sphere" pos="0 0 {L_hat - 0.11}" size="0.11" contype="0" conaffinity="1" rgba=".8 .8 .8 1"/>
      <site name="imu" pos="0 0 0.25"/>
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
