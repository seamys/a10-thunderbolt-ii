// Interactive exhibit. Node names and pivots come from blender/a10_export.py.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const app = document.getElementById('viewer-app');
const text = {
  view: ['View', '视角'], engine: ['Engines', '发动机'], stores: ['Stores', '挂载'],
  markers: ['Part labels', '部件标注'], part: ['Select a part', '选择部件'], rotate: ['Auto-orbit', '自动环绕'],
  full: ['Full screen', '全屏'], exit: ['Exit full screen', '退出全屏'], reset: ['Reset', '复位'],
  off: ['Off', '关闭'], idle: ['Idle', '怠速'], max: ['Max', '最大'],
  readings: ['Illustrative engine readings', '发动机示意读数'], thrust: ['Thrust / engine', '单台推力'],
  loading: ['Loading 3D model…', '正在加载三维模型…'], close: ['Close label', '关闭标注'],
  canvas: ['Orbit the aircraft model', '环绕查看飞机模型'],
  hint: ['Drag to orbit · scroll to zoom · right-drag to pan', '拖动旋转 · 滚轮缩放 · 右键拖动平移'],
  touch: ['One finger to orbit · two to pan and zoom', '单指旋转 · 双指平移和缩放'],
  keyboard: ['Arrow keys orbit, Shift and arrows pan, plus and minus zoom.', '方向键旋转，Shift 加方向键平移，加减键缩放。']
};
const center = [0, 1.9, 0];
// Camera offsets are relative to each preset's target. Looking from +X faces the nose.
const views = {
  quarter: { label: ['Front three-quarter', '前侧视角'], offset: [21, 7.5, -17] },
  front: { label: ['Front', '正面'], offset: [25, 0.8, 0] },
  side: { label: ['Side', '侧面'], offset: [0, 1, -25] },
  top: { label: ['Top', '俯视'], offset: [0, 28, -0.001] },
  below: { label: ['Below', '仰视'], offset: [0, -28, -0.001] },
  rear: { label: ['Rear', '后方'], offset: [-25, 2.4, 0] },
  cockpit: { label: ['Cockpit', '座舱特写'], target: [4.87, 3.33, 0], offset: [3.5, 1.5, -3.1] },
  nose: { label: ['Gun fairing', '机炮整流罩'], target: [7.7, 1.8, -0.18], offset: [2.8, 0.55, -1.8] }
};
const parts = [
  { at: [8.3, 1.73, -0.20], label: ['Nose fairing', '机鼻整流罩'], note: ['The dark muzzle projects beyond the rounded grey nose.', '深色炮口伸出圆弧形的灰色机鼻。'] },
  { at: [4.87, 3.65, 0], label: ['Canopy', '座舱盖'], note: ['The curved canopy and its framing stand above the forward fuselage.', '弧形透明座舱盖与窗框高出前机身。'] },
  { at: [-1.59, 3.17, -1.45], label: ['Fan face', '风扇正面'], note: ['The spinner sits at the centre of the exposed fan. Change the engine state to see the fan turn.', '整流锥位于风扇中央。切换发动机状态可观察风扇转动。'] },
  { at: [-6.45, 4.2, -2.85], label: ['Twin fins', '双垂尾'], note: ['Two tall fins frame the tailplane behind the engine nacelles.', '两片高耸的垂尾分列平尾两侧，位于发动机短舱后方。'] },
  { at: [-0.13, 0.5, -2.65], label: ['Main wheel', '主轮'], note: ['A pale hub sits inside the dark tyre beneath the wing fairing.', '翼下整流罩下方，浅色轮毂与深色轮胎形成对比。'] },
  { at: [-1.45, 2.55, -7.0], label: ['Outer wing', '外翼段'], note: ['The split aileron follows the trailing edge of the outer wing.', '外翼段的后缘布置了开裂式减速副翼。'] },
  { at: [0.8, 1.7, -6.03], store: true, label: ['ALQ-184 pod', 'ALQ-184 吊舱'], note: ['Dark end caps break up the long grey outline.', '深色端罩衬出灰色舱体的细长轮廓。'] },
  { at: [0.9, 1.58, -4.84], store: true, label: ['LAU-131 pod', 'LAU-131 吊舱'], note: ['A rounded pale nose caps a short cylinder.', '浅色圆头与短圆柱形舱体相连。'] },
  { at: [1.18, 1.22, -3.66], store: true, label: ['Port Maverick model', '左侧“小牛”模型'], note: ['The pale body carries a dark glass dome.', '浅色弹体前端设有深色玻璃罩。'] },
  { at: [1.12, 1.33, -1.70], store: true, label: ['Paveway II model', '“宝石路 II”模型'], note: ['Small forward fins and larger aft surfaces mark the olive silhouette.', '橄榄色轮廓的前部是小翼，后部翼面较大。'] },
  { at: [0.9, 1.3, 1.70], store: true, label: ['GBU-38 model', 'GBU-38 模型'], note: ['The grey tail contrasts with the olive body.', '灰色尾部与橄榄色弹身形成对比。'] },
  { at: [1.18, 1.22, 3.66], store: true, label: ['Starboard Maverick model', '右侧“小牛”模型'], note: ['This second model repeats the dark dome and pale fins on the opposite wing.', '另一侧机翼下的同型外观模型也有深色头罩和浅色翼面。'] },
  { at: [0.85, 1.5, 4.84], store: true, label: ['Sniper pod', '“狙击手”吊舱'], note: ['A glossy window band wraps around the front of the pod.', '光亮的深色观察窗环绕吊舱前部。'] },
  { at: [1.1, 1.55, 6.12], store: true, label: ['Sidewinder pair', '“响尾蛇”双联模型'], note: ['Two slim, pale shapes hang side by side.', '两具细长的浅色模型并排悬挂。'] }
];
const lang = pair => pair[document.documentElement.lang.startsWith('zh') ? 1 : 0];
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const fallback = app.querySelector('.inspect-fallback');
app.insertAdjacentHTML('beforeend', `
  <div class="v-stage">
    <canvas class="v-canvas" tabindex="0" aria-describedby="v-guide"></canvas>
    <div class="v-pins"></div>
    <select id="v-part" hidden></select>
    <div class="v-loading" role="status"><span data-v="loading"></span><progress max="1"></progress></div>
    <aside id="v-note" hidden><button type="button" class="v-close">×</button><b></b><p></p></aside>
  </div>
  <div class="v-toolbar">
    <label><span data-v="view"></span><select id="v-preset"></select></label>
    <label><span data-v="engine"></span><select id="v-engine"></select></label>
    <div class="v-buttons">${['stores','markers','rotate','full','reset'].map(k => `<button type="button" id="v-${k}" data-v="${k}"></button>`).join('')}</div>
  </div>
  <div class="v-strip"><p id="v-guide"><span class="v-hint"></span> <span class="v-key-hint" data-v="keyboard"></span></p>
    <div class="v-gauges"><span data-v="readings"></span>
      <b>N1 <output id="v-n1">0%</output></b><b>N2 <output id="v-n2">0%</output></b>
      <b><span data-v="thrust"></span> <output id="v-thrust">0.0 kN</output></b>
    </div>
  </div>`);
