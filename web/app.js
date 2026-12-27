"use strict";
const $ = id => document.getElementById(id);
let token = localStorage.getItem("relay-token") || sessionStorage.getItem("relay-token") || "";
let last = "";
let busy = false;
let loginMode = false;
let cameraStream = null;
let scanFrame = 0;
function stopScan() {
  if (scanFrame) { cancelAnimationFrame(scanFrame); clearTimeout(scanFrame); }
  scanFrame = 0;
  if (cameraStream) cameraStream.getTracks().forEach(track => track.stop());
  cameraStream = null;
  $("preview").srcObject = null;
  $("preview").hidden = true;
  $("stopscan").hidden = true;
  $("scan").hidden = false;
}
function pinFromQR(value) {
  try {
    const url = new URL(value);
    if (url.origin !== location.origin || url.pathname !== "/" || url.search) return null;
    const code = new URLSearchParams(url.hash.slice(1)).get("pin");
    return code && /^\d{8}$/.test(code) ? code : null;
  } catch { return null; }
}
async function startScan() {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    $("scanhelp").textContent = "Live scanning requires HTTPS. Tap Take QR photo, use iPhone Camera, or enter the PIN below.";
    return;
  }
  try {
    let detector = null;
    if ("BarcodeDetector" in window) {
      try {
        const formats = await BarcodeDetector.getSupportedFormats();
        if (formats.includes("qr_code")) detector = new BarcodeDetector({formats:["qr_code"]});
      } catch { /* Use the local decoder. */ }
    }
    cameraStream = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:"environment"}}, audio:false});
    const video = $("preview");
    video.srcObject = cameraStream; video.hidden = false;
    $("scan").hidden = true; $("stopscan").hidden = false;
    await video.play();
    $("scanhelp").textContent = "Point the camera at the QR code on the PC.";
    const detect = async () => {
      if (!cameraStream) return;
      try {
        if (video.readyState >= 2) {
          let codes;
          if (detector) codes = await detector.detect(video);
          else {
            const canvas = document.createElement("canvas");
            canvas.width = Math.min(800, video.videoWidth);
            canvas.height = Math.round(video.videoHeight * canvas.width / video.videoWidth);
            const ctx = canvas.getContext("2d", {willReadFrequently:true});
            ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
            const value = decodeRelayQR(ctx.getImageData(0, 0, canvas.width, canvas.height));
            codes = value ? [{rawValue:value}] : [];
          }
          for (const code of codes) {
            const pin = pinFromQR(code.rawValue);
            if (pin) { stopScan(); $("pin").value = pin; await pair(pin); return; }
          }
        }
        if (cameraStream) scanFrame = setTimeout(detect, 250);
      } catch {
        stopScan();
        $("scanhelp").textContent = "Scanning failed. Use iPhone Camera or enter the PIN.";
      }
    };
    scanFrame = requestAnimationFrame(detect);
  } catch {
    stopScan();
    $("scanhelp").textContent = "Camera unavailable. Use iPhone Camera or enter the PIN.";
  }
}
$("scan").onclick = startScan;
$("photo").onclick = () => $("qrfile").click();
$("qrfile").onchange = async () => {
  const file = $("qrfile").files[0];
  if (!file) return;
  let bitmap;
  try {
    bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 1800 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const ctx = canvas.getContext("2d", {willReadFrequently:true});
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const value = decodeRelayQR(ctx.getImageData(0, 0, canvas.width, canvas.height));
    const pin = value && pinFromQR(value);
    if (!pin) throw new Error("No matching QR");
    stopScan(); $("pin").value = pin; await pair(pin);
  } catch {
    $("scanhelp").textContent = "Could not read the PC code. Try a sharp, straight photo with the whole QR visible, or enter the PIN.";
  } finally {
    bitmap?.close(); $("qrfile").value = "";
  }
};
$("stopscan").onclick = stopScan;
window.addEventListener("pagehide", stopScan);
document.addEventListener("visibilitychange", () => { if (document.hidden) stopScan(); });
function state(message) {
  $("status").textContent = message;
  $("pair").hidden = !!token;
  $("connected").hidden = !token;
}
async function request(path, data) {
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (data !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {method: data === undefined ? "GET" : "POST", headers,
    body: data === undefined ? undefined : JSON.stringify(data), cache:"no-store"});
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}
function disconnect() {
  token = ""; sessionStorage.removeItem("relay-token"); localStorage.removeItem("relay-token"); last = "";
  $("items").replaceChildren(); state("Pair with your PC");
}
async function pair(pin) {
  return authenticate("/api/pair", {pin});
}
async function authenticate(path, credentials) {
  try {
    const remember = $("remember").checked;
    const result = await request(path, {...credentials, remember, name:$("devname").value.trim() || "My phone"});
    token = result.token;
    sessionStorage.setItem("relay-token", token);
    if (remember) localStorage.setItem("relay-token", token);
    else localStorage.removeItem("relay-token");
    state("Connected"); await refresh();
  } catch { state(path === "/api/login" ? "Login failed. Check your password or try again later." : "Pairing failed. Check the current PIN on your PC."); }
  finally { $("password").value = ""; }
}
$("logintoggle").onclick = () => {
  loginMode = !loginMode;
  $("pinfields").hidden = loginMode;
  $("passwordfields").hidden = !loginMode;
  $("pin").required = !loginMode;
  $("password").required = loginMode;
  $("submitpair").textContent = loginMode ? "Log in" : "Pair";
  $("logintoggle").textContent = loginMode ? "Use PIN instead" : "Log in with password";
};
async function copyText(text) {
  try {
    if (!navigator.clipboard) throw new Error();
    await navigator.clipboard.writeText(text);
  } catch {
    const box = document.createElement("textarea");
    box.value = text; box.setAttribute("readonly", ""); document.body.append(box);
    box.select(); box.setSelectionRange(0, box.value.length);
    const ok = document.execCommand("copy"); box.remove();
    if (!ok) { state("Copy unavailable. Select the text manually."); return; }
  }
  state("Copied");
}
async function refresh() {
  if (!token || busy || document.hidden) return;
  busy = true;
  try {
    const items = await request("/api/history");
    const signature = items.map(x => x.id).join(",");
    if (signature !== last) {
      last = signature; $("items").replaceChildren();
      for (const item of items) {
        const card = document.createElement("article"), p = document.createElement("p"), button = document.createElement("button");
        p.textContent = item.text; button.textContent = "Copy"; button.onclick = () => copyText(item.text);
        card.append(p, button); $("items").append(card);
      }
    }
  } catch (e) {
    if (e.message === "401") disconnect();
    else state("PC unavailable. Retrying…");
  } finally { busy = false; }
}
$("pairform").onsubmit = e => {
  e.preventDefault();
  if (loginMode) authenticate("/api/login", {password:$("password").value});
  else pair($("pin").value.trim());
};
$("sendform").onsubmit = async e => {
  e.preventDefault();
  try { await request("/api/send", {text:$("message").value}); $("message").value = ""; state("Sent to PC"); }
  catch { state("Send failed"); }
};
$("forget").onclick = async () => {
  try { await request("/api/forget", {}); } catch { /* Revoke on the PC if offline. */ }
  disconnect();
};
const pin = new URLSearchParams(location.hash.slice(1)).get("pin");
if (location.hash) history.replaceState(null, "", "/");
state(token ? "Connected" : "Pair with your PC");
if (pin && !token) { $("pin").value = pin; state("PIN detected. Choose whether to remember this phone, then tap Pair."); }
refresh(); setInterval(refresh, 3000);
