// 화면 속 인형의 관절 위치만으로 힘·토크·에너지를 거꾸로 계산하는 역동역학 모듈.
// (다리 관절·지면반력은 아래 mergePhysics 가 MuJoCo 물리 시뮬레이션의 실제 값으로 덮어쓴다)
// 영상에서 사람 동작을 뽑아 분석할 때와 같은 순서다:
//   위치 → (미분) 속도 → (미분) 가속도 → 질량을 곱해 힘 → 팔 길이를 곱해 토크 → 각속도를 곱해 일률
// 좌표: x 앞, y 위, z 옆(three.js). 각 분절은 질량중심에 몰린 점질량으로 본다(회전 관성 무시).
import * as THREE from 'three';

export const MASS = 64.0;        // 더미 로봇 설계 무게 (kg, 다리 모터는 실제 제품, 팔 모터·배터리는 가정 크기)
export const G = 9.81;

// 3D Builds 더미 설계에서 계산한 몸 전체 대비 질량 비율과 질량중심 위치(근위 관절에서의 비율). 팔은 표시용 추정에만 쓴다
export const SEGS = [
  { id: 'head',   m: 0.0246,  pt: 'head' },
  { id: 'trunk',  m: 0.4688,  a: 'hip',  b: 'chest', f: 0.5 },
  { id: 'Luarm',  m: 0.0324,  a: 'LS',   b: 'LE',    f: 0.436 },
  { id: 'Ruarm',  m: 0.0324,  a: 'RS',   b: 'RE',    f: 0.436 },
  { id: 'Lfarm',  m: 0.0203,  a: 'LE',   b: 'LW',    f: 0.682 },
  { id: 'Rfarm',  m: 0.0203,  a: 'RE',   b: 'RW',    f: 0.682 },
  { id: 'Lthigh', m: 0.0997,  a: 'LH',   b: 'LK',    f: 0.578 },
  { id: 'Rthigh', m: 0.0997,  a: 'RH',   b: 'RK',    f: 0.578 },
  { id: 'Lshank', m: 0.0744, a: 'LK',   b: 'LA',    f: 0.549 },
  { id: 'Rshank', m: 0.0744, a: 'RK',   b: 'RA',    f: 0.549 },
  { id: 'Lfoot',  m: 0.0265, pt: 'LF' },
  { id: 'Rfoot',  m: 0.0265, pt: 'RF' },
];

// 관절: 관절점, 그 아래(먼 쪽) 분절들, 위쪽 분절, 아래쪽 분절
export const JOINTS = [
  { id: 'Lhip',   p: 'LH', side: 'L', leg: true, distal: ['Lthigh', 'Lshank', 'Lfoot'], prox: 'trunk',  dist: 'Lthigh', name: '왼 엉덩이' },
  { id: 'Rhip',   p: 'RH', side: 'R', leg: true, distal: ['Rthigh', 'Rshank', 'Rfoot'], prox: 'trunk',  dist: 'Rthigh', name: '오른 엉덩이' },
  { id: 'Lknee',  p: 'LK', side: 'L', leg: true, distal: ['Lshank', 'Lfoot'],           prox: 'Lthigh', dist: 'Lshank', name: '왼 무릎' },
  { id: 'Rknee',  p: 'RK', side: 'R', leg: true, distal: ['Rshank', 'Rfoot'],           prox: 'Rthigh', dist: 'Rshank', name: '오른 무릎' },
  { id: 'Lankle', p: 'LA', side: 'L', leg: true, distal: ['Lfoot'],                     prox: 'Lshank', dist: null,     name: '왼 발목' },
  { id: 'Rankle', p: 'RA', side: 'R', leg: true, distal: ['Rfoot'],                     prox: 'Rshank', dist: null,     name: '오른 발목' },
  { id: 'Lsho',   p: 'LS', side: 'L', leg: false, distal: ['Luarm', 'Lfarm'],           prox: 'trunk',  dist: 'Luarm',  name: '왼 어깨' },
  { id: 'Rsho',   p: 'RS', side: 'R', leg: false, distal: ['Ruarm', 'Rfarm'],           prox: 'trunk',  dist: 'Ruarm',  name: '오른 어깨' },
];

// glTF 물체 이름 → 관절 기호
const NODE = {
  hip: 'pelvis', head: 'head', chest: 'neck', LH: 'Lthigh', RH: 'Rthigh', LK: 'Lknee_j', RK: 'Rknee_j',
  LF: 'Lfoot', RF: 'Rfoot', LS: 'Lsho', RS: 'Rsho', LE: 'Lfarm', RE: 'Rfarm', LW: 'Lhand', RW: 'Rhand',
};
const FOOT_TO_ANKLE = new THREE.Vector3(-0.06, 0.035, 0); // Blender에서 발 상자를 발목보다 앞·아래에 둔 만큼

