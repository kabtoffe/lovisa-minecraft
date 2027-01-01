"use strict";
const $ = (id) => document.getElementById(id);
const H = window.Heading;

// ---------- sensors ----------
let position = null;      // {lat, lon, acc, alt, at}
let orientation = null;   // latest usable sample
let iosOffset = null;     // {value, at, accuracy}
let androidSeen = false;
let stream = null, watchId = null, started = false;
let positionError = null;   // GeolocationPositionError code of the last failed attempt

function screenAngle() {
  if (screen.orientation && typeof screen.orientation.angle === "number") return screen.orientation.angle;
  return typeof window.orientation === "number" ? window.orientation : 0;
}

function onOrientation(e) {
  if (e.alpha === null || e.beta === null || e.gamma === null) return;
  const now = Date.now();
  const raw = { alpha: e.alpha, beta: e.beta, gamma: e.gamma };
  const compass = e.webkitCompassHeading;
  if (typeof compass === "number") {                       // iOS
    const accuracy = e.webkitCompassAccuracy;
    const usable = compass >= 0 && !(accuracy < 0);
    if (usable && H.iosCalibratable(e.beta, e.gamma)) {
      const target = H.iosOffset(compass, e.alpha);
      const value = iosOffset ? H.blendAngle(iosOffset.value, target, 0.1) : target;
      iosOffset = { value, at: now, accuracy: accuracy >= 0 ? accuracy : null };
    }
    raw.compass = compass >= 0 ? compass : null;
    if (iosOffset) {
      const cam = H.cameraHeading(e.alpha + iosOffset.value, e.beta, e.gamma);
      const acc = iosOffset.accuracy;
      orientation = { ...cam, source: "ios-calibrated", accuracy: acc,
        trust: acc !== null && acc <= 25 ? "good" : "low", raw, offset: iosOffset.value, offsetAt: iosOffset.at, at: now };
    } else {
      const cam = H.cameraHeading(e.alpha, e.beta, e.gamma);   // only the pitch is meaningful here
      orientation = { pitch: cam.pitch, heading: cam.heading === null || !usable ? null : compass,
        source: "ios-compass-raw", accuracy: accuracy >= 0 ? accuracy : null, trust: "low", raw, at: now };
    }
  } else if (e.type === "deviceorientationabsolute" || e.absolute === true) {
    androidSeen = true;
    orientation = { ...H.cameraHeading(e.alpha, e.beta, e.gamma), source: "android-absolute", accuracy: null,
      trust: "good", raw, at: now };
  }
}

function resetSensors() {
  // iOS may pick a new alpha zero after the page was in the background, and old readings are stale.
  orientation = null;
  iosOffset = null;
}

function startPosition() {
  if (watchId !== null || !navigator.geolocation) return;
  watchId = navigator.geolocation.watchPosition(
    (p) => {
      position = { lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy,
        alt: p.coords.altitude, at: p.timestamp };
      positionError = null;
      if ($("hint").textContent.startsWith("Position")) $("hint").textContent = "";
    },
    (err) => {
      // A refused watch never recovers, so drop it and let the next tap ask again.
      navigator.geolocation.clearWatch(watchId);
      watchId = null;
      positionError = err.code;
      $("hint").textContent = err.code === 1
        ? "Position blocked. Check iPhone Settings > Privacy & Security > Location Services (on, and Safari Websites " +
          "set to While Using), then tap the Position line to retry."
        : "Position unavailable (" + err.message + "). Tap the Position line to retry.";
    },
    { enableHighAccuracy: true, maximumAge: 0, timeout: 30000 });
}

function listenOrientation() {
  window.addEventListener("deviceorientationabsolute", onOrientation);
  window.addEventListener("deviceorientation", onOrientation);
}

function startSensors() {
  listenOrientation();
  startPosition();
}

async function startCamera() {
  if (stream && stream.getVideoTracks()[0].readyState === "live") return;
  const video = $("video");
  stream = await navigator.mediaDevices.getUserMedia({ audio: false,
    video: { facingMode: { ideal: "environment" }, width: { ideal: 4032 }, height: { ideal: 3024 } } });
  video.srcObject = stream;
  await video.play();
}

