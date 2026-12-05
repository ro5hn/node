// iPad input station for one pool: camera + mic -> audio level + small grayscale camera thumbnail.
import { connect, encodeThumb } from './net.js';

const q = new URLSearchParams(location.search);
const pool = q.get('pool') === '2' ? 2 : 1;
const color = pool === 1 ? '#ff6b1f' : '#1a99ff';
const THUMB_W = 64;

document.body.innerHTML = `
<div class="input">
  <h1 style="color:${color}">Pool ${pool} input</h1>
  <video id="video" playsinline muted></video>
  <div class="meter"><div id="meter" style="background:${color}"></div></div>
  <div class="buttons"><button class="big" id="start">Start camera and mic</button><button id="flip" hidden>Switch camera</button></div>
  <div class="status" id="status"></div>
</div>`;

const video = document.getElementById('video');
const meter = document.getElementById('meter');
const status = document.getElementById('status');
const link = connect(() => ({ role: 'input', pool }), () => {});
let facing = 'user';
let stream = null;
let analyser = null;
let level = 0;
let audioCtx = null;

async function start() {
  if (stream) stream.getTracks().forEach((t) => t.stop());
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: facing, width: { ideal: 640 } },
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    });
  } catch (e) {
    status.textContent = `Camera/mic blocked: ${e.message}. The page must be opened over https.`;
    return;
  }
  video.srcObject = stream;
  await video.play();
  audioCtx?.close();
  const ctx = (audioCtx = new (window.AudioContext || window.webkitAudioContext)());
  await ctx.resume();
  analyser = ctx.createAnalyser();
  analyser.fftSize = 1024;
  ctx.createMediaStreamSource(stream).connect(analyser);
  video.style.transform = facing === 'user' ? 'scaleX(-1)' : '';
  document.getElementById('start').hidden = true;
  document.getElementById('flip').hidden = false;
}

document.getElementById('start').onclick = start;
document.getElementById('flip').onclick = () => { facing = facing === 'user' ? 'environment' : 'user'; start(); };

const buf = new Float32Array(1024);
const thumb = document.createElement('canvas');
const tctx = thumb.getContext('2d', { willReadFrequently: true });
let lastSend = 0;
let lastT = performance.now();

function loop(now) {
  const dt = (now - lastT) / 1000;
  lastT = now;
  if (analyser) {
    analyser.getFloatTimeDomainData(buf);
    let sum = 0;
    for (const v of buf) sum += v * v;
    const rms = Math.sqrt(sum / buf.length);
    level = rms > level ? rms : level * Math.exp(-dt / 0.25);   // instant attack, 0.25 s release
  }
  meter.style.width = `${Math.min(100, level * 800)}%`;
  if (!link.denied && stream && video.videoWidth && now - lastSend > 100) {
    lastSend = now;
    const w = THUMB_W;
    const h = Math.max(1, Math.round((THUMB_W * video.videoHeight) / video.videoWidth));
    thumb.width = w;
    thumb.height = h;
    tctx.drawImage(video, 0, 0, w, h);
    const px = tctx.getImageData(0, 0, w, h).data;
    const lum = new Uint8Array(w * h);
    for (let i = 0; i < lum.length; i++) lum[i] = 0.299 * px[i * 4] + 0.587 * px[i * 4 + 1] + 0.114 * px[i * 4 + 2];
    link.send({ type: 'input', pool, level, w, h, thumb: encodeThumb(lum) });
  }
  if (link.denied) status.textContent = 'Wrong or missing ?key= in the URL: nothing is sent';
  else if (stream) status.textContent = link.online ? 'Sending to the room' : 'Server offline, retrying...';
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