/** 애니메이션을 fps 간격으로 돌려 가며 관절 위치를 기록한다. */
export function sample(root, mixer, lane, duration, fps) {
  const nodes = {};
  for (const [k, n] of Object.entries(NODE)) nodes[k] = root.getObjectByName(`${lane}_${n}`);
  const out = [];
  const v = new THREE.Vector3();
  const n = Math.round(duration * fps);
  for (let i = 0; i <= n; i++) {
    mixer.setTime(Math.min(i / fps, duration - 1e-4));
    root.updateMatrixWorld(true);
    const J = {};
    for (const k in nodes) { nodes[k].getWorldPosition(v); J[k] = [v.x, v.y, v.z]; }
    J.LA = add(J.LF, FOOT_TO_ANKLE.toArray());
    J.RA = add(J.RF, FOOT_TO_ANKLE.toArray());
    out.push(J);
  }
  return out;
}

const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const len = (a) => Math.hypot(a[0], a[1], a[2]);
const crossZ = (a, b) => a[0] * b[1] - a[1] * b[0];          // 옆축(z) 둘레 회전 성분
const lerp = (a, b, f) => add(a, mul(sub(b, a), f));

function diff(arr, dt) {           // 가운데 차분
  return arr.map((_, i) => {
    const a = arr[Math.max(0, i - 1)], b = arr[Math.min(arr.length - 1, i + 1)];
    const span = (Math.min(arr.length - 1, i + 1) - Math.max(0, i - 1)) * dt;
    return Array.isArray(a) ? mul(sub(b, a), 1 / span) : (b - a) / span;
  });
}
function smooth(arr, w) {          // 이동 평균 (미분할수록 커지는 떨림 줄이기)
  return arr.map((_, i) => {
    let s = Array.isArray(arr[0]) ? [0, 0, 0] : 0, c = 0;
    for (let k = Math.max(0, i - w); k <= Math.min(arr.length - 1, i + w); k++) {
      s = Array.isArray(s) ? add(s, arr[k]) : s + arr[k]; c++;
    }
    return Array.isArray(s) ? mul(s, 1 / c) : s / c;
  });
}

/**
 * frames: sample() 결과, opts.validUntil: 이 시각 이후(넘어짐)는 계산하지 않음,
 * opts.pushT: 밖에서 민 시각(그 순간의 가속도는 땅이 아니라 미는 힘 때문이므로 지면반력에서 뺀다)
 */