$("start").addEventListener("click", async () => {
  // iOS only grants this from a tap, so it must be the first thing here.
  let permission = Promise.resolve("granted");
  if (window.DeviceOrientationEvent && typeof DeviceOrientationEvent.requestPermission === "function") {
    permission = DeviceOrientationEvent.requestPermission().catch(() => "denied");
  }
  started = true;
  listenOrientation();
  if ((await permission) !== "granted") {
    // Some browsers report "denied" and still deliver events, so only complain if none arrive.
    setTimeout(() => {
      if (!orientation) $("hint").textContent =
        "No compass: permission denied. Reload the page (or clear website data) to be asked again.";
    }, 3000);
  }
  try {
    await startCamera();
    $("start").hidden = true;
    $("shoot").hidden = false;
  } catch (err) {
    $("hint").textContent = "No camera (" + err.name + "). Use the phone camera button below.";
  }
  startPosition();
});

$("r-position").addEventListener("click", () => { if (!position) startPosition(); });

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") {
    resetSensors();
    if (stream) stream.getTracks().forEach((t) => t.stop());
    stream = null;
  } else {
    if (started) startCamera().catch(() => { $("start").hidden = false; $("shoot").hidden = true; });
    uploadQueue();
  }
});

function renderReadout() {
  const h = $("r-heading"), p = $("r-position");
  if (!orientation) {
    h.textContent = started ? "Compass: waiting…" : "Compass: off";
    h.className = "warn";
  } else if (orientation.heading === null) {
    h.textContent = "Compass: point the camera towards the horizon";
    h.className = "warn";
  } else {
    const acc = orientation.accuracy === null ? "" : ` ±${Math.round(orientation.accuracy)}°`;
    const flat = orientation.source === "ios-compass-raw" ? " – tilt the phone flat once to calibrate" : "";
    h.textContent = `Camera faces ${Math.round(orientation.heading) % 360}° ${cardinal(orientation.heading)}${acc}${flat}`;
    h.className = orientation.trust === "good" ? "" : "warn";
  }
  if (!position) {
    p.textContent = positionError ? "Position: failed – tap to retry" : started ? "Position: waiting…" : "Position: off";
    p.className = "warn";
  } else {
    const age = Math.max(0, (Date.now() - position.at) / 1000);
    p.textContent = `${position.lat.toFixed(5)}, ${position.lon.toFixed(5)} ±${Math.round(position.acc)} m` +
      (age > 15 ? ` (${Math.round(age)} s old)` : "");
    p.className = position.acc > 20 || age > 15 ? "warn" : "";
  }
}
const cardinal = (deg) => ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(deg / 45) % 8];
setInterval(renderReadout, 250);

// Everything known at this instant; called synchronously when the shot is taken.
function snapshot(method) {
  const now = Date.now();
  const o = orientation;
  const meta = { time: new Date(now).toISOString(), capture_method: method, screen_angle: screenAngle() };
  if (position) {
    Object.assign(meta, { lat: position.lat, lon: position.lon, accuracy_m: position.acc, altitude_m: position.alt,
      position_age_s: Math.max(0, (now - position.at) / 1000) });
  }
  if (o) {
    Object.assign(meta, { heading: o.heading, heading_source: o.source, heading_accuracy_deg: o.accuracy,
      heading_trust: method === "file" ? "low" : o.trust, pitch_deg: o.pitch,
      orientation_raw: { ...o.raw, offset: o.offset ?? null,
        offset_age_s: o.offsetAt ? (now - o.offsetAt) / 1000 : null, age_s: (now - o.at) / 1000 } });
  }
  return meta;
}