const $ = selector => app.querySelector(selector);
const stage = $('.v-stage'), canvas = $('.v-canvas'), pins = $('.v-pins'), note = $('#v-note');
const preset = $('#v-preset'), engine = $('#v-engine'), progress = $('progress');
const partSelect = $('#v-part');
partSelect.add(new Option('', ''));
parts.forEach((part, i) => partSelect.add(new Option('', String(i))));
for (const key of Object.keys(views)) preset.add(new Option('', key));
for (const key of ['off','idle','max']) engine.add(new Option('', key));
const states = { stores: true, markers: false, rotate: false };
const markerButtons = parts.map((part, i) => {
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'v-marker'; b.textContent = String(i + 1).padStart(2, '0');
  b.hidden = true; b.setAttribute('aria-controls', 'v-note'); pins.append(b);
  b.addEventListener('click', () => { activePart = i; updateNote(); });
  return b;
});
let activePart = null;
function updateNote() {
  note.hidden = activePart === null;
  partSelect.value = activePart === null ? '' : String(activePart);
  markerButtons.forEach((b, i) => b.setAttribute('aria-expanded', String(i === activePart)));
  if (activePart !== null) {
    const part = parts[activePart];
    note.querySelector('b').textContent = lang(part.label);
    note.querySelector('p').textContent = lang(part.note);
  }
}
partSelect.addEventListener('change', () => {
  activePart = partSelect.value === '' ? null : Number(partSelect.value);
  updateNote();
});
$('.v-close').addEventListener('click', () => {
  const button = markerButtons[activePart];
  activePart = null; updateNote();
  (button && !button.hidden ? button : partSelect).focus();
});
function translate() {
  app.querySelectorAll('[data-v]').forEach(el => { el.textContent = lang(text[el.dataset.v]); });
  for (const opt of preset.options) opt.textContent = lang(views[opt.value].label);
  for (const opt of engine.options) opt.textContent = lang(text[opt.value]);
  partSelect.setAttribute('aria-label',lang(text.part));
  partSelect.options[0].textContent = lang(text.part);
  parts.forEach((part, i) => { partSelect.options[i + 1].textContent = lang(part.label); });
  $('#v-full').textContent = lang(document.fullscreenElement === app ? text.exit : text.full);
  $('.v-close').setAttribute('aria-label',lang(text.close));
  $('.v-hint').textContent = lang(text[matchMedia('(pointer: coarse)').matches ? 'touch' : 'hint']);
  canvas.setAttribute('aria-label',lang(text.canvas));
  progress.setAttribute('aria-label',lang(text.loading));
  markerButtons.forEach((b, i) => { b.title = lang(parts[i].label); b.setAttribute('aria-label',b.title); });
  updateNote();
}
document.addEventListener('a10:language', translate);
document.addEventListener('fullscreenchange', translate);
translate();

