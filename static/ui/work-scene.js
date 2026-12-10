import * as THREE from 'three';

// Native geometry keeps the room interactive and independent of external assets.
export function createWorkScene(scene, avatarBounds, { reducedMotion = false } = {}) {
  const room = new THREE.Group();
  room.name = 'AgentWorkRoom';
  const height = avatarBounds.max.y - avatarBounds.min.y;
  room.scale.setScalar(height);
  scene.add(room);
  const materials = [];
  function material(color, extra = {}) {
    const m = new THREE.MeshStandardMaterial({ color, roughness: .68, metalness: .42, ...extra });
    materials.push(m); return m;
  }
  const dark = material(0x101b32), edge = material(0x263d58), black = material(0x081020);
  const floor = material(0x112237, { roughness: .4, metalness: .78 });
  const glow = material(0x66d8ff, { emissive: 0x35aadd, emissiveIntensity: 1.8 });
  const white = material(0x8bbaf0, { emissive: 0x4a82ba, emissiveIntensity: .85 });
  function hologram(color, opacity = .8) {
    const m = new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false, side: THREE.DoubleSide });
    materials.push(m); return m;
  }
  const cyan = hologram(0x52d6ff, .82), dimCyan = hologram(0x3c91c7, .25), violet = hologram(0x9e96ff, .65);
  function add(geometry, m, x = 0, y = 0, z = 0, parent = room) {
    const object = new THREE.Mesh(geometry, m);
    object.position.set(x, y, z); object.castShadow = true; object.receiveShadow = true;
    parent.add(object); return object;
  }
  function box(w, h, d, m, x, y, z, parent) { return add(new THREE.BoxGeometry(w, h, d), m, x, y, z, parent); }
  function slab(w, h, d, m, x, y, z, parent) {
    const radius = Math.min(.025, h / 3);
    const shape = new THREE.Shape();
    shape.moveTo(-w / 2 + radius, -h / 2);
    shape.lineTo(w / 2 - radius, -h / 2); shape.quadraticCurveTo(w / 2, -h / 2, w / 2, -h / 2 + radius);
    shape.lineTo(w / 2, h / 2 - radius); shape.quadraticCurveTo(w / 2, h / 2, w / 2 - radius, h / 2);
    shape.lineTo(-w / 2 + radius, h / 2); shape.quadraticCurveTo(-w / 2, h / 2, -w / 2, h / 2 - radius);
    shape.lineTo(-w / 2, -h / 2 + radius); shape.quadraticCurveTo(-w / 2, -h / 2, -w / 2 + radius, -h / 2);
    return add(new THREE.ExtrudeGeometry(shape, { depth: d, bevelEnabled: true, bevelSize: .006, bevelThickness: .006, bevelSegments: 1, steps: 1 }), m, x, y, z - d / 2, parent);
  }

  box(7, .08, 6, floor, 0, -.045, -.4);
  const grid = new THREE.GridHelper(7, 28, 0x3d789a, 0x19354f);
  materials.push(...(Array.isArray(grid.material) ? grid.material : [grid.material]));
  grid.position.y = .001; room.add(grid);
  box(6.6, 3.4, .09, dark, 0, 1.65, -2.0);
  for (let i = -3; i <= 3; i++) {
    box(.055, 3.3, .12, edge, i * .92, 1.6, -1.91);
    box(.012, 2.85, .013, white, i * .92 + .035, 1.6, -1.83);
  }
  box(6.2, .06, .13, edge, 0, .20, -1.91);
  box(6.2, .012, .015, glow, 0, .25, -1.83);
  for (const side of [-1, 1]) {
    const wall = box(.09, 3.4, 3.7, dark, side * 3.25, 1.65, -.1);
    wall.rotation.y = side * -.12;
    for (let i = 0; i < 3; i++) box(.012, 1.8, .035, white, side * 3.16, 1.3, -1 + i * .75);
    box(.04, .035, 3.2, glow, side * 2.4, .012, -.1);
    box(.025, .025, 2.1, white, side * .95, 2.3, -.65);
    for (let i = 0; i < 3; i++) {
      const x = side * (1.66 + i * .37);
      slab(.23, 1.15 + i * .14, .20, black, x, .58 + i * .07, -1.46);
      box(.009, 1.0 + i * .14, .012, glow, x - side * .065, .58 + i * .07, -1.34);
    }
  }
  add(new THREE.CylinderGeometry(.54, .60, .065, 64), black, 0, .0325, .12);
  add(new THREE.CylinderGeometry(.535, .535, .012, 64), edge, 0, .071, .12);
  const ring = add(new THREE.TorusGeometry(.542, .006, 6, 80), cyan, 0, .079, .12);
  ring.rotation.x = -Math.PI / 2; ring.castShadow = false;
  const orbitals = [];
  function orbital(radius, tube, m, x, y, z, horizontal = false, arc = Math.PI * 2) {
    const o = add(new THREE.TorusGeometry(radius, tube, 5, 100, arc), m, x, y, z);
    if (horizontal) o.rotation.x = -Math.PI / 2;
    o.castShadow = false; o.receiveShadow = false; return o;
  }
  orbital(.66, .003, dimCyan, 0, .083, .12, true);
  orbital(.79, .004, cyan, 0, .006, .12, true);
  orbital(.87, .002, dimCyan, 0, .009, .12, true);
  const arch = orbital(.91, .007, cyan, 0, .87, -.37, false, Math.PI * 1.8);
  arch.rotation.z = -.4; arch.rotation.y = -.08;
  const outerArch = orbital(1.03, .003, dimCyan, 0, .87, -.38, false, Math.PI * 1.74);
  outerArch.rotation.z = .12;
  const crown = orbital(.55, .003, violet, 0, 1.43, .12, true, Math.PI * 1.8); orbitals.push(crown);
  orbital(.59, .002, dimCyan, 0, 1.45, .12, true);
  const pulse = orbital(.69, .003, cyan, 0, .092, .12, true, Math.PI * .6); orbitals.push(pulse);
  const projection = add(new THREE.CylinderGeometry(.50, .53, 1.28, 48, 1, true), hologram(0x438bd0, .023), 0, .72, .12);
  projection.castShadow = false; projection.receiveShadow = false;
  // A decorative neural lattice creates depth without representing fake telemetry.
  const lattice = new THREE.Group(); lattice.position.set(0, 1.0, -1.55); lattice.scale.set(2.0, .95, .3); room.add(lattice);
  const latticeGeometry = new THREE.IcosahedronGeometry(1, 2);
  const latticeLineMaterial = new THREE.LineBasicMaterial({ color: 0x318bc4, transparent: true, opacity: .16, depthWrite: false, blending: THREE.AdditiveBlending }); materials.push(latticeLineMaterial);
  lattice.add(new THREE.LineSegments(new THREE.EdgesGeometry(latticeGeometry), latticeLineMaterial));
  const pointMaterial = new THREE.PointsMaterial({ color: 0x95cfff, size: .012, transparent: true, opacity: .6, depthWrite: false, blending: THREE.AdditiveBlending }); materials.push(pointMaterial);
  lattice.add(new THREE.Points(latticeGeometry, pointMaterial));
  const particleGeometry = new THREE.BufferGeometry(), positions = [];
  for (let i = 0; i < 120; i++) {
    const angle = i * 2.39996, radius = .72 + (i % 11) * .045;
    positions.push(Math.cos(angle) * radius, .18 + ((i * 37) % 113) / 113 * 1.5, -.22 + Math.sin(angle) * radius * .7);
  }
  particleGeometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  const particles = new THREE.Points(particleGeometry, pointMaterial); room.add(particles);
  for (let i = 0; i < 32; i++) {
    const angle = i * Math.PI / 16;
    const tick = box(.004, .002, i % 4 === 0 ? .055 : .025, cyan, Math.sin(angle) * .73, .097, .12 + Math.cos(angle) * .73);
    tick.rotation.y = angle; tick.castShadow = false;
  }
  for (const side of [-1, 1]) {
    const desk = new THREE.Group(); desk.position.set(side * .96, 0, -.36); desk.rotation.y = side * -.18; room.add(desk);
    slab(.79, .065, .49, edge, 0, .49, 0, desk);
    slab(.75, .035, .47, dark, 0, .54, 0, desk);
    box(.11, .46, .32, black, side * .19, .245, -.03, desk);
    box(.65, .012, .025, glow, 0, .53, .253, desk);
    const pad = box(.51, .005, .27, hologram(0x449fca, .22), 0, .59, .02, desk); pad.rotation.x = -.12; pad.castShadow = false;
    for (let i = 0; i < 5; i++) box(.26 - i * .025, .002, .003, cyan, -.07, .603 + i * .003, .1 - i * .042, desk);
  }

  const screens = [];
  function screen(w, h, x, y, z, angle) {
    const group = new THREE.Group(); group.position.set(x, y, z); group.rotation.y = angle; room.add(group);
    for (const side of [-1, 1]) {
      box(.004, h, .005, cyan, side * w / 2, 0, 0, group).castShadow = false;
      box(w, .004, .005, cyan, 0, side * h / 2, 0, group).castShadow = false;
    }
    const canvas = document.createElement('canvas'); canvas.width = 1024; canvas.height = Math.round(1024 * h / w);
    const texture = new THREE.CanvasTexture(canvas); texture.colorSpace = THREE.SRGBColorSpace;
    const m = new THREE.MeshBasicMaterial({ map: texture, transparent: true, opacity: .94, depthWrite: false, toneMapped: false, side: THREE.DoubleSide }); materials.push(m);
    add(new THREE.PlaneGeometry(w, h), m, 0, 0, .022, group).castShadow = false;
    box(w, .008, .012, glow, 0, -h / 2 - .015, .025, group);
    screens.push({ canvas, texture, group });
  }
  screen(.75, .45, -1.04, .96, -.38, .30);
  screen(.75, .45, 1.04, .96, -.38, -.30);
  screen(.94, .25, 0, 1.68, -.8, 0);
  // Clear working glass in front of the avatar leaves the face visible.
  const frontGlass = new THREE.Group(); frontGlass.position.set(0, .77, .39); frontGlass.rotation.x = -.13; room.add(frontGlass);
  const frontGlassMaterial = hologram(0x4d9bce, .065);
  add(new THREE.PlaneGeometry(.66, .25), frontGlassMaterial, 0, 0, 0, frontGlass).castShadow = false;
  for (const side of [-1, 1]) {
    box(.66, .002, .003, dimCyan, 0, side * .125, 0, frontGlass).castShadow = false;
    box(.002, .25, .003, dimCyan, side * .33, 0, 0, frontGlass).castShadow = false;
  }
  for (let i = 0; i < 4; i++) box(.20 + i * .025, .0015, .002, dimCyan, -.11, .065 - i * .034, .002, frontGlass).castShadow = false;
  const keyboardGlass = add(new THREE.BoxGeometry(.50, .003, .23), hologram(0x4388c2, .09), 0, .62, .265);
  keyboardGlass.castShadow = false;
  const keyMaterial = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: .75, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }); materials.push(keyMaterial);
  const keys = new THREE.InstancedMesh(new THREE.BoxGeometry(.036, .002, .028), keyMaterial, 32);
  const matrix = new THREE.Matrix4();
  for (let i = 0; i < 32; i++) {
    matrix.makeTranslation((i % 8 - 3.5) * .048, .624, .184 + Math.floor(i / 8) * .047);keys.setMatrixAt(i, matrix);keys.setColorAt(i, new THREE.Color(0x25516c));
  }
  room.add(keys);
  const keyColors={idle:new THREE.Color(0x163449),working:new THREE.Color(0x367da6),pressed:new THREE.Color(0xa8eaff)};
  let lastKeyFrame='';
  const statusNames = { idle: '等待任务', queued: '任务已排队', planning: '正在规划', running: '正在执行', verifying: '正在复核', completed: '任务完成', needs_attention: '需要检查', failed: '执行失败', cancelled: '任务已取消' };
  let state = { status: 'idle', goal: '', phase: '', steps: 0, tools: 0, configured: false };
  let signature = '', active = false;
  let activity = 'idle';
  const screenFont = '"Microsoft YaHei", "Segoe UI", sans-serif';
  function writePanel(screen, title, lines, accent) {
    const { canvas, texture } = screen, ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);ctx.fillStyle = 'rgba(5,20,42,.87)'; ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = '#18364c'; ctx.lineWidth = 2;
    for (let i = 30; i < canvas.width; i += 64) { ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, canvas.height); ctx.stroke(); }
    ctx.fillStyle = accent; ctx.fillRect(36, 34, 5, 35); ctx.font = `600 30px ${screenFont}`; ctx.fillText(title, 62, 62);
    ctx.fillStyle = '#c9eaff';
    lines.forEach((line, index) => { ctx.font = `${index === 0 ? 42 : 28}px ${screenFont}`; ctx.fillText(String(line).slice(0, 32), 40, 134 + index * 54, canvas.width - 80); });
    texture.needsUpdate = true;
  }
  function setState(next = {}) {
    const status = Object.hasOwn(statusNames, next.status) ? next.status : 'idle';
    state = { status, goal: String(next.goal || '').slice(0, 160), phase: String(next.phase || '').slice(0, 30), steps: Math.max(0, Math.min(1000, Number(next.steps) || 0)), tools: Math.max(0, Math.min(100000, Number(next.tools) || 0)), configured: Boolean(next.configured) };
    const key = JSON.stringify(state); if (signature === key) return; signature = key;
    active = ['queued', 'planning', 'running', 'verifying'].includes(status);
    const color = ['failed', 'needs_attention'].includes(status) ? '#ef947a' : status === 'completed' ? '#9ce8d1' : status === 'verifying' ? '#bdadff' : '#72daff';
    glow.color.set(color); glow.emissive.set(color);
    writePanel(screens[0], '任务终端', [statusNames[status], state.goal.slice(0, 24) || '把下一个目标交给我', state.goal.slice(24, 48)], color);
    writePanel(screens[1], '执行记录', [`${state.steps} 个计划步骤`, `${state.tools} 次工具调用`, state.configured ? '子 AI 已配置' : '等待配置子 AI'], color);
    writePanel(screens[2], 'MYBOT / CORE SYSTEM', [statusNames[status]], color);
    room.userData.workStatus = status;
  }
  setState();
  return {
    height, room, setState,
    update(time, workActivity = 'idle') {
      activity = workActivity;
      const typing = activity === 'typing';
      frontGlassMaterial.opacity = activity === 'idle' ? .065 : .17;
      const keyFrame=typing&&!reducedMotion?`${Math.floor(time*8)%32}:${(Math.floor(time*7)+17)%32}`:activity;
      if(keyFrame!==lastKeyFrame){
        for (let i = 0; i < 32; i++) keys.setColorAt(i, typing && !reducedMotion && (i === Math.floor(time * 8) % 32 || i === (Math.floor(time * 7) + 17) % 32) ? keyColors.pressed : activity === 'idle' ? keyColors.idle : keyColors.working);
        keys.instanceColor.needsUpdate = true;lastKeyFrame=keyFrame;
      }
      room.userData.workActivity = activity;
      glow.emissiveIntensity = !reducedMotion && active ? 1.8 + Math.sin(time * 2) * .3 : 1.5;
      if (!reducedMotion) {
        orbitals.forEach((o, i) => { o.rotation.z = time * (i ? -.07 : .025); });
        particles.rotation.y = time * .012;
      }
    },
    dispose() {
      room.traverse(o => { o.geometry?.dispose(); });
      materials.forEach(m => m.dispose()); screens.forEach(s => s.texture.dispose()); scene.remove(room);
    },
  };
}
