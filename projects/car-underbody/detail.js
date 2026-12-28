// 동력 장치를 부품 단위로 만드는 모듈: 엔진(블록·크랭크·피스톤·헤드·밸브·캠·체인·볼트), 변속기, 구동 모터, 배터리 팩
// 형상은 배열(직렬·V형), 기통 수, 터보, 연료, 변속기에 따라 달라지는 대표 구조이며 제조사 도면이 아님
// 좌표: 크랭크축이 x축(앞쪽 +x), 위가 +y, 단위 m. 조립 단계는 steps[i].pose(k), k는 0(없음)~1(제자리)
window.makeDetail = function (THREE, mergeGeometries) {
  const std = (color, metalness, roughness, more) => new THREE.MeshStandardMaterial({ color, metalness, roughness, ...more });
  const M = {
    alu: std(0xb9bfc4, .72, .42), aluD: std(0x8d959b, .7, .5), iron: std(0x5d646a, .55, .6), steel: std(0xd3d8dc, .95, .2), forged: std(0x7a7f85, .85, .36),
    bolt: std(0xc9b26a, .85, .32), copper: std(0xc0703a, .85, .34), black: std(0x1d2023, .15, .6), rubber: std(0x121314, 0, .9), gasket: std(0x2f6f86, .3, .55),
    blue: std(0x2f6fa8, .3, .45), orange: std(0xe07a1f, .1, .5), green: std(0x1e6b46, .2, .55), hot: std(0x8a6f5c, .7, .5), white: std(0xe6e8ea, .1, .5), cell: std(0x4d6b7f, .45, .45),
  };
  const XRAY = { alu: 0, iron: 0, steel: 0, aluD: 0 }; for (const k in XRAY) { XRAY[k] = M[k].clone(); XRAY[k].transparent = true; XRAY[k].opacity = .2; XRAY[k].depthWrite = false; }
  const V3 = (x, y, z) => new THREE.Vector3(x, y, z), PI = Math.PI;
  const mx = (x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, sx = 1, sy = sx, sz = sx) => new THREE.Matrix4().compose(V3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)), V3(sx, sy, sz));
  const norm = g => {
    for (const k of Object.keys(g.attributes)) if (k !== 'position' && k !== 'normal') g.deleteAttribute(k);
    if (!g.index) { const n = g.attributes.position.count, a = new Uint32Array(n); for (let i = 0; i < n; i++) a[i] = i; g.setIndex(new THREE.BufferAttribute(a, 1)); }
    g.clearGroups(); g.morphAttributes = {}; return g;
  };
  // ----- 기본 형상 -----
  const box = (x, y, z, w, h, d) => new THREE.BoxGeometry(w, h, d).translate(x, y, z);
  const cx = (r, l, n = 20, r2 = r) => new THREE.CylinderGeometry(r2, r, l, n).rotateZ(-PI / 2);          // x축 원기둥 (r: -x쪽, r2: +x쪽)
  const cy = (r, l, n = 16, r2 = r) => new THREE.CylinderGeometry(r2, r, l, n);
  const cz = (r, l, n = 16) => new THREE.CylinderGeometry(r, r, l, n).rotateX(PI / 2);
  const ext = (sh, d, bevel = 0, curve = 10) => new THREE.ExtrudeGeometry(sh, { depth: d - bevel * 2, bevelEnabled: bevel > 0, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 2, curveSegments: curve }).translate(0, 0, bevel);
  const alongX = g => g.applyMatrix4(new THREE.Matrix4().set(0, 0, 1, 0, 0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 0, 1));   // (a,b,깊이) → (x=깊이, y=b, z=-a)
  const alongY = g => g.rotateX(-PI / 2);                                                                // (a,b,깊이) → (x=a, y=깊이, z=-b)
  const rect = (w, h, r = 0) => {
    const s = new THREE.Shape(), a = w / 2, b = h / 2;
    if (!r) return s.moveTo(-a, -b).lineTo(a, -b).lineTo(a, b).lineTo(-a, b).closePath();
    return s.moveTo(-a + r, -b).lineTo(a - r, -b).absarc(a - r, -b + r, r, -PI / 2, 0).lineTo(a, b - r).absarc(a - r, b - r, r, 0, PI / 2).lineTo(-a + r, b).absarc(-a + r, b - r, r, PI / 2, PI).lineTo(-a, -b + r).absarc(-a + r, -b + r, r, PI, PI * 1.5);
  };
  const hole = (s, x, y, r) => { const p = new THREE.Path(); p.absarc(x, y, r, 0, PI * 2, true); s.holes.push(p); return s; };
  const ring = (R, r, l, n = 14) => { const s = new THREE.Shape(); s.absarc(0, 0, R, 0, PI * 2); return alongX(ext(hole(s, 0, 0, r), l, 0, n)).translate(-l / 2, 0, 0); };
  const gear = (R, l, teeth, r = R * .3, m = .1) => {
    const s = new THREE.Shape();
    for (let i = 0; i < teeth; i++) for (const [f, q] of [[0, 1 - m], [.28, 1 - m], [.4, 1], [.62, 1], [.74, 1 - m]]) { const a = (i + f) / teeth * PI * 2; s[i || f ? 'lineTo' : 'moveTo'](Math.cos(a) * R * q, Math.sin(a) * R * q); }
    return alongX(ext(hole(s, 0, 0, r), l, 0, 6)).translate(-l / 2, 0, 0);
  };
  const tube = (pts, r, seg = 20, n = 8) => new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), seg, r, n);
  const lathe = (pts, n = 24) => new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(p[0], p[1])), n);
  // 원 여러 개를 감싸는 띠 (체인·벨트): [[a, b, r], …] → 고른 간격의 점
  function loop(cs, count) {
    const p = cs.flatMap(([a, b, r]) => Array.from({ length: 40 }, (_, i) => [a + r * Math.cos(i / 20 * PI), b + r * Math.sin(i / 20 * PI)])).sort((q, w) => q[0] - w[0] || q[1] - w[1]);
    const crs = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]), half = l => { const h = []; for (const q of l) { while (h.length > 1 && crs(h.at(-2), h.at(-1), q) <= 0) h.pop(); h.push(q); } h.pop(); return h; };
    const h = half(p).concat(half([...p].reverse())), len = h.map((q, i) => Math.hypot(h[(i + 1) % h.length][0] - q[0], h[(i + 1) % h.length][1] - q[1])), all = len.reduce((a, b) => a + b, 0), out = [];
    let i = 0, acc = 0;
    for (let k = 0; k < count; k++) { const d = all * k / count; while (acc + len[i] < d) acc += len[i++]; const t = (d - acc) / len[i], a = h[i], b = h[(i + 1) % h.length]; out.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, Math.atan2(b[1] - a[1], b[0] - a[0])]); }
    return out;
  }
  const beltGeo = (cs, w, th = .005) => {                                     // (a=z, b=y) 평면의 띠
    const p = loop(cs, 90), s = new THREE.Shape(), q = new THREE.Path(), at = ([a, b, t], o) => [-(a + Math.sin(t) * o), b - Math.cos(t) * o];
    p.forEach((c, i) => { s[i ? 'lineTo' : 'moveTo'](...at(c, th)); q[i ? 'lineTo' : 'moveTo'](...at(c, 0)); }); s.closePath(); q.closePath(); s.holes.push(q);
    return alongX(ext(s, w)).translate(-w / 2, 0, 0);
  };
  // 재질별로 모아 한 덩어리로 합치는 상자
  function part(...list) {                                                    // [재질, 형상, 행렬?] …
    const by = new Map(), g = new THREE.Group();
    for (const [m, geo, mat] of list) { const q = norm(geo); if (mat) q.applyMatrix4(mat); if (!by.has(m)) by.set(m, []); by.get(m).push(q); }
    for (const [m, l] of by) { const o = new THREE.Mesh(l.length > 1 ? mergeGeometries(l) : l[0], M[m]); if (l.length > 1) l.forEach(q => q.dispose()); g.add(o); }
    return g;
  }
  const smooth = k => 1 - Math.pow(1 - Math.min(1, Math.max(0, k)), 2.6);
  // ----- 조립 단계를 모으는 틀 -----
  const NAMES = { '피스톤에 링과 핀, 커넥팅 로드 조립': '피스톤과 커넥팅 로드' };
  function kit() {
    const root = new THREE.Group(), inner = new THREE.Group(), steps = []; root.add(inner);
    const K = {
      root, inner, steps,
      step(title, dur, pose, more = {}) {
        const ko = NAMES[title] || title; root.traverse(o => { if (o.isMesh) o.userData.ko ??= ko; });   // 눌렀을 때 보여 줄 이름
        let last = -1; steps.push({ title, dur, pose: k => { if (k === last) return; last = k; pose(k); }, ...more }); },
      // 물체가 off만큼 떨어진 곳에서 제자리로
      move(title, obj, off, dur = .8, isInner = false, parent) {
        const list = [].concat(obj), home = list.map(o => { o.traverse(m => { m.userData.ko = title; }); (parent || (isInner ? inner : root)).add(o); o.visible = false; return o.position.clone(); });
        K.step(title, dur, k => { list.forEach((o, i) => { const q = list.length > 1 ? Math.min(1, Math.max(0, k * (1 + .5) - .5 * i / list.length)) : k, e = 1 - smooth(q); o.visible = q > 0; o.position.copy(home[i]).addScaledVector(off, e); }); });
      },
      // 볼트: [{p, d(머리가 향하는 방향), r, l}] 순서대로 돌며 박힘
      bolts(title, list, dur = .9, isInner = false, parent) {
        const m = boltMesh(list.length); m.userData.ko = title; (parent || (isInner ? inner : root)).add(m); m.visible = false;
        K.step(title, dur, k => { m.visible = k > 0; if (k > 0) poseBolts(m, list, k); }, { bolts: list.length });
      },
      // 같은 물체 여러 개가 차례로
      many(title, geo, mat, list, off, dur = .9, isInner = false, parent) {
        const m = new THREE.InstancedMesh(norm(geo), M[mat], list.length), t = new THREE.Matrix4(); m.frustumCulled = false; m.userData.noVox = true; (parent || (isInner ? inner : root)).add(m); m.visible = false;
        const pose = k => { m.visible = k > 0; const n = list.length; list.forEach((a, i) => { const q = Math.min(1, Math.max(0, k * 1.6 - .6 * i / n)), e = 1 - smooth(q); t.copy(a); if (q <= 0) t.scale(V3(0, 0, 0)); t.elements[12] += off.x * e; t.elements[13] += off.y * e; t.elements[14] += off.z * e; m.setMatrixAt(i, t); }); m.instanceMatrix.needsUpdate = true; };
        if (title) K.step(title, dur, pose); return { m, pose };
      },
      dispose() { root.traverse(o => { if (o.isMesh) { o.geometry.dispose(); if (o.isInstancedMesh) o.dispose(); } }); },
    };
    return K;
  }
  const UP = V3(0, 1, 0), boltGeo = norm(mergeGeometries([norm(cy(1, 1.1, 6).translate(0, .55, 0)), norm(cy(1.35, .22, 10).translate(0, .1, 0)), norm(cy(.55, 3.4, 6).translate(0, -1.7, 0))]));
  function boltMesh(n) { const m = new THREE.InstancedMesh(boltGeo, M.bolt, n); m.frustumCulled = false; m.userData.noVox = true; return m; }
  const bq = new THREE.Quaternion(), bs = new THREE.Quaternion(), bm = new THREE.Matrix4(), bp = V3(), bz = V3();
  function poseBolts(m, list, k) {
    const n = list.length;
    list.forEach((b, i) => {
      const q = Math.min(1, Math.max(0, k * 1.7 - .7 * i / n)), e = 1 - q; bq.setFromUnitVectors(UP, b.d); bs.setFromAxisAngle(UP, e * 14); bq.multiply(bs);
      bp.copy(b.p).addScaledVector(b.d, e * (b.far || .09)); const s = q > 0 ? (b.r || .0065) : 0; m.setMatrixAt(i, bm.compose(bp, bq, bz.set(s, s, s)));
    });
    m.instanceMatrix.needsUpdate = true;
  }

  // =================================================================== 엔진
  // sp: { n 기통, v 뱅크(V형), fuel 'g'|'d', turbo 0~2, trans 'AT'|'DCT'|'CVT'|'HEV', gears, lay 'ff'|'fr', ex 배기 방향(±z), awd }
  function engine(sp) {
    const K = kit(), { root, inner } = K, dz = sp.fuel === 'd', nb = sp.v ? sp.n / 2 : sp.n, B = sp.small ? .074 : .084, p = B + (sp.v ? .02 : .011), r = .043, rod = .142, H = .222, L = nb * p + .03, ex = sp.ex || 1;
    const banks = sp.v ? [PI / 6, -PI / 6] : [0], xs = Array.from({ length: nb }, (_, i) => ((nb - 1) / 2 - i) * p), stag = sp.v ? .011 : 0, y0 = sp.v ? .12 : .088, W = B + .034;
    const ph = { 3: [0, 240, 120], 4: [0, 180, 180, 0], 5: [0, 144, 216, 288, 72], 6: [0, 240, 120, 120, 240, 0] }[nb].map(a => a * PI / 180);
    const bank = a => { const g = new THREE.Group(); g.rotation.x = a; return g; }, name = sp.v ? `V형 ${sp.n}기통` : `직렬 ${sp.n}기통`;
    const inB = (a, x, y, z) => V3(x, y * Math.cos(a) - z * Math.sin(a), y * Math.sin(a) + z * Math.cos(a)), hot = banks.map(a => sp.v ? Math.sign(a) : ex);   // 뱅크별 배기 쪽
    // --- 실린더 블록
    const bl = [], bw = sp.v ? .115 : .082, cast = dz ? 'iron' : 'alu';
    for (const [j, a] of banks.entries()) {
      const s = rect(L, W, .008); xs.forEach(x => hole(s, x + (j ? -stag : stag), 0, B / 2));
      bl.push([cast, alongY(ext(s, H - y0, 0, 12)).translate(0, y0, 0), mx(0, 0, 0, a)]);
      xs.forEach(x => bl.push(['steel', ring(B / 2 + .0015, B / 2 - .0015, H - y0 - .002, 14).rotateZ(PI / 2).translate(x + (j ? -stag : stag), (H + y0) / 2, 0), mx(0, 0, 0, a)]));
      for (let i = 0; i <= nb; i++) for (const s2 of [1, -1]) bl.push([cast, box((i - nb / 2) * p, (H + y0) / 2, s2 * (W / 2 + .004), .012, H - y0 - .02, .012), mx(0, 0, 0, a)]);
    }
    for (let i = 0; i <= nb; i++) { const s = new THREE.Shape(); s.moveTo(-bw, -.002).lineTo(-.031, -.002).absarc(0, -.002, .031, PI, 0, true).lineTo(bw, -.002).lineTo(bw, y0 * .8).lineTo(W * .5, y0 + .004).lineTo(-W * .5, y0 + .004).lineTo(-bw, y0 * .8).closePath(); bl.push([cast, alongX(ext(s, .016)).translate((i - nb / 2) * p - .008, 0, 0)]); }
    for (const s of [1, -1]) { bl.push([cast, box(0, y0 * .35, s * bw, L, y0 * .95 + .03, .01)]); for (let i = 0; i < nb; i++) bl.push([cast, box(xs[i], y0 * .3, s * (bw + .007), .01, y0 * .8, .008)]); }
    bl.push([cast, cz(.02, .03).translate(L * .3, .03, -ex * (bw + .012))], [cast, box(-L * .25, .05, ex * (bw + .01), .07, .04, .02)]);
    const block = part(...bl); K.move(`실린더 블록 (${name})`, block, V3(0, .5, 0), .9);
    // 속을 조립하는 동안에는 블록을 비쳐 보이게 함
    const solidMat = block.children.map(o => o.material), rayMat = solidMat.map(m => XRAY[Object.keys(M).find(k => M[k] === m)]);
    K.xray = on => { if (block.userData.x === on) return; block.userData.x = on; block.children.forEach((o, i) => { o.material = on ? rayMat[i] : solidMat[i]; o.renderOrder = on ? 2 : 0; }); };
    // --- 크랭크축
    const cr = [], pins = [], web = f => {
      const s = new THREE.Shape(); s.moveTo(-.026, r + .012); s.absarc(0, r, .029, PI * .85, PI * .15, true); s.lineTo(.036, 0); s.lineTo(.068, -.014); s.absarc(0, 0, .069, -.2, PI + .2, true); s.lineTo(-.036, 0); s.closePath();
      return alongX(ext(s, .013)).translate(-.0065, 0, 0).rotateX(f);
    };
    // web의 단면은 (z=-a, y=b). 회전 f는 핀이 +y에서 +z 쪽으로 도는 각
    const pinAt = (x, l, f) => cr.push(['steel', cx(.0225, l, 16).translate(x, r * Math.cos(f), r * Math.sin(f))]);
    xs.forEach((x, i) => {
      if (sp.v) { pinAt(x + .011, .021, ph[i]); pinAt(x - .011, .021, ph[i] + PI / 3); cr.push(['forged', web(ph[i]).translate(x + .027, 0, 0)], ['forged', web(ph[i] + PI / 3).translate(x - .027, 0, 0)]); banks.forEach((a, j) => pins.push({ x: x + (j ? -stag : stag), f: ph[i] + (j ? PI / 3 : 0), a, j })); }
      else { pinAt(x, .03, ph[i]); cr.push(['forged', web(ph[i]).translate(x + .021, 0, 0)], ['forged', web(ph[i]).translate(x - .021, 0, 0)]); pins.push({ x, f: ph[i], a: 0, j: 0 }); }
    });
    for (let i = 0; i <= nb; i++) cr.push(['steel', cx(.0265, p * .44, 20).translate((i - nb / 2) * p, 0, 0)]);
    cr.push(['steel', cx(.016, .1, 16).translate(L / 2 + .035, 0, 0)], ['steel', cx(.04, .016, 24).translate(-L / 2 - .006, 0, 0)]);
    const upper = Array.from({ length: nb + 1 }, (_, i) => mx((i - nb / 2) * p, 0, 0)), shell = () => { const s = new THREE.Shape(); s.absarc(0, 0, .0305, 0, PI); s.absarc(0, 0, .0272, PI, 0, true); return alongX(ext(s, .02)).translate(-.01, 0, 0); };
    K.many('크랭크축을 받치는 메인 베어링', shell(), 'copper', upper, V3(0, -.3, 0), .7, true);
    const crank = part(...cr); K.move('크랭크축', crank, V3(0, -.42, 0), 1, true);
    const capS = new THREE.Shape(); capS.moveTo(-.058, 0).lineTo(-.0305, 0).absarc(0, 0, .0305, PI, 0, false).lineTo(.058, 0).lineTo(.05, -.034).lineTo(.03, -.046).lineTo(-.03, -.046).lineTo(-.05, -.034).closePath();
    K.many('메인 베어링 캡', alongX(ext(capS, .02)).translate(-.01, -.002, 0), 'aluD', upper, V3(0, -.3, 0), .7, true);
    K.bolts('메인 캡 볼트', upper.flatMap((m, i) => [.045, -.045].map(z => ({ p: V3((i - nb / 2) * p, -.036, z), d: V3(0, -1, 0), r: .0068 }))), .9, true);
    // --- 피스톤과 커넥팅 로드
    const R = B / 2 - .0015, pg = lathe([[0, .03], [R * .55, .027], [R * .75, .03], [R - .001, .03], [R, .028], [R, .024], [R - .003, .024], [R - .003, .021], [R, .021], [R, .016], [R - .003, .016], [R - .003, .013], [R, .013], [R, .008], [R - .003, .008], [R - .003, .004], [R, .004], [R * .985, -.024], [R * .86, -.024], [R * .82, .002], [0, .006]], 26);
    const beam = () => { const s = new THREE.Shape(); s.moveTo(-.008, 0).lineTo(.008, 0).lineTo(.014, -rod + .028).lineTo(-.014, -rod + .028).closePath(); return alongX(ext(s, .014, .002)).translate(-.007, 0, 0); };
    const halfBig = up => { const s = new THREE.Shape(); if (up) { s.moveTo(.036, 0).lineTo(.036, .012).lineTo(.022, .033).lineTo(-.022, .033).lineTo(-.036, .012).lineTo(-.036, 0).lineTo(-.0235, 0).absarc(0, 0, .0235, PI, 0, true); } else { s.moveTo(-.036, 0).lineTo(-.036, -.014).lineTo(-.02, -.032).lineTo(.02, -.032).lineTo(.036, -.014).lineTo(.036, 0).lineTo(.0235, 0).absarc(0, 0, .0235, 0, PI, true); } s.closePath(); return alongX(ext(s, .019)).translate(-.0095, -rod, 0); };
    const parts = pins.map(q => {
      const g = new THREE.Group(), rd = part(['forged', ring(.0165, .011, .02, 12)], ['forged', beam()], ['forged', halfBig(true)]), cap = part(['forged', halfBig(false)]), pis = part(['alu', pg.clone()]);
      const rings = part(...[.0225, .0145, .006].map((y, i) => [i === 2 ? 'copper' : 'steel', ring(R + .0012, R - .003, .0022, 16).rotateZ(PI / 2).translate(0, y, 0)])), wrist = part(['steel', cx(.0108, B * .8, 14)]);
      const holder = bank(q.a), rg = new THREE.Group(); rg.add(rd, cap); g.add(pis, rings, wrist, rg); holder.add(g); inner.add(holder); g.position.x = q.x; g.visible = false; return { ...q, g, rg, rd, cap, pis, rings, wrist };
    });
    let hover = 0, theta = 0;
    const place = () => { for (const q of parts) { const f = q.f + theta - q.a, y = r * Math.cos(f) + Math.sqrt(rod * rod - (r * Math.sin(f)) ** 2); q.g.position.y = y + hover; q.rg.rotation.x = -Math.asin(r * Math.sin(f) / rod) * (hover > .02 ? 0 : 1 - hover / .02); } crank.rotation.x = theta; };
    K.step('피스톤에 링과 핀, 커넥팅 로드 조립', 1.9, k => {
      hover = .27; theta = 0; place();
      parts.forEach((q, i) => { const s = Math.min(1, Math.max(0, k * 1.35 - .35 * i / parts.length)), u = (a, b) => 1 - smooth((s - a) / (b - a)); q.g.visible = s > 0; q.cap.visible = false; q.pis.position.y = u(0, .35) * .2; q.rings.position.y = u(.3, .65) * .1; q.rings.visible = s > .3; q.wrist.position.x = u(.55, .9) * .14; q.wrist.visible = s > .55; q.rg.position.y = -u(.45, .85) * .16; q.rd.visible = s > .45; });
    });
    K.step('피스톤을 실린더에 넣기', 1.1, k => { if (k > 0) { hover = .27 * (1 - smooth(k)); theta = 0; place(); } });
    K.step('커넥팅 로드 캡과 볼트', .9, k => { parts.forEach((q, i) => { const s = Math.min(1, Math.max(0, k * 1.5 - .5 * i / parts.length)); q.cap.visible = s > 0; q.cap.position.y = -(1 - smooth(s)) * .2; }); });
    K.step('크랭크를 돌려 피스톤 움직임 확인', 3.2, k => { if (k > 0) { hover = 0; theta = ease2(k) * PI * 4; place(); } });
    // --- 오일펌프와 오일팬
    K.move('오일펌프와 흡입관', part(['aluD', cx(.036, .02, 20).translate(L * .36, -.07, .03)], ['forged', tube([V3(L * .36, -.075, .03), V3(L * .15, -.105, .02), V3(-L * .1, -.125, 0)], .008)], ['black', cy(.028, .012).translate(-L * .1, -.134, 0)]), V3(0, -.25, 0), .7, true);
    const pan = [['gasket', alongY(ext(hollow(rect(L, bw * 2 + .02, .01), L - .03, bw * 2 - .012), .003)).translate(0, -.016, 0)]], wall = (x, y, z, w, h, d) => pan.push(['aluD', box(x, y, z, w, h, d)]);
    wall(0, -.022, bw + .004, L, .01, .016); wall(0, -.022, -bw - .004, L, .01, .016);
    for (const s of [1, -1]) { wall(0, -.075, s * (bw - .004), L, .1, .008); wall(s * (L / 2 - .004), -.075, 0, .008, .1, bw * 2 - .004); }
    pan.push(['aluD', ext2(L * .62, .05, bw * 1.6).translate(-L * .16, -.148, 0)], ['aluD', box(0, -.123, 0, L, .008, bw * 2 - .004)]); for (let i = 0; i < 6; i++) wall(-L * .4 + i * L * .1, -.177, 0, .006, .012, bw * 1.3);
    pan.push(['bolt', cy(.009, .012, 6).translate(-L * .3, -.18, 0)]);
    K.move('오일팬과 개스킷', part(...pan), V3(0, -.35, 0), .8);
    K.bolts('오일팬 볼트', around(L, bw * 2 + .008, Math.round(L / .055), 3, (x, z) => ({ p: V3(x, -.027, z), d: V3(0, -1, 0), r: .005 })), .9);
    // --- 헤드: 떠 있는 동안 밸브를 끼우고, 그다음 내려앉음
    const heads = banks.map((a, j) => {
      const g = bank(a), s = rect(L, W + .02, .008), sx = j ? -stag : stag, b = [], h = hot[j], sg = sp.v ? 1 : 1; xs.forEach(x => hole(s, x + sx, 0, .012));
      b.push(['alu', alongY(ext(s, .042, 0, 8))]);
      for (const z of [1, -1]) b.push(['alu', box(0, .068, z * (W / 2 + .005), L, .056, .01)]);
      for (const x of [1, -1]) b.push(['alu', box(x * (L / 2 - .005), .064, 0, .01, .046, W + .01)]);
      for (let i = 0; i <= nb; i++) b.push(['alu', box((i - nb / 2) * p * .97, .06, 0, .012, .036, W)]);
      xs.forEach(x => { b.push(['alu', ring(.016, .012, .05, 12).rotateZ(PI / 2).translate(x + sx, .066, 0)]); b.push(['aluD', cz(.021, .03).translate(x + sx, .02, h * (W / 2 + .016))], ['alu', new THREE.BoxGeometry(.05, .032, .03).translate(x + sx, .024, -h * (W / 2 + .018))]); });
      const body = part(...b), lift = new THREE.Group(); lift.add(body); g.add(lift); root.add(g); lift.position.y = H; lift.visible = false; return { g, lift, a, j, sx, h, body };
    });
    const UPH = .2, liftAt = e => heads.forEach(h => { h.lift.position.y = H + .0015 + UPH * e; });
    K.step('실린더 헤드', .8, k => { heads.forEach(h => { h.lift.visible = k > 0; h.lift.position.y = H + UPH + .35 * (1 - smooth(k)); }); });
    const vs = h => xs.flatMap(x => [-1, 1].flatMap(z => [-1, 1].map(d => [x + h.sx + d * B * .2, z * .024]))), sprG = () => { const pts = []; for (let i = 0; i <= 40; i++) { const t = i / 40; pts.push(V3(Math.cos(t * PI * 9) * .0095, t * .034, Math.sin(t * PI * 9) * .0095)); } return new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 54, .0016, 4); };
    const vG = () => mergeGeometries([norm(lathe([[0, 0], [B * .175, .001], [B * .175, .003], [.005, .012], [.003, .02], [.003, .085], [0, .085]], 14))]);
    const va = heads.map(h => K.many(null, vG(), 'steel', vs(h).map(([x, z]) => mx(x, -.002, z)), V3(0, -.16, 0), 1, false, h.lift)), sa = heads.map(h => K.many(null, sprG(), 'forged', vs(h).map(([x, z]) => mx(x, .044, z)), V3(0, .16, 0), 1, false, h.lift));
    const tap = heads.map(h => K.many(null, cy(.0125, .012, 12), 'steel', vs(h).map(([x, z]) => mx(x, .08, z)), V3(0, .16, 0), 1, false, h.lift));
    K.step(`흡기·배기 밸브 ${sp.n * 4}개`, 1.1, k => va.forEach(o => o.pose(k)));
    K.step('밸브 스프링과 태핏', 1.1, k => { sa.forEach(o => o.pose(Math.min(1, k * 1.4))); tap.forEach(o => o.pose(Math.max(0, k * 1.6 - .6))); });
    const gk = banks.map((a, j) => { const s = rect(L, W + .012, .006); xs.forEach(x => hole(s, x + (j ? -stag : stag), 0, B / 2 + .001)); const g = bank(a), o = part(['gasket', alongY(ext(s, .0015, 0, 12)).translate(0, H, 0)]); g.add(o); inner.add(g); o.visible = false; return o; });
    K.step('헤드 개스킷', .6, k => gk.forEach(o => { o.visible = k > 0; o.position.x = (1 - smooth(k)) * (L + .15); }));
    K.step('헤드를 블록 위에 내려놓기', .8, k => { if (k > 0) liftAt(1 - smooth(k)); });
    const hb = heads.map(h => { const l = []; for (let i = 0; i <= nb; i++) for (const z of [1, -1]) l.push({ p: V3((i - nb / 2) * p * .97, .08, z * .044), d: V3(0, 1, 0), r: .0072, far: .16 }); const m = boltMesh(l.length); h.lift.add(m); m.visible = false; return { m, l }; });
    K.step('헤드 볼트', 1, k => hb.forEach(o => { o.m.visible = k > 0; if (k > 0) poseBolts(o.m, o.l, k); }), { bolts: (nb + 1) * 2 * banks.length });
    const camG = (h, z) => { const l = [['steel', cx(.0115, L + .02, 14).translate(.012, 0, 0)]], lobe = f => { const s = new THREE.Shape(); s.absarc(0, 0, .0165, PI * .1, PI * .9, false); s.quadraticCurveTo(-.012, -.018, 0, -.0265); s.quadraticCurveTo(.012, -.018, .0165, .003); return alongX(ext(s, .012, 0, 8)).translate(-.006, 0, 0).rotateX(f); }; xs.forEach((x, i) => [-1, 1].forEach(d => l.push(['steel', lobe(ph[i] / 2 + (z > 0 ? 1.9 : 0) + .6).translate(x + h.sx + d * B * .2, 0, 0)]))); const o = part(...l); o.position.set(0, .103, z); return o; };
    const cams = heads.flatMap(h => [1, -1].map(s => { const o = camG(h, s * .034); h.lift.add(o); o.visible = false; return o; }));
    K.step(sp.v ? '캠축 4개' : '캠축 2개', .9, k => cams.forEach((o, i) => { const s = Math.min(1, Math.max(0, k * 1.3 - .3 * i / cams.length)); o.visible = s > 0; o.position.y = .103 + (1 - smooth(s)) * .25; }));
    const cc = heads.map(h => ({ c: K.many(null, (() => { const s = new THREE.Shape(); s.moveTo(-.024, 0).lineTo(-.0125, 0).absarc(0, 0, .0125, PI, 0, true).lineTo(.024, 0).lineTo(.022, .012).lineTo(.009, .019).lineTo(-.009, .019).lineTo(-.022, .012).closePath(); return alongX(ext(s, .014)).translate(-.007, .103, 0); })(), 'alu', Array.from({ length: nb + 1 }, (_, i) => [1, -1].map(s => mx((i - nb / 2) * p * .97, 0, s * .034))).flat(), V3(0, .2, 0), 1, false, h.lift), l: Array.from({ length: nb + 1 }, (_, i) => [1, -1].flatMap(s => [1, -1].map(q => ({ p: V3((i - nb / 2) * p * .97, .115, s * .034 + q * .017), d: V3(0, 1, 0), r: .0036 })))).flat() }));
    cc.forEach((o, i) => { o.b = boltMesh(o.l.length); heads[i].lift.add(o.b); o.b.visible = false; });
    K.step('캠 캡과 볼트', 1, k => cc.forEach(o => { o.c.pose(Math.min(1, k * 1.8)); const q = Math.max(0, k * 1.8 - .8); o.b.visible = q > 0; if (q > 0) poseBolts(o.b, o.l, q); }), { bolts: cc.reduce((a, o) => a + o.l.length, 0) });
    // --- 타이밍 체인 (엔진 앞쪽)
    const fx = L / 2 + .014, cY = H + .103, cs = [[0, 0, .0165], [.034, cY, .031], [-.034, cY, .031]];
    const spk = banks.map((a, j) => { const x = fx + j * .009, g = bank(a), o = part(['forged', gear(.0185, .008, 18, .01, .16).translate(x, 0, 0)], ...[1, -1].map(s => ['forged', gear(.033, .008, 36, .008, .09).translate(x, cY, s * .034)]), ...[1, -1].map(s => ['bolt', cx(.009, .014, 6).translate(x + .008, cY, s * .034)])); g.add(o); inner.add(g); o.visible = false; return { o, g, x }; });
    K.step('타이밍 스프로킷', .7, k => spk.forEach(s => { s.o.visible = k > 0; s.o.position.x = (1 - smooth(k)) * .2; }));
    const links = spk.map(s => { const n = 74, pts = loop(cs, n), m = new THREE.InstancedMesh(norm(new THREE.BoxGeometry(.006, .0052, .0095)), M.steel, n); m.frustumCulled = false; m.userData.noVox = true; pts.forEach(([z, y, t], i) => m.setMatrixAt(i, new THREE.Matrix4().makeRotationX(-t).setPosition(s.x, y, z))); m.visible = false; s.g.add(m); return m; });
    const guide = spk.map(s => { const o = part(...[1, -1].map(q => ['black', tube([V3(s.x, .05, q * .032), V3(s.x, .16, q * .05), V3(s.x, cY - .045, q * .066)], .0045, 12, 6)])); o.visible = false; s.g.add(o); return o; });
    K.step('타이밍 체인과 가이드', 1.3, k => { links.forEach(m => { m.visible = k > 0; m.count = Math.max(1, Math.round(74 * Math.min(1, k * 1.25))); }); guide.forEach(o => { o.visible = k > .55; o.position.x = (1 - smooth((k - .55) / .45)) * .12; }); });
    const tc = banks.flatMap(a => [[...rot2(a, -.052, cY + .01), .022], [...rot2(a, .052, cY + .01), .022]]).concat([[bw, .0, .012], [-bw, .0, .012], [bw * .5, -.03, .02], [-bw * .5, -.03, .02]]), outl = loop(tc, 80), sh2 = (o, S = new THREE.Shape()) => { outl.forEach(([z, y, t], i) => S[i ? 'lineTo' : 'moveTo'](-(z + Math.sin(t) * o), y - Math.cos(t) * o)); S.closePath(); return S; };
    const rim = sh2(.006); rim.holes.push(sh2(-.004, new THREE.Path())); const cv = hole(sh2(.006), 0, 0, .02);
    K.move('타이밍 커버', part(['aluD', alongX(ext(rim, .03)).translate(fx - .012, 0, 0)], ['aluD', alongX(ext(cv, .005)).translate(fx + .018, 0, 0)], ['aluD', ring(.03, .02, .01, 14).translate(fx + .026, 0, 0)]), V3(.35, 0, 0), .8);
    K.bolts('타이밍 커버 볼트', loop(tc, 20).map(([z, y, t]) => ({ p: V3(fx + .023, y - Math.cos(t) * -.004, z + Math.sin(t) * -.004), d: V3(1, 0, 0), r: .0048 })), .8);
    // --- 헤드 커버, 점화·연료
    heads.forEach(h => { h.cover = part([dz || !sp.turbo ? 'black' : 'aluD', alongY(ext(rect(L + .004, W + .026, .014), .042, .008)).translate(0, .097, 0)], ['black', cy(.02, .016).translate(L * .36, .146, h.h * .03)], ...Array.from({ length: 5 }, (_, i) => [dz || !sp.turbo ? 'black' : 'aluD', box(0, .141, (i - 2) * .02, L * .9, .004, .005)])); h.cover.visible = false; h.lift.add(h.cover); h.cb = boltMesh(nb * 2 + 2); h.cl = Array.from({ length: nb + 1 }, (_, i) => [1, -1].map(s => ({ p: V3((i - nb / 2) * p * .98, .112, s * (W / 2 + .012)), d: V3(0, 1, 0), r: .0046 }))).flat(); h.lift.add(h.cb); h.cb.visible = false; });
    K.step('헤드 커버와 볼트', 1.1, k => heads.forEach(h => { h.cover.visible = k > 0; h.cover.position.y = (1 - smooth(k * 1.7)) * .3; const q = Math.max(0, k * 2 - 1); h.cb.visible = q > 0; if (q > 0) poseBolts(h.cb, h.cl, q); }), { bolts: (nb * 2 + 2) * banks.length });
    const plugG = h => part(...xs.flatMap(x => dz ? [['steel', cy(.008, .09).translate(x + h.sx, .14, 0)], ['black', box(x + h.sx, .188, 0, .024, .02, .034)]] : [['white', cy(.006, .05).translate(x + h.sx, .05, 0)], ['steel', cy(.009, .014, 6).translate(x + h.sx, .03, 0)], ['black', cy(.011, .08).translate(x + h.sx, .11, 0)], ['black', box(x + h.sx, .155, h.h * .012, .03, .024, .055)]])), pl = heads.map(h => { const o = plugG(h); h.lift.add(o); o.visible = false; return o; });
    K.step(dz ? '디젤 인젝터' : '점화플러그와 점화코일', .8, k => pl.forEach(o => { o.visible = k > 0; o.position.y = (1 - smooth(k)) * .28; }));
    // --- 흡기, 배기
    const rail = heads.map(h => { const z = -h.h * (W / 2 + .034), o = part(['steel', cx(.009, L * .92, 12).translate(0, .062, z)], ...xs.flatMap(x => [['steel', cy(.006, .04).translate(x + h.sx, .044, z)], ['green', box(x + h.sx, .052, z - h.h * .012, .012, .018, .014)]]), ['steel', cy(.014, .03, 6).translate(L * .4, .08, z)]); h.lift.add(o); o.visible = false; return { o, d: -h.h }; });
    K.step(dz ? '커먼레일과 연료 배관' : '연료 레일과 인젝터', .7, k => rail.forEach(({ o, d }) => { o.visible = k > 0; o.position.z = (1 - smooth(k)) * .25 * d; }));
    if (sp.v) {
      const im = [['black', ext2(L * .9, .07, .15).translate(0, H + .17, 0)], ['aluD', cx(.036, .05, 20).translate(-L * .5 - .02, H + .17, 0)]];
      heads.forEach(h => xs.forEach(x => { const a = inB(h.a, x + h.sx, H + .024, -h.h * (W / 2 + .028)); im.push(['black', tube([a, V3(x, a.y + .05, a.z * .8), V3(x, H + .15, a.z * .5)], .018, 10, 10)]); }));
      K.move('흡기 매니폴드', part(...im), V3(0, .35, 0), .9);
    } else {
      const z = -ex * .2, im = [['black', cx(.042, L * .92, 18).translate(0, H - .03, z)], ['black', new THREE.SphereGeometry(.042, 14, 10).translate(L * .46, H - .03, z)], ['aluD', cx(.034, .05, 20).translate(-L * .5 - .01, H - .03, z)], ['bolt', cx(.006, .012, 6).translate(-L * .5 - .04, H - .01, z)]];
      xs.forEach(x => im.push(['black', tube([V3(x, H + .024, -ex * (W / 2 + .03)), V3(x, H + .06, -ex * .13), V3(x, H + .04, -ex * .19), V3(x, H, z)], .0185, 14, 10)]));
      K.move('흡기 매니폴드와 스로틀', part(...im), V3(0, .05, -ex * .4), .9);
    }
    const turbo = s => [['hot', new THREE.TorusGeometry(.04, .022, 12, 24).rotateY(PI / 2).translate(-.05, 0, 0)], ['hot', cx(.034, .04, 18).translate(-.085, 0, 0)], ['iron', cx(.026, .07, 16)], ['alu', new THREE.TorusGeometry(.043, .021, 12, 24).rotateY(PI / 2).translate(.05, 0, 0)], ['alu', ring(.034, .027, .045, 16).translate(.085, 0, 0)], ['steel', cx(.024, .01, 9, .006).translate(.095, 0, 0)], ['alu', cy(.016, .06).translate(.05, .045, s * .03)], ['steel', cx(.018, .035).translate(.02, .06, s * .02)]].map(([m, g]) => [m, g]);
    heads.forEach((h, i) => {
      const s = h.h, zM = W / 2 + .07, em = xs.map(x => ['hot', tube([inB(h.a, x + h.sx, H + .02, s * (W / 2 + .028)), inB(h.a, x * .8, H + .012, s * zM), inB(h.a, x * .3, H - .05, s * (zM + .01))], .0145, 12, 9)]);
      em.push(['hot', cx(.022, L * .4, 14), new THREE.Matrix4().setPosition(inB(h.a, 0, H - .055, s * (zM + .01)))], ...xs.map(x => ['hot', box(x + h.sx, H + .02, s * (W / 2 + .031), .058, .04, .008), mx(0, 0, 0, h.a)]));
      const at = inB(h.a, 0, H - .12, s * (zM + .015)), t = sp.turbo > i || (sp.turbo && !sp.v);
      if (!t) em.push(['hot', cy(.045, .12, 18).translate(at.x - .02, at.y - .015, at.z)], ['hot', cy(.024, .05, 14, .045).translate(at.x - .02, at.y + .065, at.z)]);
      K.move((banks.length > 1 ? (s > 0 ? '한쪽 ' : '반대쪽 ') : '') + (t ? '배기 매니폴드' : '배기 매니폴드와 촉매'), part(...em), V3(0, 0, s * .35), .7);
      if (t) K.move('터보차저', part(...turbo(s).map(([m, g]) => [m, g.translate(at.x, at.y, at.z)])), V3(0, 0, s * .4), .9);
    });
    trans(K, sp, L, bw, ex);
    // --- 보기류와 벨트
    const px = fx + .045, az = -ex * (bw + .075), pul = [[0, 0, .068], [az, .15, .029], [az, -.03, .052], [ex * .05, .14, .045]], acc = [['black', gear(.068, .026, 60, .02, .03).translate(px, 0, 0)], ['steel', cx(.018, .03, 6).translate(px + .012, 0, 0)]];
    for (const [z, y, q] of pul.slice(1)) acc.push(['forged', ring(q, q * .3, .024, 18).translate(px, y, z)], ['forged', cx(q * .5, .012).translate(px, y, z)]);
    const alt = [['alu', cx(.058, .1, 22).translate(px - .075, .15, az)], ['copper', ring(.05, .04, .104, 16).translate(px - .075, .15, az)], ['alu', cx(.02, .14, 10).translate(px - .06, .15, az)], ...Array.from({ length: 12 }, (_, i) => ['black', box(px - .13, .15 + .04 * Math.cos(i * PI / 6), az + .04 * Math.sin(i * PI / 6), .012, .012, .01)])];
    K.move('발전기', part(...alt), V3(.1, 0, -ex * .35), .7);
    K.move('에어컨 컴프레서', part(['aluD', cx(.052, .13, 20).translate(px - .09, -.03, az)], ['aluD', box(px - .1, .015, az, .05, .03, .04)], ['steel', cx(.044, .02, 18).translate(px - .02, -.03, az)]), V3(.1, 0, -ex * .35), .7);
    K.move('워터펌프와 풀리', part(...acc, ['aluD', cx(.04, .035, 18).translate(px - .02, .14, ex * .05)]), V3(.3, 0, 0), .7);
    K.move('구동 벨트', part(['rubber', beltGeo(pul.map(([z, y, q]) => [z, y, q]), .02, .004).translate(px, 0, 0)]), V3(.3, 0, 0), .6);
    K.move('오일 필터와 배선', part(['orange', cz(.036, .08, 18).translate(L * .3, .03, -ex * (bw + .06))], ['black', tube([V3(-L * .45, H + .16, -ex * .03), V3(0, H + .185, -ex * .05), V3(L * .4, H + .16, -ex * .04), V3(L * .47, H, -ex * .09)], .009)], ...xs.map(x => ['black', tube([V3(x, H + .178, -ex * .045), V3(x, H + .175, -ex * .02), V3(x, H + .165, 0)], .004, 8, 6)])), V3(0, .3, 0), .6);
    K.seal = on => { inner.visible = !on; heads.forEach((h, i) => { [va[i].m, sa[i].m, tap[i].m, cc[i].c.m, cc[i].b, hb[i].m].forEach(m => { m.userData.hid = on; if (on) { m.userData.was ??= m.visible; m.visible = false; } else if (m.userData.was !== undefined) { m.visible = m.userData.was; delete m.userData.was; } }); }); cams.forEach(o => { o.visible = on ? false : o.visible || cc[0].b.visible; }); };
    K.name = name; K.L = L; K.rayTo = K.steps.findIndex(x => x.title === '오일팬과 개스킷'); return K;
  }
  const ease2 = x => x < .5 ? 2 * x * x : 1 - (2 - 2 * x) ** 2 / 2;
  const rot2 = (a, z, y) => [y * Math.sin(a) + z * Math.cos(a), y * Math.cos(a) - z * Math.sin(a)];
  function hollow(s, w, h) { const p = new THREE.Path(), a = w / 2, b = h / 2; p.moveTo(-a, -b).lineTo(-a, b).lineTo(a, b).lineTo(a, -b).closePath(); s.holes.push(p); return s; }
  const ext2 = (w, h, d) => alongY(ext(rect(w, d, Math.min(w, d) * .12), h, Math.min(.008, h * .2))).translate(0, -h / 2, 0);
  const around = (w, d, nx, nz, f) => { const o = []; for (let i = 0; i <= nx; i++) for (const s of [1, -1]) o.push(f((i / nx - .5) * (w - .02), s * d / 2)); for (let i = 1; i < nz; i++) for (const s of [1, -1]) o.push(f(s * (w / 2 - .008), (i / nz - .5) * d)); return o; };

  // ------------------------------------------------------------------- 변속기 (엔진 뒤 -x)
  const planet = (x, R) => [['forged', gear(R * .34, .02, 18, R * .14, .12).translate(x, 0, 0)], ...[0, 1, 2, 3].map(i => ['steel', gear(R * .27, .018, 14, R * .06, .14).translate(x, Math.cos(i * PI / 2 + x * 9) * R * .6, Math.sin(i * PI / 2 + x * 9) * R * .6)]), ['aluD', ring(R, R * .88, .026, 24).translate(x, 0, 0)]];
  const clutch = (x, R, n = 6) => Array.from({ length: n }, (_, i) => [i % 2 ? 'hot' : 'steel', ring(R - (i % 2) * .004, R * .62, .0035, 22).translate(x + i * .0055, 0, 0)]);
  function trans(K, sp, L, bw, ex) {
    const x0 = -L / 2 - .02, ff = sp.lay === 'ff', Lt = ff ? .2 : .46, dy = -.045, dzz = .19 * ex, T = sp.trans;
    K.move('플라이휠과 링 기어', part(['forged', gear(.128, .012, 90, .03, .035).translate(x0, 0, 0)], ['steel', ring(.1, .05, .01, 26).translate(x0 - .008, 0, 0)], ...Array.from({ length: 8 }, (_, i) => ['bolt', cx(.0065, .01, 6).translate(x0 - .016, .04 * Math.cos(i * PI / 4), .04 * Math.sin(i * PI / 4))])), V3(-.35, 0, 0), .7, true);
    const s = x0 - .05, g = [['steel', cx(.015, Lt, 14).translate(s - Lt / 2, 0, 0)]];
    if (T === 'HEV') {
      K.move('하이브리드 모터 고정자', part(['iron', ring(.118, .085, .05, 28).translate(x0 - .045, 0, 0)], ...Array.from({ length: 18 }, (_, i) => ['copper', box(x0 - .045, .1 * Math.cos(i * PI / 9), .1 * Math.sin(i * PI / 9), .066, .016, .016).applyMatrix4(mx())])), V3(-.35, 0, 0), .8, true);
      K.move('하이브리드 모터 회전자', part(['steel', ring(.082, .03, .046, 28).translate(x0 - .045, 0, 0)], ['blue', ring(.0835, .0815, .04, 28).translate(x0 - .045, 0, 0)]), V3(-.35, 0, 0), .7, true);
      g.push(...planet(s - .06, .075), ...planet(s - Lt * .55, .07)); K.move('동력 분배 기어', part(...g), V3(-.4, 0, 0), .9, true);
    } else if (T === 'DCT') {
      K.move('듀얼 클러치', part(...clutch(x0 - .055, .108, 8), ...clutch(x0 - .058, .06, 8), ['aluD', ring(.115, .109, .05, 26).translate(x0 - .04, 0, 0)]), V3(-.35, 0, 0), .8, true);
      const sh = [[0, 0], [.045, .056 * ex]]; g.length = 0; sh.forEach(([y, z], j) => { g.push(['steel', cx(.013, Lt, 14).translate(s - Lt / 2, y, z)]); for (let i = 0; i < 4; i++) { const q = .021 + .007 * i, R = j ? .0718 - q : q; g.push([i % 2 ? 'steel' : 'forged', gear(R, .02, Math.round(R * 620), .01, .09).translate(s - .025 - i * (Lt - .04) / 4, y, z)]); } });
      K.move('두 개의 변속 축과 기어', part(...g), V3(-.4, 0, 0), .9, true);
    } else if (T === 'CVT') {
      K.move('토크 컨버터', part(...converter(x0 - .045)), V3(-.35, 0, 0), .7, true);
      const pu = (y, z, w) => [['steel', cx(.075, .03, 26, .02).translate(s - .06 - w, y, z)], ['steel', cx(.02, .03, 26, .075).translate(s - .06 + w, y, z).scale(1, 1, 1)], ['forged', cx(.014, .16, 12).translate(s - .07, y, z)]];
      K.move('무단변속 풀리 한 쌍', part(...pu(0, 0, .02), ...pu(.02, .165 * ex, .026)), V3(-.4, 0, 0), .8, true);
      K.move('무단변속 금속 벨트', part(['steel', beltGeo([[0, 0, .05], [.165 * ex, .02, .038]], .022, .009).translate(s - .06, 0, 0)]), V3(-.35, 0, 0), .7, true);
    } else {
      K.move('토크 컨버터', part(...converter(x0 - .045)), V3(-.35, 0, 0), .7, true);
      const n = { 4: 2, 5: 3, 6: 3 }[sp.gears] || 4, st = (Lt - .03) / n;
      K.move('유성 기어', part(...g, ...Array.from({ length: n }, (_, i) => planet(s - .03 - i * st, ff ? .078 : .07)).flat()), V3(-.45, 0, 0), .9, true);
      K.move('다판 클러치', part(...Array.from({ length: n }, (_, i) => clutch(s - .03 - i * st - st * .5 - .008, ff ? .078 : .07, 5)).flat()), V3(-.45, 0, 0), .8, true);
    }
    if (ff) K.move('차동 기어', part(['forged', gear(.088, .024, 64, .04, .05).translate(s - .05, dy, dzz)], ['iron', cx(.045, .07, 18).translate(s - .09, dy, dzz)], ['steel', gear(.022, .02, 16, .012, .12).translate(s - .09, dy + .02, dzz)]), V3(-.4, 0, 0), .7, true);
    const c = [['aluD', ring(.15, .134, .014, 28).translate(x0 + .004, 0, 0)], ['aluD', new THREE.CylinderGeometry(.148, ff ? .13 : .1, .075, 28, 1, true).rotateZ(-PI / 2).translate(x0 - .04, 0, 0)], ['aluD', cx(ff ? .124 : .084, Lt - .02, 26, ff ? .13 : .1).translate(s - Lt / 2 - .012, 0, 0)]];
    for (let i = 0; i < 10; i++) c.push(['aluD', box(s - Lt / 2, 0, 0, Lt * .8, .01, ff ? .262 : .194), mx(0, 0, 0, i * PI / 10)]);
    if (ff) c.push(['aluD', cx(.104, .13, 24).translate(s - .065, dy, dzz)], ['aluD', cx(.05, .24, 18).translate(s - .07, dy, dzz)], ['aluD', box(s - .08, dy * .5, dzz * .5, .12, .16, Math.abs(dzz))]);
    else c.push(['aluD', cx(.05, .06, 18, .07).translate(s - Lt - .01, 0, 0)], ['steel', cx(.045, .012, 6).translate(s - Lt - .045, 0, 0)], ['black', ext2(Lt * .6, .035, .16).translate(s - Lt * .45, -.095, 0)]);
    if (sp.awd && !ff) c.push(['aluD', cx(.07, .09, 20).translate(s - Lt + .03, -.02, -.12 * ex)], ['aluD', box(s - Lt + .03, -.01, -.06 * ex, .08, .1, .12)]);
    const tn = T === 'HEV' ? '하이브리드 변속기 케이스' : T === 'DCT' ? `${sp.gears}단 듀얼 클러치 변속기 케이스` : T === 'CVT' ? '무단변속기 케이스' : `${sp.gears}단 자동변속기 케이스`;
    K.move(tn, part(...c), V3(-.55, 0, 0), 1);
    K.bolts('변속기 결합 볼트', Array.from({ length: 12 }, (_, i) => ({ p: V3(x0 - .004, .142 * Math.cos(i * PI / 6), .142 * Math.sin(i * PI / 6)), d: V3(-1, 0, 0), r: .0062 })), .8);
  }
  const converter = x => [['steel', lathe([[.03, -.035], [.075, -.036], [.112, -.022], [.122, 0], [.112, .022], [.075, .034], [.03, .035]], 30).rotateZ(-PI / 2).translate(x, 0, 0)], ['forged', ring(.034, .016, .085, 16).translate(x - .01, 0, 0)], ...[0, 1, 2, 3, 4, 5].map(i => ['bolt', cx(.007, .01, 6).translate(x + .034, .085 * Math.cos(i * PI / 3), .085 * Math.sin(i * PI / 3))])];

  // =================================================================== 구동 모터 (축이 x, 감속기는 -x쪽, 출력축은 z로 ds만큼 떨어짐)
  function motor(ds, label) {
    const K = kit(), Ls = .13, R = .118, dy = -.02;
    K.move(`${label} 하우징`, part(['alu', ring(.14, .121, Ls + .05, 34)], ['alu', ring(.14, .03, .008, 34).translate(Ls / 2 + .024, 0, 0)], ...Array.from({ length: 7 }, (_, i) => ['alu', ring(.147, .139, .005, 34).translate((i - 3) * .024, 0, 0)]), ['alu', box(0, -.135, 0, .13, .03, .12)]), V3(0, .4, 0), .8);
    const sl = new THREE.Shape(), n = 48; sl.absarc(0, 0, R, 0, PI * 2); const tooth = new THREE.Path(); for (let i = 0; i < n; i++) for (const [f, q] of [[0, .078], [.5, .078], [.5, .1], [1, .1]]) { const a = -(i + f) / n * PI * 2; tooth[i || f || q !== .078 ? 'lineTo' : 'moveTo'](Math.cos(a) * q, Math.sin(a) * q); } sl.holes.push(tooth);
    K.move('고정자 철심', part(['iron', alongX(ext(sl, Ls, 0, 20)).translate(-Ls / 2, 0, 0)]), V3(-.4, 0, 0), .8, true);
    const hp = Array.from({ length: n }, (_, i) => mx(0, 0, 0, i / n * PI * 2)), hair = mergeGeometries([norm(box(0, .089, 0, Ls + .03, .016, .0055)), norm(tube([V3(Ls / 2 + .01, .09, 0), V3(Ls / 2 + .028, .094, .012), V3(Ls / 2 + .01, .09, .024)], .0032, 8, 5)), norm(tube([V3(-Ls / 2 - .01, .09, 0), V3(-Ls / 2 - .028, .094, -.012), V3(-Ls / 2 - .01, .09, -.024)], .0032, 8, 5))]);
    K.many('구리 권선(헤어핀) 48개', hair, 'copper', hp, V3(-.3, 0, 0), 1.4, true);
    const ro = [['steel', ring(.075, .02, Ls, 30)], ['forged', cx(.0195, Ls + .12, 18)]]; for (let i = 0; i < 8; i++) for (const q of [1, -1]) ro.push(['blue', box(0, .058, 0, Ls + .003, .006, .026).applyMatrix4(mx(0, 0, q * .013, q * .32)), mx(0, 0, 0, i * PI / 4)]);
    K.move('자석을 심은 회전자', part(...ro), V3(-.45, 0, 0), 1, true);
    const be = x => [['steel', ring(.036, .03, .014, 18).translate(x, 0, 0)], ['steel', ring(.024, .0195, .014, 18).translate(x, 0, 0)], ...Array.from({ length: 9 }, (_, i) => ['steel', new THREE.SphereGeometry(.0042, 8, 6).translate(x, .027 * Math.cos(i * PI / 4.5), .027 * Math.sin(i * PI / 4.5))])];
    K.move('베어링과 칸막이', part(...be(-Ls / 2 - .04), ['alu', ring(.139, .036, .01, 30).translate(-Ls / 2 - .032, 0, 0)]), V3(-.3, 0, 0), .7, true);
    const gx = -Ls / 2 - .075;
    K.move('감속 기어', part(['steel', gear(.027, .024, 20, .019, .12).translate(gx + .012, 0, 0)], ['steel', gear(.064, .02, 48, .012, .06).translate(gx + .012, .046, ds * .42 + Math.sign(ds) * .012)], ['forged', gear(.026, .026, 20, .012, .12).translate(gx - .012, .046, ds * .42 + Math.sign(ds) * .012)], ['forged', cx(.012, .07, 12).translate(gx, .046, ds * .42 + Math.sign(ds) * .012)]), V3(-.35, 0, 0), .8, true);
    K.move('최종 기어와 차동 장치', part(['forged', gear(.084, .022, 62, .04, .05).translate(gx - .012, dy, ds)], ['iron', cx(.043, .06, 18).translate(gx + .02, dy, ds)]), V3(-.35, 0, 0), .8, true);
    const gc = [['aluD', cx(.105, .06, 26).translate(gx - .004, dy, ds)], ['aluD', cx(.118, .055, 26).translate(gx - .002, 0, 0)], ['aluD', box(gx - .002, .02, ds * .5, .055, .19, Math.abs(ds) + .05)], ['aluD', cx(.048, .42, 18).translate(0, dy, ds)], ...Array.from({ length: 5 }, (_, i) => ['aluD', box(gx - .034, .02, ds * .5, .006, .18, .006).applyMatrix4(mx(0, 0, (i - 2) * .045))])];
    K.move('감속기 덮개', part(...gc), V3(-.4, 0, 0), .8);
    K.bolts('감속기 볼트', loop([[0, 0, .124], [ds, dy, .111]], 14).map(([z, y]) => ({ p: V3(gx - .03, y * .95, z * .95), d: V3(-1, 0, 0), r: .0056 })), .8);
    const iy = .175; K.move('인버터 케이스', part(['alu', box(0, iy - .022, 0, .25, .008, .21)], ...[1, -1].flatMap(s => [['alu', box(0, iy, s * .102, .25, .05, .007)], ['alu', box(s * .122, iy, 0, .007, .05, .21)]]), ['alu', box(0, .135, 0, .12, .04, .12)]), V3(0, .35, 0), .7);
    K.move('전력 반도체와 콘덴서', part(['green', box(0, iy - .006, .03, .21, .004, .12)], ...[-1, 0, 1].map(i => ['black', box(i * .064, iy + .003, .04, .05, .014, .07)]), ...[-1, 0, 1].map(i => ['copper', box(i * .064, iy + .006, -.012, .014, .004, .04)]), ['blue', box(0, iy + .004, -.062, .2, .034, .055)]), V3(0, .3, 0), .8, true);
    K.move('인버터 덮개와 고전압 커넥터', part(['aluD', ext2(.256, .012, .216).translate(0, iy + .032, 0)], ...Array.from({ length: 7 }, (_, i) => ['aluD', box((i - 3) * .032, iy + .041, 0, .005, .008, .18)]), ['orange', cz(.018, .05).translate(.07, iy, .125 * -Math.sign(ds))], ['orange', cz(.018, .05).translate(.02, iy, .125 * -Math.sign(ds))]), V3(0, .3, 0), .7);
    K.bolts('인버터 볼트', around(.262, .206, 4, 3, (x, z) => ({ p: V3(x, iy + .038, z), d: V3(0, 1, 0), r: .0045 })), .7);
    K.seal = on => { inner(K).visible = !on; }; return K;
  }
  const inner = K => K.inner;

  // =================================================================== 배터리 내용물: 주어진 바닥 영역에 모듈을 깔고 배선·덮개·볼트
  // b: { x0, x1, z(반폭), y0, y1 }, n 모듈 수, cols 가로 줄 수, long(true면 앞뒤로 긴 모듈)
  function pack(b, n, cols, kwh, sure) {
    const K = kit(), rows = Math.ceil(n / cols), dx = (b.x1 - b.x0) / rows, dz = b.z * 2 / cols, h = b.y1 - b.y0, list = [], w = dx * .9, d = dz * .93;
    for (let i = 0; i < n; i++) { const r = Math.floor(i / cols), c = i % cols, m = r === rows - 1 && n % cols ? n % cols : cols; list.push(mx(b.x1 - dx * (r + .5), b.y0, (c - (m - 1) / 2) * dz)); }
    const long = w > d, len = long ? w : d, th = long ? d : w, q = [['cell', new THREE.BoxGeometry(w, h * .84, d).translate(0, h * .42, 0)]], ribs = Math.min(14, Math.max(5, Math.round(len / .035)));
    const cells = Array.from({ length: ribs }, (_, i) => { const a = (i / (ribs - 1) - .5) * len * .94; return norm(long ? box(a, h * .43, 0, .004, h * .87, d * 1.01) : box(0, h * .43, a, w * 1.01, h * .87, .004)); });
    const body = q[0][1], ends = mergeGeometries([norm(long ? box(len / 2, h * .42, 0, .006, h * .88, d) : box(0, h * .42, len / 2, w, h * .88, .006)), norm(long ? box(-len / 2, h * .42, 0, .006, h * .88, d) : box(0, h * .42, -len / 2, w, h * .88, .006)), ...cells]);
    const tabs = mergeGeometries([-1, 1].flatMap(s => Array.from({ length: ribs - 1 }, (_, i) => { const a = ((i + .5) / (ribs - 1) - .5) * len * .94, t = s * th * .3; return norm(long ? box(a, h * .87, t, len / ribs * .6, .003, .014) : box(t, h * .87, a, .014, .003, len / ribs * .6)); })));
    const A = K.many(null, body, 'cell', list, V3(0, .7, 0)), E = K.many(null, ends, 'aluD', list, V3(0, .7, 0)), T = K.many(null, tabs, 'copper', list, V3(0, .7, 0));
    K.step(`배터리 모듈${sure ? ` ${n}개` : ''}${kwh ? ` (${kwh} kWh)` : ''}`, 2.6, k => { A.pose(k); E.pose(k); T.pose(k); });
    const bus = []; for (let c = 0; c < cols; c++) { const z = (c - (cols - 1) / 2) * dz; bus.push(['orange', box((b.x0 + b.x1) / 2, b.y1 - .006, z + d * .12, (b.x1 - b.x0) * .92, .004, .016)]); } bus.push(['copper', box(b.x0 + .03, b.y1 - .004, 0, .02, .005, b.z * 1.7)], ['black', box(b.x0 + .06, b.y1 - .002, 0, .08, .012, .2)], ['green', box(b.x0 + .06, b.y1 + .005, 0, .06, .003, .16)]);
    K.move('부스바와 배터리 관리 장치', part(...bus), V3(0, .5, 0), .9);
    const cw = b.x1 - b.x0 + .05, cd = b.z * 2 + .06, lid = [['aluD', alongY(ext(rect(cw, cd, .04), .008, .002)).translate((b.x0 + b.x1) / 2, b.y1 + .004, 0)]]; for (let i = 0; i < 7; i++) lid.push(['aluD', box((b.x0 + b.x1) / 2, b.y1 + .013, (i - 3) * cd / 8, cw * .86, .004, .03)]);
    K.move('배터리 덮개', part(...lid), V3(0, .6, 0), .9);
    K.bolts('배터리 덮개 볼트', around(cw, cd - .03, 14, 10, (x, z) => ({ p: V3(x + (b.x0 + b.x1) / 2, b.y1 + .013, z), d: V3(0, 1, 0), r: .006 })), 1.1);
    K.seal = on => { [A, E, T].forEach(o => { if (on) { o.m.userData.was ??= o.m.visible; o.m.visible = false; } else if (o.m.userData.was !== undefined) { o.m.visible = o.m.userData.was; delete o.m.userData.was; } }); };
    return K;
  }
  return { M, part, kit, engine, motor, pack, boltMesh, poseBolts, mx, V3, box, cx, cy, cz, ring, gear, tube, ext, ext2, rect, alongX, alongY, cylR: ring, norm, lathe };
};
