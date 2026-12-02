/* A-10 Thunderbolt II — a study in one-to-one scale */
(() => {
  "use strict";

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ------------------------------------------------------------------
   * Turntable
   * 180 Cycles frames, 2 degrees apart. Frame i shows the camera at
   * azimuth BASE_AZ + 2i (counter-clockwise from the nose, seen from above).
   * ------------------------------------------------------------------ */
  const N = 180;
  const STEP = 360 / N;
  const BASE_AZ = 38;
  const AUTO_FPS = 3.2;            // frames per second while idling (about 56 s per turn)

  const canvas = document.getElementById("tt");
  const ctx = canvas.getContext("2d", { alpha: false });
  const loadBar = document.getElementById("load");
  const hint = document.getElementById("hint");
  const brgEl = document.getElementById("brg");
  const tape = document.getElementById("tape");

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const dir = (window.innerWidth * dpr > 1400) ? "1920" : "960";
  const frames = new Array(N);
  const inFlight = new Set();
  const retryAfter = new Map();
  const pad3 = (n) => String(n).padStart(3, "0");
  const wrap = (i) => ((i % N) + N) % N;
  const src = (i) => `img/tt/${dir}/f_${pad3(i)}.webp`;

  // Keep a few bearings available for fast drags, plus the frames around the current view.
  // A full turntable decoded at desktop size would otherwise consume over a gigabyte.
  const bearings = Array.from({ length: 6 }, (_, i) => i * 30);
  const nearby = [0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5];
  let centre = -1;
  let wanted = [];

  let pos = 0;                     // fractional frame index
  let vel = 0;                     // frames per second from a fling
  let dragging = false;
  let lastInteract = -Infinity;
  let heroVisible = true;
  let drawn = -1;
  let cssW = 0, cssH = 0;

  function nearestLoaded(i) {
    for (let d = 0; d < N / 2; d++) {
      const a = frames[(i + d) % N];
      if (a) return a;
      const b = frames[(i - d + N) % N];
      if (b) return b;
    }
    return null;
  }

  function resize() {
    const r = canvas.getBoundingClientRect();
    cssW = r.width; cssH = r.height;
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    drawn = -1;
    draw(true);
  }

  function draw(force) {
    const i = ((Math.round(pos) % N) + N) % N;
    const img = nearestLoaded(i);
    if (!img) return;
    if (!force && img === drawn) return;
    drawn = img;
    const W = canvas.width, H = canvas.height;
    const iw = img.naturalWidth, ih = img.naturalHeight;
    // cover the viewport, but never crop the aircraft (side-on it spans ~88% of the frame width)
    const cover = Math.max(W / iw, H / ih);
    const fit = W / (iw * 0.92);
    const s = Math.min(cover, fit);
    const dw = iw * s, dh = ih * s;
    const dx = (W - dw) / 2;
    const dy = (H - dh) / 2 - H * (W > H ? 0.07 : 0.1);
    ctx.fillStyle = "#020202";
    ctx.fillRect(0, 0, W, H);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(img, dx, dy, dw, dh);
  }

  /* heading tape: relative bearing of the viewer, clockwise from the nose */
  const PPD = 3.2;                 // pixels per degree
  const marks = { 0: "tape.nose", 90: "tape.stbd", 180: "tape.tail", 270: "tape.port" };
  function buildTape() {
    let html = "";
    for (let d = -180; d <= 540; d += 5) {
      const x = (d + 180) * PPD;
      const n = ((d % 360) + 360) % 360;
      html += `<i class="${d % 15 === 0 ? "mid" : ""}" style="left:${x}px"></i>`;
      if (d % 30 === 0) {
        const card = marks[n] && window.a10Text(marks[n]);
        html += `<b class="${card ? "card" : ""}" style="left:${x}px">${card || pad3(n)}</b>`;
      }
    }
    tape.innerHTML = html;
  }
  let lastBrg = -1;
  function updateTape(i) {
    const az = (BASE_AZ + i * STEP) % 360;
    const brg = Math.round((360 - az) % 360);
    if (brg === lastBrg) return;
    lastBrg = brg;
    brgEl.textContent = pad3(brg);
    const win = tape.parentElement.clientWidth;
    tape.style.transform = `translateX(${win / 2 - (brg + 180) * PPD}px)`;
  }

  function pump() {
    if (!heroVisible || document.hidden) return;
    for (const i of wanted) {
      if (inFlight.size >= 3) break;
      if (frames[i] || inFlight.has(i) || (retryAfter.get(i) ?? 0) > performance.now()) continue;
      inFlight.add(i);
      const im = new Image();
      im.decoding = "async";
      im.src = src(i);
      im.decode().then(() => {
        if (!wanted.includes(i)) return;
        frames[i] = im;
        if (!canvas.classList.contains("ready")) {
          canvas.classList.add("ready");
          resize();
        }
      }).catch(() => retryAfter.set(i, performance.now() + 30000)).finally(() => {
        inFlight.delete(i);
        const count = wanted.filter(k => frames[k]).length;
        if (!loadBar.classList.contains("done")) {
          loadBar.firstElementChild.style.transform = `scaleX(${count / wanted.length})`;
          if (count === wanted.length) loadBar.classList.add("done");
        }
        pump();
      });
    }
  }

  function bufferView(i) {
    if (i !== centre) {
      centre = i;
      wanted = [...new Set([...nearby.slice(0, 3).map(d => wrap(i + d)), ...bearings, ...nearby.map(d => wrap(i + d))])];
      for (let k = 0; k < N; k++) if (!wanted.includes(k)) frames[k] = undefined;
    }
    if (!inFlight.size) pump();
  }

  function interact() {
    lastInteract = performance.now();
    if (hint && !hint.classList.contains("gone")) hint.classList.add("gone");
  }

  let px = 0, pt = 0, sampleV = 0;
  canvas.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    dragging = true; vel = 0; sampleV = 0;
    px = e.clientX; pt = performance.now();
    canvas.setPointerCapture(e.pointerId);
    canvas.classList.add("drag");
    interact();
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const now = performance.now();
    const dx = e.clientX - px;
    const df = -dx * N / (cssW * 0.9);          // a 90%-width drag turns the aircraft once
    pos += df;
    const dt = Math.max(1, now - pt) / 1000;
    sampleV = sampleV * 0.6 + (df / dt) * 0.4;
    px = e.clientX; pt = now;
    interact();
  });
  const release = (e) => {
    if (!dragging) return;
    dragging = false;
    canvas.classList.remove("drag");
    if (performance.now() - pt < 90) vel = Math.max(-90, Math.min(90, sampleV));
    interact();
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") { pos += 3; vel = 0; interact(); e.preventDefault(); }
    if (e.key === "ArrowRight") { pos -= 3; vel = 0; interact(); e.preventDefault(); }
  });

  let tPrev = performance.now();
  function tick(t) {
    const dt = Math.min(0.05, (t - tPrev) / 1000);
    tPrev = t;
    if (heroVisible && !document.hidden) {
      if (!dragging) {
        if (Math.abs(vel) > 0.05) {
          pos += vel * dt;
          vel *= Math.pow(0.04, dt);               // fling decays in about a second
        } else if (!reduceMotion) {
          // ease back into the idle rotation 2.5 s after the last touch
          const idle = (t - lastInteract) / 1000 - 2.5;
          const k = Math.max(0, Math.min(1, idle / 2));
          pos += AUTO_FPS * k * k * dt;
        }
      }
      const i = wrap(Math.round(pos));
      bufferView(i);
      draw(false);
      updateTape(i);
    }
    requestAnimationFrame(tick);
  }

  if (canvas) {
    buildTape();
    document.addEventListener("a10:language", buildTape);
    updateTape(0);
    bufferView(0);
    window.addEventListener("resize", resize, { passive: true });
    new IntersectionObserver(([en]) => { heroVisible = en.isIntersecting; }, { threshold: 0 })
      .observe(canvas);
    requestAnimationFrame(tick);
  }

  /* ------------------------------------------------------------------
   * Top bar: solid once past the hero; highlight the current section
   * ------------------------------------------------------------------ */
  const bar = document.getElementById("bar");
  const paper = document.querySelector(".paper");
  const onScroll = () => {
    bar.classList.toggle("solid", window.scrollY > window.innerHeight * 0.6);
    // light top bar while the paper (drawing) section sits under it
    if (paper) {
      const r = paper.getBoundingClientRect(), y = bar.offsetHeight / 2;
      bar.classList.toggle("on-paper", r.top <= y && r.bottom > y);
    }
  };
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  const navLinks = [...document.querySelectorAll(".nav a")];
  const bySection = new Map(navLinks.map((a) => [a.getAttribute("href").slice(1), a]));
  const secObs = new IntersectionObserver((entries) => {
    for (const en of entries) {
      if (!en.isIntersecting) continue;
      navLinks.forEach((a) => a.classList.remove("on"));
      const a = bySection.get(en.target.id);
      if (a) a.classList.add("on");
    }
  }, { rootMargin: "-45% 0px -50% 0px" });
  document.querySelectorAll("main > section[id]").forEach((s) => secObs.observe(s));

  /* ------------------------------------------------------------------
   * Reveal on scroll
   * ------------------------------------------------------------------ */
  const revObs = new IntersectionObserver((entries) => {
    for (const en of entries) {
      if (en.isIntersecting) { en.target.classList.add("in"); revObs.unobserve(en.target); }
    }
  }, { threshold: 0.12, rootMargin: "0px 0px -6% 0px" });
  document.querySelectorAll("[data-reveal]").forEach((el) => revObs.observe(el));

  /* ------------------------------------------------------------------
   * General-arrangement dimensions, in model metres.
   * Each view image: px = (u - u0) * PPM + w/2,  py = h/2 - (v - v0) * PPM
   * ------------------------------------------------------------------ */
  const PPM = 100;
  const VIEWS = {
    top:   { w: 1860, h: 1860, u0: 0.1, v0: 0.0 },
    side:  { w: 1860, h: 580,  u0: 0.1, v0: 2.25 },
    front: { w: 1860, h: 580,  u0: 0.0, v0: 2.25 },
  };
  // kind: "dim" (with extension lines), "cl" (centre line), "gl" (ground line)
  const DIMS = {
    top: [
      { kind: "cl", a: [-8.7, 0], b: [8.95, 0] },
      { kind: "dim", a: [9.05, 8.765], b: [9.05, -8.765], ext: [[1.55, 8.765], [1.55, -8.765]], label: "17.53", vertical: true },
    ],
    side: [
      { kind: "gl", a: [-9.2, 0], b: [9.2, 0] },
      { kind: "dim", a: [-8.05, -0.42], b: [8.30, -0.42], ext: [[-8.05, 2.35], [8.30, 1.62]], label: "16.35" },
      { kind: "dim", a: [-8.8, 0], b: [-8.8, 4.5], ext: [[-8.2, 0], [-7.45, 4.5]], label: "4.50", vertical: true },
    ],
    front: [
      { kind: "gl", a: [-9.2, 0], b: [9.2, 0] },
      { kind: "cl", a: [0, -0.62], b: [0, 4.95] },
      { kind: "dim", a: [-2.6, -0.42], b: [2.6, -0.42], ext: [[-2.6, -0.06], [2.6, -0.06]], label: "5.20" },
    ],
  };
  const SVGNS = "http://www.w3.org/2000/svg";
  function buildDims() {
    document.querySelectorAll(".view[data-view]").forEach((fig) => {
      const name = fig.dataset.view, V = VIEWS[name], list = DIMS[name];
      if (!V || !list) return;
      const box = fig.querySelector(".view-box");
      const P = ([u, v]) => [(u - V.u0) * PPM + V.w / 2, V.h / 2 - (v - V.v0) * PPM];
      const svg = document.createElementNS(SVGNS, "svg");
      svg.setAttribute("viewBox", `0 0 ${V.w} ${V.h}`);
      svg.setAttribute("preserveAspectRatio", "none");
      svg.setAttribute("aria-hidden", "true");
      svg.classList.add("dim");
      const line = (a, b, cls) => {
        const l = document.createElementNS(SVGNS, "line");
        l.setAttribute("x1", a[0]); l.setAttribute("y1", a[1]);
        l.setAttribute("x2", b[0]); l.setAttribute("y2", b[1]);
        if (cls) l.setAttribute("class", cls);
        svg.appendChild(l);
      };
      for (const d of list) {
        const A = P(d.a), B = P(d.b);
        if (d.kind === "cl") { line(A, B, "cl"); continue; }
        if (d.kind === "gl") { line(A, B, "gl"); continue; }
        // extension lines: from just off the object to just past the dimension line
        d.ext.forEach((e, k) => {
          const E = P(e), T = k === 0 ? A : B;
          const vx = T[0] - E[0], vy = T[1] - E[1], L = Math.hypot(vx, vy) || 1;
          const g = 8, over = 14;
          line([E[0] + vx / L * g, E[1] + vy / L * g], [T[0] + vx / L * over, T[1] + vy / L * over], "ext");
        });
        line(A, B);
        // oblique architectural ticks at both ends
        const t = 11;
        for (const Q of [A, B]) line([Q[0] - t, Q[1] + t], [Q[0] + t, Q[1] - t]);
        const lab = document.createElement("span");
        lab.className = "dim-label" + (d.vertical ? " v" : "");
        lab.textContent = d.label;
        lab.style.left = `${((A[0] + B[0]) / 2 / V.w) * 100}%`;
        lab.style.top = `${((A[1] + B[1]) / 2 / V.h) * 100}%`;
        box.appendChild(lab);
      }
      box.appendChild(svg);
    });
  }
  buildDims();

  /* The full-resolution image and its drawing annotations share one transform. */
  const lb = document.getElementById("lb");
  const stage = document.getElementById("lb-stage");
  const sheet = document.getElementById("lb-sheet");
  const lbImg = document.getElementById("lb-img");
  const lbCap = document.getElementById("lb-cap");
  const items = Array.from(document.querySelectorAll("[data-lb]"));
  const points = new Map();
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  let current = 0;
  let scale = 1, offsetX = 0, offsetY = 0;

  function positionSheet() {
    const limitX = Math.max(0, (sheet.offsetWidth * scale - stage.clientWidth) / 2);
    const limitY = Math.max(0, (sheet.offsetHeight * scale - stage.clientHeight) / 2);
    offsetX = clamp(offsetX, -limitX, limitX);
    offsetY = clamp(offsetY, -limitY, limitY);
    sheet.style.transform = `translate(calc(-50% + ${offsetX}px), calc(-50% + ${offsetY}px)) scale(${scale})`;
    sheet.dataset.scale = String(scale);
    stage.classList.toggle("zoomed", scale > 1);
    document.getElementById("lb-minus").disabled = scale <= 1;
    document.getElementById("lb-plus").disabled = scale >= 6;
  }

  function fitImage() {
    const width = lbImg.naturalWidth, height = lbImg.naturalHeight;
    if (width && height) {
      const ratio = Math.min(stage.clientWidth / width, stage.clientHeight / height, 1);
      sheet.style.width = `${width * ratio}px`;
      sheet.style.height = `${height * ratio}px`;
    }
    scale = 1;
    offsetX = offsetY = 0;
    positionSheet();
  }

  function zoomAt(nextScale, fromX = 0, fromY = 0, toX = fromX, toY = fromY) {
    const previous = scale;
    scale = clamp(nextScale, 1, 6);
    offsetX = toX - (fromX - offsetX) * scale / previous;
    offsetY = toY - (fromY - offsetY) * scale / previous;
    positionSheet();
  }

  function stagePoint(event) {
    const rect = stage.getBoundingClientRect();
    return { x: event.clientX - rect.left - rect.width / 2, y: event.clientY - rect.top - rect.height / 2 };
  }

  function gesture() {
    const [a, b] = points.values();
    if (!b) return { ...a, distance: 0 };
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, distance: Math.hypot(b.x - a.x, b.y - a.y) };
  }

  function caption() {
    const item = items[current];
    const original = item.closest("figure").querySelector("figcaption");
    const title = original.querySelector("b");
    const description = original.querySelector("span[data-i18n$='Body']");
    lbCap.replaceChildren(title.cloneNode(true));
    if (description) lbCap.append(document.createTextNode(" " + description.textContent));
    lbImg.alt = item.querySelector("img").alt;
  }

  function show(index) {
    current = (index + items.length) % items.length;
    const item = items[current];
    const drawing = item.closest(".view");
    points.clear();
    stage.classList.remove("dragging");
    sheet.querySelectorAll(".dim, .dim-label").forEach(el => el.remove());
    if (drawing) {
      for (const overlay of item.querySelectorAll(".dim, .dim-label")) sheet.append(overlay.cloneNode(true));
    }
    stage.classList.toggle("drawing", Boolean(drawing));
    lbImg.src = item.href;
    caption();
    fitImage();
  }

  items.forEach((item, index) => item.addEventListener("click", event => {
    if (!lb.showModal || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    lb.showModal();
    show(index);
  }));
  lbImg.addEventListener("load", fitImage);
  new ResizeObserver(() => { if (lb.open) fitImage(); }).observe(stage);
  document.addEventListener("a10:language", () => { if (lb.open) caption(); });
  document.getElementById("lb-prev").addEventListener("click", () => show(current - 1));
  document.getElementById("lb-next").addEventListener("click", () => show(current + 1));
  document.getElementById("lb-close").addEventListener("click", () => lb.close());
  document.getElementById("lb-fit").addEventListener("click", fitImage);
  document.getElementById("lb-plus").addEventListener("click", () => zoomAt(scale * 1.5));
  document.getElementById("lb-minus").addEventListener("click", () => zoomAt(scale / 1.5));
  lb.addEventListener("close", () => { points.clear(); });
  lb.addEventListener("click", e => { if (e.target === lb) lb.close(); });
  lb.addEventListener("keydown", e => {
    if (e.key === "ArrowLeft") show(current - 1);
    else if (e.key === "ArrowRight") show(current + 1);
    else if (e.key === "+" || e.key === "=") zoomAt(scale * 1.5);
    else if (e.key === "-") zoomAt(scale / 1.5);
    else if (e.key === "0") fitImage();
    else return;
    e.preventDefault();
  });
  stage.addEventListener("wheel", e => {
    e.preventDefault();
    const point = stagePoint(e);
    const delta = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? stage.clientHeight : 1);
    zoomAt(scale * Math.exp(-clamp(delta, -600, 600) * 0.002), point.x, point.y);
  }, { passive: false });
  stage.addEventListener("pointerdown", e => {
    if (e.button !== 0 || points.size >= 2) return;
    stage.setPointerCapture(e.pointerId);
    points.set(e.pointerId, stagePoint(e));
    stage.classList.add("dragging");
  });
  stage.addEventListener("pointermove", e => {
    if (!points.has(e.pointerId)) return;
    const before = gesture();
    points.set(e.pointerId, stagePoint(e));
    const after = gesture();
    const factor = before.distance > 0 && after.distance > 0 ? after.distance / before.distance : 1;
    zoomAt(scale * factor, before.x, before.y, after.x, after.y);
  });
  function releasePoint(e) {
    points.delete(e.pointerId);
    if (points.size === 0) stage.classList.remove("dragging");
  }
  stage.addEventListener("lostpointercapture", releasePoint);
  stage.addEventListener("pointercancel", releasePoint);
  stage.addEventListener("pointerup", releasePoint);
  document.documentElement.classList.remove("no-js");
})();
