import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';

const parameters = new URLSearchParams(location.search);
const embedded = parameters.get('embed') === '1';
const workScene = parameters.get('scene') === 'work';
document.body.classList.toggle('embedded', embedded);
document.body.classList.toggle('work-scene', workScene);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
let vrm, controls, renderer, resetView, socket, retryTimer, disposed = false;
let lastMotion = 0, frameId, paused = false;
let environment, workMotion, workView = 'wide', workState = {}, previewStarted = 0;

function report(state, message) {
  document.getElementById('status').textContent = message;
  if (window.parent !== window) window.parent.postMessage({ type: 'mybot-viewer', state, message }, location.origin);
}

function connectVMC() {
  if (disposed) return;
  socket = new WebSocket(`${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/ws/vmc`);
  socket.onopen = () => report('vmc', '动捕通道已连接');
  socket.onmessage = event => {
    if (!vrm) return;
    try {
      const data = JSON.parse(event.data);
      if (data.type === 'bone' && typeof data.name === 'string') {
        const name = data.name.charAt(0).toLowerCase() + data.name.slice(1);
        const bone = vrm.humanoid.getNormalizedBoneNode(name);
        if (bone && Array.isArray(data.rotation) && data.rotation.length === 4) {
          bone.quaternion.fromArray(data.rotation);
          lastMotion = performance.now();
        }
      } else if (data.type === 'blendshape') {
        const names = { Blink: 'blink', Blink_L: 'blinkLeft', Blink_R: 'blinkRight', A: 'aa', I: 'ih', U: 'ou', E: 'ee', O: 'oh', Joy: 'happy', Angry: 'angry', Sorrow: 'sad', Fun: 'relaxed' };
        const name = names[data.name] || data.name;
        if (vrm.expressionManager.getExpression(name)) {
          vrm.expressionManager.setValue(name, Math.max(0, Math.min(1, Number(data.weight) || 0)));
          lastMotion = performance.now();
        }
      }
    } catch (error) { console.warn('忽略无效动捕数据', error.name); }
  };
  socket.onclose = () => { if (!disposed) retryTimer = setTimeout(connectVMC, 3000); };
  socket.onerror = () => {}; // close 会触发重连，不重新下载模型。
}

