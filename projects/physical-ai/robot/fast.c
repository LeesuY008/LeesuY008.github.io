// sim.py run("fb") 의 반복문을 C로 옮긴 것 (탐색용). 잡음은 파이썬이 만들어 넘기므로 결과가 sim.py 와 같아야 한다(fast_check.py).
#include <mujoco/mujoco.h>
#include <math.h>
#include <string.h>
// 관절 순서: 0 Lhip 1 Lknee 2 Lankle 3 Rhip 4 Rknee 5 Rankle (구동기 순서와 같음)
typedef struct { double q[6], dq[6], py, dpy, comx, vcom, ank[2]; int con[2]; } St;
typedef struct { double dt0, swh[2], swk[2], swa[2], stk[2], sta[2], cd[2], cv[2], torso, smooth, kp[4], kd[4], ksw[2], kst[2], po, kstk[2], airon, ah, ak, kf; } Par; // kp,kd: hip knee ankle torso (배율 적용 전 kp0ankle 별도)
static void forces(const mjModel* m, const mjData* d, const int* g, double F[2][2]) {
  memset(F, 0, 4 * sizeof(double)); double f[6];
  for (int i = 0; i < d->ncon; i++) {
    const mjContact* c = d->contact + i; int a = c->geom[0], b = c->geom[1], o = a == g[4] ? b : a, s = (o == g[0] || o == g[1]) ? 0 : (o == g[2] || o == g[3]) ? 1 : -1;
    if (s < 0) continue;
    mj_contactForce(m, d, i, f); const double* R = c->frame; double sg = a == g[4] ? 1 : -1;
    F[s][0] += sg * (R[0] * f[0] + R[3] * f[1] + R[6] * f[2]); F[s][1] += sg * (R[2] * f[0] + R[5] * f[1] + R[8] * f[2]);
  }
}
static void com(const mjModel* m, const mjData* d, int hat, double* x, double* z, double* vx, double* vz) {
  double J[3 * 32]; mj_jacSubtreeCom(m, (mjData*)d, J, hat); *x = d->subtree_com[3 * hat]; *z = d->subtree_com[3 * hat + 2]; *vx = *vz = 0;
  for (int i = 0; i < m->nv; i++) { *vx += J[i] * d->qvel[i]; *vz += J[2 * m->nv + i] * d->qvel[i]; }
}
#define NREC 28
// 반환: 기록 수. fall 에 넘어진 시각(-1: 없음)
int run(mjModel* m, mjData* d, const Par* p, double kpa0, const int* qa, const int* va, const int* geom, const int* body, // qa/va: 6관절, rootx, rootz, rooty
        const double* lim, const double* curve, const double* noise, const double* ns, int lag, double mtau, double mass, double warm, double tend,
        int push, double pt, double pf, double pd, int stop, double* rec, int* steps, double* fall, double* sat) {
  const double dt = m->opt.timestep, al = 1 - exp(-dt / mtau); int hat = body[0], N = (int)rint((tend + warm) / dt), nr = 0, init = 0, air = 0, tst = -1, stance = 0, state = 0, z = 0; long nc = 0, ns_ = 0;
  double ts = 0, cmd[6] = {0}, app[6] = {0}, tsw = 0, tah = 0, tj[6] = {0}, nextlog = 0; St buf[64]; int nb = 0; *fall = -1; *steps = 0;
  for (int i = 0; i < N; i++) {
    double t = -warm + i * dt, F[2][2], cz, vz; if (!z && t >= -1e-9) { z = 1; *steps = 0; }
    forces(m, d, geom, F); St s; const double* n = noise + 15 * i;
    for (int j = 0; j < 6; j++) { s.q[j] = d->qpos[qa[j]] + ns[0] * n[2 * j]; s.dq[j] = d->qvel[va[j]] + ns[1] * n[2 * j + 1]; }
    s.py = d->qpos[qa[8]] + ns[2] * n[12]; s.dpy = d->qvel[va[8]] + ns[3] * n[13];
    com(m, d, hat, &s.comx, &cz, &s.vcom, &vz); s.vcom += ns[4] * n[14];
    s.ank[0] = d->xpos[3 * body[1]]; s.ank[1] = d->xpos[3 * body[2]]; s.con[0] = F[0][1] > 30; s.con[1] = F[1][1] > 30;
    buf[nb % (lag + 1)] = s; nb++; St* o = &buf[nb > lag ? nb % (lag + 1) : 0];
    // ---- 제어기 ----
    ts += 0.001; int st = stance, sw = 1 - stance;
    if (state == 0 && ts >= p->dt0) { state = 1; ts = 0; }
    else if (state == 1 && o->con[sw] && ts > 0.03) { stance = sw; state = 0; ts = 0; (*steps)++; st = stance; sw = 1 - st; }
    int k = state, SH = 3 * sw, SK = SH + 1, SA = SH + 2, TH = 3 * st, TK = TH + 1, TA = TH + 2; double dx = o->comx - o->ank[st], tau[6];
    if (k == 0 || p->airon == 0) air = 0; else if (!o->con[st] && !air) { air = 1; tah = o->py + o->q[TH]; }
    if (!init || tst != st) { init = 1; tst = st; tsw = o->py + o->q[SH]; tah = o->py + o->q[TH]; tj[SK] = o->q[SK]; tj[TK] = o->q[TK]; tj[SA] = o->q[SA]; tj[TA] = o->q[TA]; }
    double a = fmin(1, 0.001 / p->smooth);
    tsw += a * (p->swh[k] + p->cd[k] * dx + p->cv[k] * o->vcom - tsw); tj[SK] += a * (p->swk[k] - tj[SK]); tj[TK] += a * ((air ? p->ak : p->stk[k]) - tj[TK]); tj[SA] += a * (p->swa[k] - tj[SA]); tj[TA] += a * (p->sta[k] - tj[TA]);
    tau[SH] = p->kp[0] * (tsw - o->py - o->q[SH]) - p->kd[0] * (o->dpy + o->dq[SH]);
    tau[SK] = p->ksw[k] * p->kp[1] * (tj[SK] - o->q[SK]) - sqrt(p->ksw[k]) * p->kd[1] * o->dq[SK];
    tau[TK] = p->kstk[k] * p->kp[1] * (tj[TK] - o->q[TK]) - sqrt(p->kstk[k]) * p->kd[1] * o->dq[TK];
    tau[SA] = p->kp[2] * (tj[SA] - o->q[SA]) - p->kd[2] * o->dq[SA];
    double ks = p->kst[k] * (p->kp[2] / kpa0); tau[TA] = ks * (tj[TA] - o->q[TA]) - p->kd[2] * sqrt(ks / p->kp[2]) * o->dq[TA] + (k == 1 ? p->po : 0);
    tau[TH] = -(p->kp[3] * (p->torso - o->py) - p->kd[3] * o->dpy) - tau[SH];
    if (air) { tah += a * (p->ah - tah); tau[TH] = p->kp[0] * (tah - o->py - o->q[TH]) - p->kd[0] * (o->dpy + o->dq[TH]); tau[TA] -= p->po; } else if (k == 1) tau[TK] += p->kf;
    for (int j = 0; j < 6; j++) {
      double l = lim[j], w = fabs(d->qvel[va[j]]) * 9.549296585513721; const double* c = curve + 20 * (j % 3);   // 관절마다 (rpm, N·m) 최대 10점, 첫 rpm 이 음수면 없음
      if (c[0] >= 0 && tau[j] * d->qvel[va[j]] > 0) { double v = 0; for (int q = 0; q < 9 && c[2 * q + 2] > c[2 * q]; q++) if (w >= c[2 * q] && w <= c[2 * q + 2]) { v = c[2 * q + 1] + (c[2 * q + 3] - c[2 * q + 1]) * (w - c[2 * q]) / (c[2 * q + 2] - c[2 * q]); break; } l = fmin(l, v); }
      cmd[j] = fmin(l, fmax(-l, tau[j])); }
    if (t >= -1e-9) { if (nc % 10 == 0) for (int j = 0; j < 6; j++) ns_ += fabs(cmd[j]) >= lim[j] - 1e-6; nc++; }
    for (int j = 0; j < 6; j++) { app[j] += al * (cmd[j] - app[j]); d->ctrl[j] = app[j]; }
    memset(d->xfrc_applied + 6 * hat, 0, 6 * sizeof(double)); memset(d->qfrc_applied, 0, m->nv * sizeof(double));
    if (t < 0) { double w = t < -1.5 ? 1 : -t / 1.5; d->qfrc_applied[va[7]] += w * (0.4 * mass * 9.81 - 300 * d->qvel[va[7]]); d->qfrc_applied[va[8]] += w * (3000 * (p->torso - d->qpos[qa[8]]) - 300 * d->qvel[va[8]]); }
    if (push && t >= pt && t < pt + pd) d->xfrc_applied[6 * hat] = pf;
    mj_step(m, d); if (t < 0) continue;
    if (*fall < 0 && (d->xpos[3 * hat + 2] < 0.6 || fabs(d->qpos[qa[8]]) > 0.9)) { *fall = t; if (stop) break; }
    if (t + 1e-9 >= nextlog) {
      nextlog += 1.0 / 30; double* r = rec + NREC * nr++; forces(m, d, geom, F); r[0] = t; r[1] = d->qpos[qa[8]]; com(m, d, hat, r + 2, r + 3, r + 4, r + 5);
      r[6] = F[0][0]; r[7] = F[0][1]; r[8] = F[1][0]; r[9] = F[1][1];
      for (int j = 0; j < 6; j++) { r[10 + 3 * j - (j > 5)] = d->qpos[qa[j]]; r[11 + 3 * j] = d->qvel[va[j]]; r[12 + 3 * j] = app[j]; }
      // stance 는 따로 저장
      ((int*)(steps + 1))[nr - 1] = stance;
    }
  }
  *sat = nc ? (double)ns_ / (6.0 * ((nc + 9) / 10)) : 0; return nr;
}