export function analyze(frames, fps, opts = {}) {
  const dt = 1 / fps, n = frames.length;
  const valid = frames.map((_, i) => i * dt <= (opts.validUntil ?? Infinity));
  const pushIdx = opts.pushT != null ? Math.round(opts.pushT * fps) : -99;

  // 1) 분절 질량중심 위치
  const segPos = {};
  for (const s of SEGS) segPos[s.id] = frames.map((J) => s.pt ? J[s.pt] : lerp(J[s.a], J[s.b], s.f));
  // 2) 속도·가속도
  const segVel = {}, segAcc = {};
  for (const s of SEGS) {
    segVel[s.id] = diff(segPos[s.id], dt);
    segAcc[s.id] = smooth(diff(segVel[s.id], dt), 1);   // 디딤발이 바뀌는 순간 가속도 방향이 뒤집히므로 평균은 짧게
  }
  // 분절 각도(옆에서 본 기울기)와 각속도
  const segAng = {}, segOmega = {};
  for (const s of SEGS) {
    if (s.pt) continue;
    let prev = null;
    segAng[s.id] = frames.map((J) => {
      const d = sub(J[s.b], J[s.a]);
      let a = Math.atan2(d[1], d[0]);
      if (prev != null) {   // 각도가 ±180°를 넘을 때 끊기지 않게 이어 붙이기
        while (a - prev > Math.PI) a -= 2 * Math.PI;
        while (prev - a > Math.PI) a += 2 * Math.PI;
      }
      prev = a; return a;
    });
    segOmega[s.id] = smooth(diff(segAng[s.id], dt), 1);
  }

  const res = [];
  const acc = { wPos: 0, wNeg: 0, wKin: 0, wPot: 0, wExt: 0, joint: Object.fromEntries(JOINTS.map((j) => [j.id, 0])) };
  let last = null, x0 = null, lastGrf = null;
  for (let i = 0; i < n; i++) {
    const J = frames[i];
    if (!valid[i]) { res.push({ valid: false, J, acc: { ...acc } }); continue; }
    let com = [0, 0, 0], vcom = [0, 0, 0], acom = [0, 0, 0], ke = 0;
    for (const s of SEGS) {
      com = add(com, mul(segPos[s.id][i], s.m));
      vcom = add(vcom, mul(segVel[s.id][i], s.m));
      acom = add(acom, mul(segAcc[s.id][i], s.m));
      ke += 0.5 * s.m * MASS * len(segVel[s.id][i]) ** 2;
    }
    const pe = MASS * G * com[1];
    // 디딤발 = 더 낮은 발
    const stance = J.LA[1] <= J.RA[1] ? 'L' : 'R';
    const ank = J[stance + 'A'];
    const cop = [ank[0], 0, ank[2]];              // 압력중심(발이 땅을 누르는 점)
    const isPush = Math.abs(i - pushIdx) <= 3;
    // 3) 뉴턴 제2법칙: 지면반력 세로 성분 = M(a_y + g).
    //    앞뒤 성분은 역진자 가정(힘이 발에서 무게중심을 향함)으로 잡는다. 시뮬레이션이 다리 질량을 뺀
    //    역진자로 몸통을 움직였기 때문에, 팔다리 질량까지 넣은 M·a_x를 그대로 쓰면 앞뒤 힘이 과소 추정된다.
    const fy = MASS * (acom[1] + G);
    let grf = [fy * (com[0] - cop[0]) / com[1], fy, 0];
    const grfNewtonX = MASS * acom[0];
    if (isPush && lastGrf) grf = lastGrf.slice();  // 미는 순간의 가속도는 손이 만든 것
    lastGrf = grf;
    // 4) 관절 토크(뉴턴–오일러, 점질량 근사)와 일률
    const joints = {};
    for (const j of JOINTS) {
      const p = J[j.p];
      let m = 0;
      for (const sid of j.distal) {
        const s = SEGS.find((q) => q.id === sid);
        const ra = sub(segPos[sid][i], p);
        const f = mul(add(segAcc[sid][i], [0, G, 0]), s.m * MASS);
        m += crossZ(ra, f);
      }
      if (j.leg && j.side === stance) m -= crossZ(sub(cop, p), grf);
      const wRel = (j.dist ? segOmega[j.dist][i] : 0) - segOmega[j.prox][i];
      const power = m * wRel;
      joints[j.id] = { torque: m, omega: wRel, power };
      if (!isPush) {
        acc.joint[j.id] += Math.max(0, power) * dt;
        acc.wPos += Math.max(0, power) * dt;
        acc.wNeg += Math.min(0, power) * dt;
      }
    }
    // 관절 각도 (무릎 굽힘, 엉덩이 굽힘)
    const angle = (a, b, c) => { const u = sub(a, b), w = sub(c, b); return Math.acos(Math.max(-1, Math.min(1, (u[0] * w[0] + u[1] * w[1] + u[2] * w[2]) / (len(u) * len(w))))); };
    const kneeFlex = { L: Math.PI - angle(J.LH, J.LK, J.LA), R: Math.PI - angle(J.RH, J.RK, J.RA) };
    const trunkDown = sub(J.hip, J.chest);
    const hipFlex = {};
    for (const sd of 'LR') {
      const th = sub(J[sd + 'K'], J[sd + 'H']);
      const a = Math.acos(Math.max(-1, Math.min(1, (trunkDown[0] * th[0] + trunkDown[1] * th[1]) / (Math.hypot(trunkDown[0], trunkDown[1]) * Math.hypot(th[0], th[1])))));
      hipFlex[sd] = th[0] >= trunkDown[0] * (len(th) / len(trunkDown)) ? a : -a;
    }
    // 5) 에너지와 Cavagna 회수율
    const keCom = 0.5 * MASS * vcom[0] ** 2;
    if (x0 == null) x0 = com[0];
    if (last && !isPush) {
      acc.wKin += Math.max(0, keCom - last.keCom);
      acc.wPot += Math.max(0, pe - last.pe);
      acc.wExt += Math.max(0, keCom + pe - last.keCom - last.pe);
    }
    last = { keCom, pe };
    const dist = com[0] - x0;
    const omega0 = Math.sqrt(G / com[1]);
    const xi = com[0] + vcom[0] / omega0;           // 포착점
    const swing = stance === 'L' ? 'R' : 'L';
    res.push({
      valid: true, J, com, vcom, acom, ke, pe, keCom, grf, grfNewtonX, cop, stance, swing, joints, kneeFlex, hipFlex, isPush,
      xi, omega0, dist,
      swingFootV: segVel[swing + 'foot'][i], footV: { L: segVel.Lfoot[i], R: segVel.Rfoot[i] }, handV: { L: segVel.Lfarm[i], R: segVel.Rfarm[i] },
      acc: { ...acc, joint: { ...acc.joint } },
      recovery: acc.wKin + acc.wPot > 0 ? (acc.wKin + acc.wPot - acc.wExt) / (acc.wKin + acc.wPot) : 0,
      cot: dist > 0.5 ? acc.wPos / (MASS * dist) : null,
    });
  }
  return res;
}