const camera = new THREE.PerspectiveCamera(39, 1, 0.075, 150);
const scene = new THREE.Scene();
let renderer, controls, ground, stores, blur, rotors = [];
let visible = false, frame = 0, previous = 0, fanSpeed = 0, dirty = true;
let state = 'waiting';
function setState(next) {
  state = app.dataset.state = next;
  fallback.hidden = next !== 'error';
}
function schedule() {
  dirty = true;
  if (visible && !document.hidden && state === 'ready' && !frame) frame = requestAnimationFrame(animate);
}
function selectView() {
  const v = views[preset.value];
  controls.enableDamping = false;
  controls.update(0);  // Flush any residual drag before positioning the new camera.
  controls.target.fromArray(v.target || center);
  const framing = Math.max(1, 1.06 / camera.aspect);
  camera.position.fromArray(v.offset).multiplyScalar(framing).add(controls.target);
  controls.update(0);
  controls.enableDamping = !reduced.matches;
  schedule();
}
function resize() {
  if (!renderer) return;
  const w = stage.clientWidth, h = stage.clientHeight;
  if (!w || !h) return;
  camera.aspect = w / h; camera.updateProjectionMatrix();
  renderer.setSize(w, h, false);
  schedule();
}
function updateToggles() {
  for (const [k, enabled] of Object.entries(states)) $('#v-' + k).setAttribute('aria-pressed', String(enabled));
  if (controls) controls.autoRotate = states.rotate;
  if (stores) stores.visible = states.stores;
  partSelect.hidden = !states.markers;
  parts.forEach((part, i) => {
    partSelect.options[i + 1].disabled = partSelect.options[i + 1].hidden = !!part.store && !states.stores;
  });
  if (!states.markers || (activePart !== null && parts[activePart].store && !states.stores)) {
    activePart = null; updateNote();
  }
  schedule();
}
for (const key of Object.keys(states)) {
  $('#v-' + key).addEventListener('click', () => { states[key] = !states[key]; updateToggles(); });
}
updateToggles();
preset.addEventListener('change', selectView);
engine.addEventListener('change', schedule);
$('#v-reset').addEventListener('click', () => {
  preset.value = 'quarter'; engine.value = 'off'; fanSpeed = 0;
  states.rotate = states.markers = false; states.stores = true;
  updateToggles(); selectView();
});
if (!document.fullscreenEnabled) $('#v-full').hidden = true;
$('#v-full').addEventListener('click', async () => {
  try {
    if (document.fullscreenElement === app) await document.exitFullscreen();
    else await app.requestFullscreen();
  } catch { /* Some embedded browsers disallow fullscreen. */ }
});
canvas.addEventListener('keydown', event => {
  if (!controls) return;
  const actions = {
    ArrowLeft: () => event.shiftKey ? controls.pan(-25,0) : controls.rotateLeft(0.12),
    ArrowRight: () => event.shiftKey ? controls.pan(25,0) : controls.rotateLeft(-0.12),
    ArrowUp: () => event.shiftKey ? controls.pan(0,-25) : controls.rotateUp(0.12),
    ArrowDown: () => event.shiftKey ? controls.pan(0,25) : controls.rotateUp(-0.12),
    '+': () => controls.dollyIn(0.9), '=': () => controls.dollyIn(0.9), '-': () => controls.dollyOut(0.9)
  };
  if (actions[event.key]) { event.preventDefault(); actions[event.key](); schedule(); }
});
reduced.addEventListener('change', () => {
  if (controls) controls.enableDamping = !reduced.matches;
  if (reduced.matches) { states.rotate = false; updateToggles(); }
  schedule();
});