// ---------- queue (IndexedDB, so a shot survives reloads and bad signal) ----------
const memory = new Map();
let dbPromise = null;
function db() {
  dbPromise ||= new Promise((resolve, reject) => {
    const req = indexedDB.open("survey", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("shots", { keyPath: "client_id" });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return dbPromise;
}
async function tx(mode, run) {
  const database = await db();
  return new Promise((resolve, reject) => {
    const t = database.transaction("shots", mode);
    const req = run(t.objectStore("shots"));
    t.oncomplete = () => resolve(req.result);
    t.onerror = t.onabort = () => reject(t.error);
  });
}
async function putShot(shot) {
  try {
    await tx("readwrite", (s) => s.put(shot));
    memory.delete(shot.client_id);
  } catch (err) {
    memory.set(shot.client_id, shot);
    $("hint").textContent = "Could not save on the phone: keep this page open until the photo is uploaded.";
  }
}
async function allShots() {
  let stored = [];
  try { stored = await tx("readonly", (s) => s.getAll()); } catch (err) { /* memory only */ }
  const byId = new Map(stored.map((s) => [s.client_id, s]));
  memory.forEach((v, k) => byId.set(k, v));
  return [...byId.values()].sort((a, b) => a.meta.time.localeCompare(b.meta.time));
}
async function removeShot(id) {
  memory.delete(id);
  try { await tx("readwrite", (s) => s.delete(id)); } catch (err) { /* was memory only */ }
}

const newId = () => crypto.randomUUID ? crypto.randomUUID() : Date.now() + "-" + Math.random().toString(16).slice(2);

// Store a new shot. It starts as a draft so a note can be added; earlier drafts get sent.
async function addShot(blob, meta) {
  for (const old of await allShots()) {
    if (old.state === "draft") { old.state = "queued"; await putShot(old); }
  }
  // ArrayBuffer rather than Blob: Safari has lost Blobs in IndexedDB.
  await putShot({ client_id: newId(), meta, data: await blob.arrayBuffer(), state: "draft", error: "" });
  await renderPending();
  $("pending-section").scrollIntoView({ behavior: "smooth" });
  uploadQueue();
}

const toJpeg = (canvas) => new Promise((resolve, reject) =>
  canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("could not encode"))), "image/jpeg", 0.92));

$("shoot").addEventListener("click", async () => {
  const video = $("video");
  if (!video.videoWidth) return;
  const meta = snapshot("viewfinder");
  const canvas = document.createElement("canvas");
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext("2d").drawImage(video, 0, 0);
  $("shoot").disabled = true;
  try {
    await addShot(await toJpeg(canvas), meta);
  } catch (err) {
    $("hint").textContent = "Photo failed: " + err.message;
  }
  $("shoot").disabled = false;
});

// File fallback: the sensors are read at the tap, before the camera app takes over.
let tapMeta = null;
$("file").addEventListener("click", () => {
  startSensors();
  tapMeta = snapshot("file");
});
$("file").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const meta = tapMeta || snapshot("file");
  if (meta.lat === undefined && position) {   // first fix arrived after the tap
    Object.assign(meta, { lat: position.lat, lon: position.lon, accuracy_m: position.acc,
      altitude_m: position.alt, position_age_s: Math.max(0, (Date.now() - position.at) / 1000) });
  }
  meta.time = new Date().toISOString();
  if (file.lastModified) meta.file_modified = new Date(file.lastModified).toISOString();
  try {
    let blob = file;
    if (file.type !== "image/jpeg" || file.size > 14 * 1024 * 1024) {
      const bitmap = await createImageBitmap(file);
      const scale = Math.min(1, Math.sqrt(16e6 / (bitmap.width * bitmap.height)));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(bitmap.width * scale);
      canvas.height = Math.round(bitmap.height * scale);
      canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      blob = await toJpeg(canvas);
    }
    await addShot(blob, meta);
  } catch (err) {
    $("hint").textContent = "Could not read that file: " + err.message;
  }
  e.target.value = "";
});

// ---------- server ----------
function signedOut(show, text) {
  $("banner-text").textContent = text || "Signed out. Photos waiting here are safe.";
  $("banner").hidden = !show;
}
$("signin").addEventListener("click", () => location.reload());

async function api(path, options = {}) {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), options.timeout || 20000);
  try {
    // An expired Access session answers with a redirect to another origin.
    const res = await fetch(path, { ...options, redirect: "manual", signal: abort.signal,
      credentials: "same-origin" });
    if (res.type === "opaqueredirect" || res.status === 401) {
      signedOut(true);
      throw new Error("signed out");
    }
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.error || "HTTP " + res.status);
    signedOut(false);
    return body;
  } finally {
    clearTimeout(timer);
  }
}

function base64Json(obj) {
  let binary = "";
  new TextEncoder().encode(JSON.stringify(obj)).forEach((b) => { binary += String.fromCharCode(b); });
  return btoa(binary);
}