const LEG_JOINTS = ['Lhip', 'Rhip', 'Lknee', 'Rknee', 'Lankle', 'Rankle'];
/**
 * MuJoCo 물리 시뮬레이션 값으로 덮어쓰기.
 * 다리 관절의 토크·각속도·일률, 지면반력, 디딤발은 시뮬레이션에서 모터와 접촉이 실제로 낸 값이다.
 * 팔(어깨)은 시뮬레이션에서 몸통 질량에 포함돼 모터가 없으므로 위 역동역학 추정값(표시용)을 그대로 둔다.
 * ph: physics.json 의 한 레인 배열 [{j:{Lhip:[q,dq,tau,P],…}, g:{L:[Fx,Fz],R:[…]}, s:'L'|'R'|null}]
 */
export function mergePhysics(res, ph, fps, validUntil = Infinity) {
  const dt = 1 / fps;
  const acc = { wPos: 0, wNeg: 0, wKin: 0, wPot: 0, wExt: 0, joint: Object.fromEntries(JOINTS.map((j) => [j.id, 0])) };
  let x0 = null, last = null;
  res.forEach((r, i) => {
    const p = ph[i];
    if (!p) return;
    if (i * dt > validUntil) { r.valid = false; }
    if (!r.valid) { r.acc = { ...r.acc, ...acc, joint: { ...acc.joint } }; return; }
    r.estimated = {};
    for (const id of LEG_JOINTS) {
      const [q, dq, tau] = p.j[id];
      r.joints[id] = { torque: tau, omega: dq, power: tau * dq, q };
    }
    for (const id of ['Lsho', 'Rsho']) r.estimated[id] = true;
    const gL = p.g.L, gR = p.g.R, fz = gL[1] + gR[1];
    r.grf = [gL[0] + gR[0], fz, 0];
    r.grfFeet = { L: gL, R: gR };
    const w = fz > 1 ? gL[1] / fz : (r.J.LA[1] <= r.J.RA[1] ? 1 : 0);
    r.cop = [r.J.LA[0] * w + r.J.RA[0] * (1 - w), 0, r.J.LA[2] * w + r.J.RA[2] * (1 - w)];
    r.stance = p.s || (gL[1] >= gR[1] ? 'L' : 'R');
    r.swing = r.stance === 'L' ? 'R' : 'L';
    r.swingFootV = r.footV[r.swing];
    r.kneeFlex = { L: -p.j.Lknee[0], R: -p.j.Rknee[0] };
    r.hipFlex = { L: p.j.Lhip[0], R: p.j.Rhip[0] };
    r.pitch = p.p;
    // 무게중심 에너지도 물리 시뮬레이션의 실제 무게중심 위치·속도로 계산한다
    r.keCom = 0.5 * MASS * (p.v[0] ** 2 + p.v[1] ** 2);
    r.pe = MASS * G * p.c[1];
    r.ke = r.keCom;                                   // 그래프·숫자도 무게중심 운동에너지로 (진자 주고받기 비교용)
    if (last) {
      acc.wKin += Math.max(0, r.keCom - last.keCom);
      acc.wPot += Math.max(0, r.pe - last.pe);
      acc.wExt += Math.max(0, r.keCom + r.pe - last.keCom - last.pe);
    }
    last = { keCom: r.keCom, pe: r.pe };
    r.recovery = acc.wKin + acc.wPot > 0 ? (acc.wKin + acc.wPot - acc.wExt) / (acc.wKin + acc.wPot) : 0;
    for (const j of JOINTS) {
      const P = r.joints[j.id].power;
      acc.joint[j.id] += Math.max(0, P) * dt;
      if (!r.estimated[j.id]) { acc.wPos += Math.max(0, P) * dt; acc.wNeg += Math.min(0, P) * dt; }
    }
    if (x0 == null) x0 = r.com[0];
    r.acc = { ...r.acc, ...acc, joint: { ...acc.joint } };
    r.cot = r.dist > 0.5 ? acc.wPos / (MASS * r.dist) : null;
  });
  return res;
}
