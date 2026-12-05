// GLSL ports of the TouchDesigner shaders in scripts/build_bio.py (same world, same look).
// World: 4 x 2 units. y 1..2 = wall, pool 1 at x 0.5..1.5 / pool 2 at x 2.5..3.5 (y 0..1),
// bridge corridor between them. Channels: R = U, G = V (living matter), B = species, A = glow.

export const VERT = `#version 300 es
out vec2 vUV;
void main(){
  vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  vUV = p;
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

const HEAD = `#version 300 es
precision highp float;
precision highp int;
in vec2 vUV;
out vec4 fragColor;
float hash12(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
vec2 hash22(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973)); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.xx + p3.yz) * p3.zy); }
float vnoise(vec2 p){
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash12(i), hash12(i + vec2(1.0, 0.0)), u.x),
             mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x), u.y);
}
// Contain-fit the camera into an area (never stretched or cropped). Returns (u, v, inside).
vec3 fitCam(vec2 q, vec2 areaRes, vec2 camRes, float mirror){
  float s = min(areaRes.x / camRes.x, areaRes.y / camRes.y);
  vec2 size = camRes * s / areaRes;
  vec2 c = (q - 0.5) / size + 0.5;
  float inside = step(0.0, c.x) * step(c.x, 1.0) * step(0.0, c.y) * step(c.y, 1.0);
  if (mirror > 0.5) c.x = 1.0 - c.x;
  return vec3(c, inside);
}
`;

// Camera thumbnails are uploaded top row first, so v is flipped when sampling.
const CAMS = `
uniform sampler2D uCam0, uCam1;
uniform vec2 uCamOn;
vec2 camRes(int k){ return vec2(k == 0 ? textureSize(uCam0, 0) : textureSize(uCam1, 0)); }
float camLum(int k, vec2 c){
  vec2 t = vec2(c.x, 1.0 - c.y);
  return k == 0 ? texture(uCam0, t).r * uCamOn.x : texture(uCam1, t).r * uCamOn.y;
}
`;

export const INIT = HEAD + `
void main(){
  vec2 w = vUV * vec2(4.0, 2.0);
  float v = 0.0;
  for (int k = 0; k < 2; k++) {
    vec2 c0 = vec2(1.0 + 2.0 * float(k), 0.5);
    for (int i = 0; i < 6; i++) {
      vec2 c = c0 + (hash22(vec2(float(i) * 7.1, float(k) * 3.3 + 1.0)) - 0.5) * 0.7;
      if (distance(w, c) < 0.04) v = 0.5;
    }
  }
  fragColor = vec4(1.0 - v, v, w.x < 2.0 ? 0.0 : 1.0, 0.0);
}`;

export const INJECT = HEAD + CAMS + `
uniform sampler2D uWorld;
uniform vec2 uLevel;    // audio level pool 1, pool 2 (after gain)
uniform vec4 uSeed;     // audio->nutrients, camera on, camera threshold, frame
uniform float uMirror;
uniform vec4 uTouch[8]; // god-mode touches: world uv x, y, radius, species
uniform int uTouchN;
vec4 injectPool(vec4 s, vec2 uv, vec4 rect, float lvl, int k){
  vec2 q = (uv - rect.xy) / rect.zw;
  if (q.x < 0.0 || q.y < 0.0 || q.x > 1.0 || q.y > 1.0) return s;
  float fr = uSeed.w;
  float l = clamp(lvl, 0.0, 1.0);
  if (l > 0.03 && hash12(vec2(fr, float(k) * 13.0 + 0.5)) < uSeed.x * (0.3 + l)) {
    vec2 c = 0.1 + 0.8 * hash22(vec2(fr * 1.37, float(k) * 7.0 + 1.0));
    if (distance(q, c) < 0.02 + 0.08 * l) { s.g = max(s.g, 0.5); s.r = min(s.r, 0.5); s.a = 1.0; }
  }
  if (uSeed.y > 0.5) {
    vec3 cm = fitCam(q, vec2(1.0), camRes(k), uMirror);
    if (cm.z > 0.5) {
      float lum = camLum(k, cm.xy);
      if (lum > uSeed.z && hash12(uv * 1931.0 + fr * 0.37) < 0.01) {
        s.g = max(s.g, 0.45); s.r = min(s.r, 0.55); s.a = max(s.a, 0.4);
      }
    }
  }
  return s;
}
void main(){
  vec2 uv = vUV;
  vec4 s = texture(uWorld, uv);
  s = injectPool(s, uv, vec4(0.125, 0.0, 0.25, 0.5), uLevel.x, 0);
  s = injectPool(s, uv, vec4(0.625, 0.0, 0.25, 0.5), uLevel.y, 1);
  for (int i = 0; i < 8; i++) {
    if (i >= uTouchN) break;
    vec4 t = uTouch[i];
    if (distance(uv * vec2(2.0, 1.0), t.xy * vec2(2.0, 1.0)) < t.z) {
      s.g = max(s.g, 0.5); s.r = min(s.r, 0.5); s.a = 1.0; s.b = t.w;
    }
  }
  fragColor = s;
}`;

export const STEP = HEAD + `
uniform sampler2D uWorld;
uniform vec4 uRD;       // feed, kill, speed (dt), mutation
uniform vec4 uFlow;     // gravity, swirl, viscosity, time
uniform float uBridge;
ivec2 SZ;
vec4 S(ivec2 p){ return texelFetch(uWorld, clamp(p, ivec2(0), SZ - 1), 0); }
float habitat(vec2 w){
  if (w.y >= 1.0) return 1.0;
  if (abs(w.x - 1.0) <= 0.5 || abs(w.x - 3.0) <= 0.5) return 1.0;
  if (w.x > 1.5 && w.x < 2.5 && abs(w.y - 0.5) < 0.12) return uBridge;
  return 0.0;
}
vec2 velocity(vec2 w){
  vec2 v = vec2(0.0, uFlow.x);
  if (w.y > 1.0) v.y *= clamp(1.2 - (w.y - 1.0), 0.0, 1.0);
  if (w.y < 1.0 && w.x > 1.5 && w.x < 2.5) v = vec2(uBridge * 0.8, 0.0);
  float e = 0.05;
  vec2 np = w * 1.3 + vec2(0.0, uFlow.w * 0.05);
  float n0 = vnoise(np);
  vec2 curl = vec2(vnoise(np + vec2(0.0, e)) - n0, -(vnoise(np + vec2(e, 0.0)) - n0)) / e;
  v += curl * uFlow.y * 0.25;
  return v * (1.0 - 0.85 * uFlow.z);
}
void main(){
  SZ = textureSize(uWorld, 0);
  ivec2 p = ivec2(gl_FragCoord.xy);
  vec2 uv = vUV;
  vec2 w = uv * vec2(4.0, 2.0);
  vec4 c = S(p);
  vec4 lap = -c
    + 0.2  * (S(p + ivec2(1, 0)) + S(p - ivec2(1, 0)) + S(p + ivec2(0, 1)) + S(p - ivec2(0, 1)))
    + 0.05 * (S(p + ivec2(1, 1)) + S(p + ivec2(-1, 1)) + S(p + ivec2(1, -1)) + S(p + ivec2(-1, -1)));
  vec4 s = texture(uWorld, uv - velocity(w) * 0.3 / vec2(SZ));
  float m = (vnoise(w * 1.7 + vec2(uFlow.w * 0.03, 0.0)) - 0.5) * uRD.w;
  float F = uRD.x + m * 0.012;
  float K = uRD.y + m * 0.004;
  float dt = uRD.z;
  float visc = 1.0 - 0.3 * uFlow.z;
  float uvv = s.r * s.g * s.g;
  float U = s.r + dt * (1.0 * visc * lap.r - uvv + F * (1.0 - s.r));
  float V = s.g + dt * (0.5 * visc * lap.g + uvv - (F + K) * s.g);
  float B = s.b + 0.2 * lap.b;
  float A = s.a * 0.99 + 0.2 * lap.a;
  if (w.y < 1.0 && abs(w.x - 1.0) <= 0.5) B = mix(B, 0.0, 0.02 * step(0.1, V));
  if (w.y < 1.0 && abs(w.x - 3.0) <= 0.5) B = mix(B, 1.0, 0.02 * step(0.1, V));
  float h = habitat(w);
  U = mix(1.0, U, h); V *= h; A *= h;
  fragColor = clamp(vec4(U, V, B, A), 0.0, 1.0);
}`;

export const DISPLAY = HEAD + CAMS + `
uniform sampler2D uWorld;
uniform vec4 uRect;     // world rect for this surface (uv)
uniform vec4 uLook;     // hue shift, time, show input square, 0
uniform vec2 uLevel;    // audio levels pool 1, pool 2
uniform float uMirror;
uniform vec2 uRes;      // output size in px
vec3 hueRotate(vec3 c, float a){
  const vec3 k = vec3(0.57735);
  float ca = cos(a);
  return c * ca + cross(k, c) * sin(a) + k * dot(k, c) * (1.0 - ca);
}
vec3 species(float d){
  vec3 a = vec3(1.0, 0.42, 0.12), m = vec3(0.7, 0.25, 1.0), b = vec3(0.1, 0.6, 1.0);
  return d < 0.5 ? mix(a, m, d * 2.0) : mix(m, b, d * 2.0 - 1.0);
}
void main(){
  vec2 duv = uRect.xy + vUV * uRect.zw;
  vec4 s = texture(uWorld, duv);
  vec2 px = 1.0 / vec2(textureSize(uWorld, 0));
  float gx = texture(uWorld, duv + vec2(px.x, 0.0)).g - texture(uWorld, duv - vec2(px.x, 0.0)).g;
  float gy = texture(uWorld, duv + vec2(0.0, px.y)).g - texture(uWorld, duv - vec2(0.0, px.y)).g;
  float shade = clamp(0.55 + (gx - gy) * 3.0, 0.0, 1.0);
  float body = smoothstep(0.08, 0.3, s.g);
  vec3 col = hueRotate(species(s.b), uLook.x * 6.2831853);
  vec3 c = mix(vec3(0.01, 0.012, 0.03), col * (0.5 + 0.8 * shade), body) + col * s.a * 0.6;

  // proof-of-input square: left = pool 1 input, right = pool 2 input
  if (uLook.z > 0.5) {
    float Q = uRes.y * 0.4;
    vec2 q = (gl_FragCoord.xy - (uRes * 0.5 - Q * 0.5)) / Q;
    if (q.x >= 0.0 && q.y >= 0.0 && q.x <= 1.0 && q.y <= 1.0) {
      int k = q.x < 0.5 ? 0 : 1;
      vec2 h = vec2(fract(q.x * 2.0), q.y);
      vec3 box = vec3(0.04);
      if (h.y > 0.2) {
        vec3 cm = fitCam(vec2(h.x, (h.y - 0.2) / 0.8), vec2(0.5 * Q, 0.8 * Q), camRes(k), uMirror);
        if (cm.z > 0.5) box = vec3(camLum(k, cm.xy));
      } else if (h.y > 0.06 && h.y < 0.14 && h.x > 0.06 && h.x < 0.94) {
        float l = clamp(k == 0 ? uLevel.x : uLevel.y, 0.0, 1.0);
        box = ((h.x - 0.06) / 0.88 < l) ? species(float(k)) : vec3(0.15);
      }
      float bw = 3.0 / Q;
      if (q.x < bw || q.y < bw || q.x > 1.0 - bw || q.y > 1.0 - bw || abs(q.x - 0.5) < bw * 0.5) box = vec3(0.85);
      c = box;
    }
  }
  fragColor = vec4(c, 1.0);
}`;

export const DENSITY = HEAD + `
uniform sampler2D uWorld;
float avgV(vec4 rect){
  float acc = 0.0;
  for (int i = 0; i < 24; i++)
    for (int j = 0; j < 24; j++)
      acc += texture(uWorld, rect.xy + (vec2(i, j) + 0.5) / 24.0 * rect.zw).g;
  return acc / 576.0;
}
void main(){
  fragColor = vec4(avgV(vec4(0.125, 0.0, 0.25, 0.5)), avgV(vec4(0.625, 0.0, 0.25, 0.5)),
                   avgV(vec4(0.0, 0.5, 1.0, 0.5)), 1.0);
}`;
