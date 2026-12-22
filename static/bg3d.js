// Subtle, calm orbital particle & wireframe background powered by Three.js (zero build).
// Fails gracefully to CSS gradient if offline, WebGL unavailable, or reduced-motion preferred.

const canvas = document.getElementById("bg3d");
const prefersReducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;

const STATE_PRESETS = {
  idle: { speed: 1.0, opacity: 0.44, ringScale: 1.0, colorDark: 0x38bdf8, colorLight: 0xe11d48 },
  inspecting: { speed: 2.1, opacity: 0.62, ringScale: 1.04, colorDark: 0x60a5fa, colorLight: 0x10b981 },
  processing: { speed: 2.8, opacity: 0.72, ringScale: 1.08, colorDark: 0x38bdf8, colorLight: 0x059669 },
  ready: { speed: 0.85, opacity: 0.50, ringScale: 1.02, colorDark: 0x34d399, colorLight: 0x10b981 },
  error: { speed: 0.7, opacity: 0.40, ringScale: 0.98, colorDark: 0xf87171, colorLight: 0xdc2626 },
};

let currentState = "idle";
let currentTheme = document.documentElement.dataset.theme === "light" ? "light" : "dark";

const noopApi = {
  setState(next) {
    if (STATE_PRESETS[next]) currentState = next;
  },
  setTheme(next) {
    currentTheme = next === "light" ? "light" : "dark";
  },
};
window.CosmixScene = noopApi;

async function initScene() {
  if (!canvas || prefersReducedMotion) return;

  let THREE;
  try {
    THREE = await import("https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js");
  } catch {
    return; // Offline / CDN unreachable — keep clean CSS backdrop
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: true,
      powerPreference: "low-power",
    });
  } catch {
    return; // WebGL unavailable
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(window.innerWidth, window.innerHeight, false);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(48, window.innerWidth / window.innerHeight, 0.1, 100);
  camera.position.z = 9.5;

  const group = new THREE.Group();
  scene.add(group);

  // Orbital starfield particles
  const particleCount = 420;
  const positions = new Float32Array(particleCount * 3);
  for (let i = 0; i < particleCount; i++) {
    const r = 3.2 + Math.random() * 7.8;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
    positions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta) * 0.72;
    positions[i * 3 + 2] = (r * Math.cos(phi)) - 1.5;
  }

  // Soft circular star texture so particles are smooth dots instead of squares
  const starCanvas = document.createElement("canvas");
  starCanvas.width = 32;
  starCanvas.height = 32;
  const sCtx = starCanvas.getContext("2d");
  const grad = sCtx.createRadialGradient(16, 16, 0, 16, 16, 16);
  grad.addColorStop(0, "rgba(255,255,255,1)");
  grad.addColorStop(0.35, "rgba(255,255,255,0.75)");
  grad.addColorStop(1, "rgba(255,255,255,0)");
  sCtx.fillStyle = grad;
  sCtx.fillRect(0, 0, 32, 32);
  const starTex = new THREE.CanvasTexture(starCanvas);

  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  const pMat = new THREE.PointsMaterial({
    color: STATE_PRESETS.idle.colorDark,
    map: starTex,
    size: 0.11,
    transparent: true,
    opacity: 0.55,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const particles = new THREE.Points(pGeo, pMat);
  group.add(particles);

  // Subtle fine wireframe orbital rings
  const ringMat1 = new THREE.MeshBasicMaterial({
    color: STATE_PRESETS.idle.colorDark,
    wireframe: true,
    transparent: true,
    opacity: 0.085,
  });
  const ring1 = new THREE.Mesh(new THREE.TorusGeometry(3.7, 0.012, 8, 96), ringMat1);
  ring1.rotation.x = Math.PI * 0.36;
  ring1.rotation.y = -Math.PI * 0.14;
  group.add(ring1);

  const ringMat2 = new THREE.MeshBasicMaterial({
    color: STATE_PRESETS.idle.colorDark,
    wireframe: true,
    transparent: true,
    opacity: 0.055,
  });
  const ring2 = new THREE.Mesh(new THREE.IcosahedronGeometry(2.55, 1), ringMat2);
  ring2.position.set(0, 0.15, -0.8);
  group.add(ring2);

  // Smooth target interpolation state
  const targetColor = new THREE.Color(STATE_PRESETS.idle.colorDark);
  const currentColor = targetColor.clone();
  let speedMul = 1.0;
  let pointerX = 0;
  let pointerY = 0;

  function syncTargets() {
    const preset = STATE_PRESETS[currentState] || STATE_PRESETS.idle;
    targetColor.setHex(currentTheme === "light" ? preset.colorLight : preset.colorDark);
  }
  syncTargets();

  window.CosmixScene = {
    setState(next) {
      if (STATE_PRESETS[next]) {
        currentState = next;
        syncTargets();
      }
    },
    setTheme(next) {
      currentTheme = next === "light" ? "light" : "dark";
      syncTargets();
    },
  };

  window.addEventListener("pointermove", (ev) => {
    pointerX = (ev.clientX / window.innerWidth - 0.5) * 0.55;
    pointerY = (ev.clientY / window.innerHeight - 0.5) * 0.38;
  }, { passive: true });

  window.addEventListener("resize", () => {
    const w = window.innerWidth;
    const h = window.innerHeight;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);
  }, { passive: true });

  let rafId = null;
  let lastTime = performance.now();

  function render(now) {
    rafId = requestAnimationFrame(render);
    const dt = Math.min(0.05, (now - lastTime) / 1000);
    lastTime = now;

    const preset = STATE_PRESETS[currentState] || STATE_PRESETS.idle;
    speedMul += (preset.speed - speedMul) * 0.04;
    currentColor.lerp(targetColor, 0.045);

    const themeFactor = currentTheme === "light" ? 0.65 : 1.0;
    pMat.color.copy(currentColor);
    pMat.opacity += (preset.opacity * themeFactor - pMat.opacity) * 0.05;
    ringMat1.color.copy(currentColor);
    ringMat1.opacity = (currentTheme === "light" ? 0.065 : 0.095) * (0.85 + 0.15 * Math.sin(now * 0.0012 * speedMul));
    ringMat2.color.copy(currentColor);
    ringMat2.opacity = currentTheme === "light" ? 0.045 : 0.06;

    const s = ring1.scale.x + (preset.ringScale - ring1.scale.x) * 0.04;
    ring1.scale.setScalar(s);

    particles.rotation.y += dt * 0.032 * speedMul;
    particles.rotation.x += dt * 0.009 * speedMul;
    ring1.rotation.z += dt * 0.045 * speedMul;
    ring2.rotation.y -= dt * 0.038 * speedMul;
    ring2.rotation.x += dt * 0.018 * speedMul;

    // Gentle pointer parallax
    group.rotation.y += (pointerX - group.rotation.y) * 0.035;
    group.rotation.x += (pointerY - group.rotation.x) * 0.035;

    renderer.render(scene, camera);
  }

  function onVisibility() {
    if (document.hidden) {
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
    } else if (rafId === null) {
      lastTime = performance.now();
      rafId = requestAnimationFrame(render);
    }
  }

  document.addEventListener("visibilitychange", onVisibility);
  rafId = requestAnimationFrame(render);
}

initScene();