async function initialize() {
  const scene = new THREE.Scene();
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, workScene ? 1.5 : 2));
  renderer.setClearColor(0, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.25;
  document.body.appendChild(renderer.domElement);
  renderer.domElement.setAttribute('aria-label', '可拖动旋转和滚轮缩放的 VRM 人物模型');
  const camera = new THREE.PerspectiveCamera(32, 1, 0.01, 100);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.autoRotateSpeed = 0.65;
  controls.enablePan = !embedded;
  controls.minPolarAngle = 0.55;
  controls.maxPolarAngle = 2.2;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x5b5d61, 2.2));
  const key = new THREE.DirectionalLight(0xfff2dc, 2.4);
  key.position.set(-2, 3, 4);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xdee9ff, 2.0);
  rim.position.set(2, 2, -3);
  scene.add(rim);

  function resize() {
    const width = innerWidth || 1, height = innerHeight || 1;
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height);
    resetView?.();
  }
  window.addEventListener('resize', resize);
  resize();
  const requested = parameters.get('model') || '/static/vrm/Chocolat.vrm';
  const modelURL = new URL(requested.replace(/\\/g, '/'), location.origin + '/');
  if (modelURL.origin !== location.origin || !modelURL.pathname.startsWith('/static/') || !modelURL.pathname.toLowerCase().endsWith('.vrm')) throw new Error('请在配置中选择 static 目录内的 .vrm 模型');
  const loader = new GLTFLoader();
  loader.register(parser => new VRMLoaderPlugin(parser));
  report('loading', '正在载入 VRM 人物…');
  const gltf = await new Promise((resolve, reject) => loader.load(modelURL.href, resolve, progress => {
    const percent = progress.total ? Math.round(progress.loaded / progress.total * 100) : null;
    report('loading', percent === null ? '正在载入 VRM 人物…' : `正在载入人物 ${percent}%`);
  }, reject));
  vrm = gltf.userData.vrm;
  if (!vrm) throw new Error('此文件没有可用的 VRM 人物数据');
  VRMUtils.rotateVRM0(vrm);
  scene.add(vrm.scene);
  const leftArm = vrm.humanoid.getNormalizedBoneNode('leftUpperArm');
  const rightArm = vrm.humanoid.getNormalizedBoneNode('rightUpperArm');
  if (leftArm) leftArm.rotation.z = 1.1;
  if (rightArm) rightArm.rotation.z = -1.1;
  vrm.update(0);
  const bounds = new THREE.Box3().setFromObject(vrm.scene);
  const size = bounds.getSize(new THREE.Vector3());
  const center = bounds.getCenter(new THREE.Vector3());
  if (workScene) {
    const { createWorkScene } = await import('./work-scene.js?v=20261202-actions');
    environment = createWorkScene(scene, bounds, { reducedMotion });
    environment.setState(workState);
    vrm.scene.position.add(new THREE.Vector3(-center.x, size.y * .079 - bounds.min.y, size.y * .12 - center.z));
    scene.background = new THREE.Color(0x080f22);
    scene.fog = new THREE.Fog(0x080f22, size.y * 3.5, size.y * 9);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMappingExposure = 1.05;
    scene.children.find(o => o.isHemisphereLight).intensity = .9;
    key.intensity = 1.9; key.color.set(0xdcecff); rim.intensity = 2.3; rim.color.set(0x83baff);
    key.castShadow = true; key.shadow.mapSize.set(1024, 1024);
    key.shadow.camera.left = key.shadow.camera.bottom = -size.y * 2;
    key.shadow.camera.right = key.shadow.camera.top = size.y * 2;
    key.shadow.normalBias = .015; key.shadow.radius = 3;
    vrm.scene.traverse(o => { if (o.isMesh) o.castShadow = true; });
    controls.enablePan = true; controls.minPolarAngle = .65; controls.maxPolarAngle = 1.52;
    const { createWorkMotion } = await import('./work-motion.js?v=20261202-actions');
    workMotion = createWorkMotion(vrm, size.y, { reducedMotion });
  }
  resetView = () => {
    if (workScene) {
      const h = size.y, close = workView === 'close';
      controls.target.set(0, h * (close ? .70 : .79), h * -.16);
      const narrow = camera.aspect < 1.05;
      camera.position.set(h * (close ? .35 : .62), h * (close ? .91 : 1.10), h * (close ? 1.8 : narrow ? 4.1 : 3.55));
      controls.minDistance = h * 1.1; controls.maxDistance = h * 7;
      controls.update(); return;
    }
    const distance = Math.max(size.y, size.x / camera.aspect) / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))) * 1.12;
    controls.target.set(center.x, center.y, center.z);
    camera.position.set(center.x, center.y + size.y * 0.02, center.z + distance);
    controls.minDistance = size.y * 0.7;
    controls.maxDistance = size.y * 5;
    controls.update();
  };
  resetView();
  let shaderFailed = false;
  renderer.debug.onShaderError = () => { shaderFailed = true; };
  renderer.compile(scene, camera);
  if (shaderFailed) throw new Error('此设备无法渲染当前模型材质');
  renderer.render(scene, camera);
  report('ready', workScene ? '工作场景已就绪' : 'VRM 人物已就绪');
  connectVMC();
  const clock = new THREE.Clock();
  let elapsed = 0, lastFrame = 0;
  function animate(timestamp = performance.now()) {
    if (disposed) return;
    frameId = requestAnimationFrame(animate);
    if (paused || document.hidden) { clock.getDelta(); return; }
    if (timestamp - lastFrame < 1000 / 30) return;
    lastFrame = timestamp;
    const delta = Math.min(clock.getDelta(), 0.05);
    elapsed += delta;
    if (!reducedMotion && performance.now() - lastMotion > 2000) {
      const chest = vrm.humanoid.getNormalizedBoneNode('chest');
      if (chest) chest.rotation.x = Math.sin(elapsed * 1.7) * 0.009;
      const blinkTime = elapsed % 4.4;
      vrm.expressionManager.setValue('blink', blinkTime < 0.15 ? Math.sin(blinkTime / 0.15 * Math.PI) : 0);
    }
    const realStatus = environment?.room.userData.workStatus;
    let activity = realStatus === 'running' ? 'typing' : realStatus === 'verifying' ? 'checking' : ['queued','planning'].includes(realStatus) ? 'reading' : 'idle';
    if (workScene && previewStarted && activity === 'idle') {
      const previewTime = (performance.now() - previewStarted) / 1000;
      if (previewTime > 18) previewStarted = 0;
      else activity = previewTime % 9 < 2 ? 'reading' : previewTime % 9 < 7 ? 'typing' : 'checking';
    }
    workMotion?.update(delta, elapsed, activity, performance.now() - lastMotion > 2000);
    vrm.update(delta);
    environment?.update(elapsed, activity);
    controls.update();
    renderer.render(scene, camera);
  }
  animate();
}

window.addEventListener('message', event => {
  if (event.origin !== location.origin || event.source !== window.parent || event.data?.type !== 'mybot-viewer-command') return;
  if (event.data.command === 'reset') resetView?.();
  if (event.data.command === 'pause') paused = Boolean(event.data.enabled);
  if (event.data.command === 'rotate' && controls) controls.autoRotate = !reducedMotion && Boolean(event.data.enabled);
  if (event.data.command === 'work-state' && workScene) {
    workState = event.data.state || {}; environment?.setState(workState);
  }
  if (event.data.command === 'view' && workScene) {
    workView = event.data.view === 'close' ? 'close' : 'wide'; resetView?.();
  }
  if (event.data.command === 'preview-action' && workScene) previewStarted = event.data.enabled ? performance.now() : 0;
});
window.addEventListener('pagehide', () => {
  disposed = true;
  cancelAnimationFrame(frameId);
  clearTimeout(retryTimer);
  socket?.close();
  controls?.dispose();
  environment?.dispose();
  renderer?.dispose();
});
initialize().catch(error => {
  console.warn('VRM 展示不可用', error.message);
  report('error', error.message.includes('static') ? error.message : '人物加载失败，请检查模型路径或重试');
});