let uploading = false;
let sendingId = null;
async function uploadQueue() {
  if (uploading) return;
  uploading = true;
  let sent = 0;
  const tried = new Set();   // one attempt per shot per pass
  try {
    for (;;) {
      const shot = (await allShots()).find((s) => s.state === "queued" && !tried.has(s.client_id));
      if (!shot) break;
      tried.add(shot.client_id);
      sendingId = shot.client_id;
      shot.error = "Uploading…";
      await putShot(shot);
      await renderPending();
      try {
        const { csrf } = await api("/api/session");
        await api("/api/photos", { method: "POST", body: shot.data, timeout: 180000,
          headers: { "Content-Type": "image/jpeg", "X-CSRF-Token": csrf,
            "X-Meta": base64Json({ ...shot.meta, client_id: shot.client_id }) } });
        await removeShot(shot.client_id);   // only after the server has confirmed
        sent++;
      } catch (err) {
        sendingId = null;
        shot.error = "Not uploaded yet: " + err.message;
        await putShot(shot);
      }
    }
  } finally {
    sendingId = null;
    uploading = false;
    await renderPending();
    if (sent) loadRecent();
  }
}
window.addEventListener("online", uploadQueue);
setInterval(uploadQueue, 30000);

// ---------- lists ----------
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}
const describe = (m) => [
  m.time ? new Date(m.time).toLocaleString() : "",
  m.heading === null || m.heading === undefined ? "no heading"
    : `${Math.round(m.heading) % 360}°${m.heading_trust === "good" ? "" : " (rough)"}`,
  m.lat === null || m.lat === undefined ? "no position" : `±${Math.round(m.accuracy_m)} m`,
].join(" · ");

let objectUrls = [];
async function renderPending() {
  // Don't rebuild under someone's fingers while they type a note.
  if (document.activeElement && document.activeElement.tagName === "TEXTAREA") return;
  const shots = await allShots();
  objectUrls.forEach(URL.revokeObjectURL);
  objectUrls = [];
  $("pending-section").hidden = shots.length === 0;
  $("pending").replaceChildren(...shots.map((shot) => {
    const url = URL.createObjectURL(new Blob([shot.data], { type: "image/jpeg" }));
    objectUrls.push(url);
    const note = el("textarea", { rows: 2, maxLength: 1000, value: shot.meta.note || "",
      placeholder: "Note, e.g. back of town hall", readOnly: shot.client_id === sendingId });
    // Catch up on redraws skipped while typing; delayed so a tap on a button still lands.
    note.addEventListener("blur", () => setTimeout(renderPending, 400));
    note.addEventListener("input", async () => {
      shot.meta.note = note.value;
      await putShot(shot);
    });
    const send = el("button", { type: "button", textContent: shot.state === "draft" ? "Upload" : "Retry" });
    send.addEventListener("click", async () => {
      note.blur();
      shot.meta.note = note.value;
      shot.state = "queued";
      await putShot(shot);
      await renderPending();
      uploadQueue();
    });
    const drop = el("button", { type: "button", textContent: "Discard" });
    drop.addEventListener("click", async () => {
      if (!confirm("Discard this photo? It has not been uploaded.")) return;
      await removeShot(shot.client_id);
      renderPending();
    });
    return el("li", {}, el("img", { src: url, alt: "" }),
      el("div", {}, note, el("small", { textContent: describe(shot.meta) }),
        el("small", { textContent: shot.error || "" }), el("div", { className: "actions" }, send, drop)));
  }));
}

async function loadRecent() {
  try {
    const { items } = await api("/api/photos");
    $("recent-status").textContent = items.length ? "" : "Nothing yet.";
    $("recent").replaceChildren(...items.map((item) => {
      const remove = el("button", { type: "button", textContent: "Delete" });
      remove.addEventListener("click", async () => {
        if (!confirm("Delete this photo from the server?")) return;
        try {
          const { csrf } = await api("/api/session");
          await api("/api/photos/" + item.id, { method: "DELETE", headers: { "X-CSRF-Token": csrf } });
          loadRecent();
        } catch (err) {
          $("recent-status").textContent = "Delete failed: " + err.message;
        }
      });
      const img = el("img", { src: `/thumbs/${item.id}.jpg`, alt: "", loading: "lazy" });
      return el("li", {}, el("a", { href: `/photos/${item.id}.jpg`, target: "_blank" }, img),
        el("div", {}, el("div", { textContent: item.note || "(no note)" }),
          el("small", { textContent: describe(item) }),
          el("small", { textContent: item.status === "new" ? "" : item.status }),
          el("div", { className: "actions" }, remove)));
    }));
  } catch (err) {
    $("recent-status").textContent = "Could not load the list: " + err.message;
  }
}

renderPending().then(uploadQueue);
loadRecent();