const point = new THREE.Vector3();
function positionPins() {
  const w = stage.clientWidth, h = stage.clientHeight;
  markerButtons.forEach((b, i) => {
    const part = parts[i];
    point.fromArray(part.at).project(camera);
    b.hidden = !states.markers || (part.store && !states.stores) ||
      Math.abs(point.x) > 0.96 || Math.abs(point.y) > 0.93 || Math.abs(point.z) > 1;
    if (!b.hidden) {
      b.style.left = ((point.x + 1) * w / 2) + 'px';
      b.style.top = ((1 - point.y) * h / 2) + 'px';
    }
  });
}
const targetSpeeds = { off: 0, idle: 0.35, max: 1 };
const readouts = ['#v-n1', '#v-n2', '#v-thrust'].map(s => $(s));
function animate(now) {
  frame = 0;
  if (!visible || document.hidden || state !== 'ready') { previous = 0; return; }
  const dt = previous ? Math.min((now - previous) / 1000, 0.1) : 1 / 60;
  previous = now;
  const target = targetSpeeds[engine.value];
  const before = fanSpeed;
  fanSpeed += (target - fanSpeed) * (reduced.matches ? 1 : 1 - Math.exp(-dt * 1.3));
  if (Math.abs(target - fanSpeed) < 0.001) fanSpeed = target;
  const spinning = fanSpeed > 0 && !reduced.matches;
  if (spinning) for (const rotor of rotors) rotor.rotation.x += 2 * Math.PI * 8 * fanSpeed * dt;
  if (before !== fanSpeed || dirty) {
    blur.opacity = 0.24 * fanSpeed;
    const values = [Math.round(fanSpeed * 100) + '%', Math.round(Math.sqrt(fanSpeed) * 100) + '%', (40.3 * fanSpeed * fanSpeed).toFixed(1) + ' kN'];
    readouts.forEach((o, i) => { if (o.value !== values[i]) o.value = values[i]; });
  }
  const moved = controls.update(dt);
  if (moved || dirty || spinning || before !== fanSpeed) {
    ground.visible = camera.position.y >= 0;
    renderer.render(scene,camera);
    if (states.markers || dirty) positionPins();
  }
  dirty = false;
  if (moved || spinning || target !== fanSpeed || states.rotate) {
    if (!frame) frame = requestAnimationFrame(animate);
  } else previous = 0;
}
function prepareModel(model) {
  stores = model.getObjectByName('Stores');
  rotors = ['Rotor_L','Rotor_R'].map(name => model.getObjectByName(name));
  if (!stores || rotors.some(r => !r)) throw Error('Incomplete exhibit model');
  model.traverse(obj => {
    if (obj.isMesh) { obj.castShadow = true; obj.receiveShadow = true; }
  });
  model.getObjectByName('Markings')?.traverse(obj => {
    if (!obj.isMesh) return;
    obj.material = obj.material.clone();
    obj.material.polygonOffset = true;
    obj.material.polygonOffsetFactor = -1; obj.material.polygonOffsetUnits = -1;
    obj.castShadow = false;
  });
  // A thin, tinted surface keeps the small cockpit legible with one rendering pass.
  const canopy = model.getObjectByName('Canopy');
  canopy.material.transmission = 0; canopy.material.transparent = true;
  canopy.material.opacity = 0.28; canopy.material.depthWrite = false; canopy.castShadow = false;
  blur = new THREE.MeshBasicMaterial({ color: 0x9da6ac, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide });
  const disc = new THREE.RingGeometry(0.16, 0.595, 72);
  for (const rotor of rotors) {
    const film = new THREE.Mesh(disc,blur);
    film.rotation.y = Math.PI / 2; film.position.x = -0.015;
    rotor.add(film);
  }
  scene.add(model);
}
function addStudio() {
  const room = new RoomEnvironment(), pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(room,0.04).texture;
  room.dispose(); pmrem.dispose();
  scene.environmentIntensity = 0.8;
  const key = new THREE.DirectionalLight(0xfff2e1, 3.0);
  key.position.set(8, 16, -7); key.castShadow = true;
  Object.assign(key.shadow.camera, { left: -13, right: 13, top: 13, bottom: -13, near: 0.5, far: 45 });
  key.shadow.mapSize.set(2048,2048); key.shadow.normalBias = 0.015; key.shadow.bias = -0.00015;
  scene.add(key);
  ground = new THREE.Mesh(new THREE.PlaneGeometry(150,150),new THREE.ShadowMaterial({ opacity: 0.36 }));
  ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);
}
async function loadModel() {
  setState('loading');
  const draco = new DRACOLoader();
  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' });
    renderer.setPixelRatio(Math.min(devicePixelRatio,2));
    renderer.setClearColor(0x000000,0);
    renderer.toneMapping = THREE.AgXToneMapping;
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;
    controls = new OrbitControls(camera,canvas);
    controls.minPolarAngle = 0; controls.maxPolarAngle = Math.PI;
    controls.minDistance = 2.5; controls.maxDistance = 60; controls.zoomToCursor = true;
    controls.enablePan = true; controls.autoRotateSpeed = 0.85; controls.dampingFactor = 0.12;
    controls.addEventListener('change',schedule);
    addStudio(); resize(); selectView();
    draco.setDecoderPath(new URL('./vendor/three/examples/jsm/libs/draco/gltf/', import.meta.url).href);
    const loader = new GLTFLoader().setDRACOLoader(draco);
    const data = await loader.loadAsync(new URL('./model/a10.glb', import.meta.url).href, event => {
      if (event.lengthComputable && event.total) progress.value = event.loaded / event.total;
    });
    prepareModel(data.scene);
    setState('ready'); updateToggles(); schedule();
  } catch (error) {
    console.error('3D viewer:',error);
    controls?.dispose(); renderer?.dispose();
    setState('error');
  } finally { draco.dispose(); }
}
setState('waiting');
new ResizeObserver(resize).observe(stage);
new IntersectionObserver(([entry]) => {
  visible = entry.isIntersecting;
  if (visible && state === 'waiting') loadModel();
  else if (visible) schedule();
  if (!visible) previous = 0;
}).observe(app);
document.addEventListener('visibilitychange', () => {
  previous = 0;
  if (!document.hidden) schedule();
});
