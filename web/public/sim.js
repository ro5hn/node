// The Bio world on the GPU (WebGL2): init -> inject -> N steps -> display, ping-pong float targets.
import { VERT, INIT, INJECT, STEP, DISPLAY, DENSITY } from './shaders.js';

export const RECTS = {
  wall: [0.0, 0.5, 1.0, 0.5],
  pool1: [0.125, 0.0, 0.25, 0.5],
  pool2: [0.625, 0.0, 0.25, 0.5],
  atlas: [0.0, 0.0, 1.0, 1.0],
};
const STEPS_PER_60HZ_FRAME = 8;

export class Sim {
  constructor(canvas, { simW = 1280 } = {}) {
    const gl = canvas.getContext('webgl2', { antialias: false, alpha: false, depth: false, powerPreference: 'high-performance' });
    if (!gl) throw new Error('WebGL2 is not available in this browser');
    if (!gl.getExtension('EXT_color_buffer_float')) throw new Error('This GPU cannot render to float textures (EXT_color_buffer_float)');
    const linear32 = !!gl.getExtension('OES_texture_float_linear');
    this.gl = gl;
    this.canvas = canvas;
    this.W = simW;
    this.H = simW >> 1;
    this.fmt = linear32 ? [gl.RGBA32F, gl.FLOAT] : [gl.RGBA16F, gl.HALF_FLOAT];
    this.vao = gl.createVertexArray();
    this.prog = {};
    for (const [k, src] of Object.entries({ init: INIT, inject: INJECT, step: STEP, display: DISPLAY, density: DENSITY })) {
      this.prog[k] = this._program(src);
    }
    this.targets = [this._target(this.W, this.H), this._target(this.W, this.H)];
    this.densTarget = this._target(1, 1, true);
    this.cur = 0;
    this.cams = [this._camTexture(), this._camTexture()];
    this.camOn = [0, 0];
    this.levels = [0, 0];
    this.touches = [];
    this.frameNo = 0;
    this.stepAcc = 0;
    this.time = 0;
    this.density = [0, 0, 0];
    this.reset();
  }

  _program(fsrc) {
    const gl = this.gl;
    const sh = (type, src) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      return s;
    };
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER, VERT));
    gl.attachShader(p, sh(gl.FRAGMENT_SHADER, fsrc));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const loc = {};
    const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < n; i++) {
      const name = gl.getActiveUniform(p, i).name.replace(/\[0\]$/, '');
      loc[name] = gl.getUniformLocation(p, name);
    }
    return { p, loc };
  }

  _target(w, h, bytes = false) {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    if (bytes) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    else gl.texImage2D(gl.TEXTURE_2D, 0, this.fmt[0], w, h, 0, gl.RGBA, this.fmt[1], null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const fb = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw new Error('framebuffer incomplete');
    return { tex, fb, w, h };
  }

  _camTexture() {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 1, 1, 0, gl.RED, gl.UNSIGNED_BYTE, new Uint8Array([0]));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return tex;
  }

  // Grayscale camera thumbnail for pool k (0/1), rows top to bottom.
  setCamera(k, w, h, data) {
    if (!w || !h || data.length < w * h) return;
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_2D, this.cams[k]);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, w, h, 0, gl.RED, gl.UNSIGNED_BYTE, data);
  }

  setCameraOn(k, on) { this.camOn[k] = on ? 1 : 0; }
  setLevel(k, level) { this.levels[k] = level; }

  // God-mode touch at world uv (x, y in 0..1), species s (0 orange, 1 blue).
  touch(x, y, s) {
    if (this.touches.length < 8) this.touches.push([x, y, 0.012, s]);
  }

  reset() {
    this._pass(this.prog.init, this.targets[this.cur], () => {});
    this._readDensity();
  }

  _pass(prog, target, setup) {
    const gl = this.gl;
    gl.useProgram(prog.p);
    gl.bindFramebuffer(gl.FRAMEBUFFER, target ? target.fb : null);
    if (target) gl.viewport(0, 0, target.w, target.h);
    else gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    setup(prog.loc, gl);
    gl.bindVertexArray(this.vao);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  _bind(loc, name, unit, tex) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.uniform1i(loc[name], unit);
  }

  _bindCams(loc) {
    this._bind(loc, 'uCam0', 1, this.cams[0]);
    this._bind(loc, 'uCam1', 2, this.cams[1]);
    this.gl.uniform2f(loc.uCamOn, this.camOn[0], this.camOn[1]);
  }

  // Advance the world by dt seconds (8 steps per 1/60 s, like the TD version).
  update(dt, P) {
    const gl = this.gl;
    this.frameNo++;
    const src = () => this.targets[this.cur];
    const dst = () => this.targets[1 - this.cur];
    const gain = P.Audiogain;
    const touches = this.touches.splice(0, 8);
    if (P.Pause > 0.5) return;
    this.time += dt;
    this._pass(this.prog.inject, dst(), (loc) => {
      this._bind(loc, 'uWorld', 0, src().tex);
      this._bindCams(loc);
      gl.uniform2f(loc.uLevel, this.levels[0] * gain, this.levels[1] * gain);
      gl.uniform4f(loc.uSeed, P.Audioseed, P.Camseed, P.Camthresh, this.frameNo);
      gl.uniform1f(loc.uMirror, P.Mirror);
      const flat = new Float32Array(32);
      touches.forEach((t, i) => flat.set(t, i * 4));
      gl.uniform4fv(loc.uTouch, flat);
      gl.uniform1i(loc.uTouchN, touches.length);
    });
    this.cur = 1 - this.cur;
    this.stepAcc = Math.min(this.stepAcc + dt * 60 * STEPS_PER_60HZ_FRAME, 3 * STEPS_PER_60HZ_FRAME);
    while (this.stepAcc >= 1) {
      this.stepAcc -= 1;
      this._pass(this.prog.step, dst(), (loc) => {
        this._bind(loc, 'uWorld', 0, src().tex);
        gl.uniform4f(loc.uRD, P.Feed, P.Kill, P.Speed, P.Mutation);
        gl.uniform4f(loc.uFlow, P.Gravity, P.Swirl, P.Viscosity, this.time);
        gl.uniform1f(loc.uBridge, P.Bridge);
      });
      this.cur = 1 - this.cur;
    }
    if (this.frameNo % 15 === 0) this._readDensity();
  }

  _readDensity() {
    const gl = this.gl;
    this._pass(this.prog.density, this.densTarget, (loc) => this._bind(loc, 'uWorld', 0, this.targets[this.cur].tex));
    const px = new Uint8Array(4);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
    this.density = [px[0] / 255, px[1] / 255, px[2] / 255];
  }

  // Draw this surface's window of the world to the canvas.
  render(surface, P, showInputs, look) {
    const gl = this.gl;
    const rect = RECTS[surface] || RECTS.atlas;
    this._pass(this.prog.display, null, (loc) => {
      this._bind(loc, 'uWorld', 0, this.targets[this.cur].tex);
      this._bindCams(loc);
      gl.uniform4f(loc.uRect, rect[0], rect[1], rect[2], rect[3]);
      gl.uniform4f(loc.uLook, P.Hue, this.time, showInputs ? 1 : 0, look ?? P.Look);
      gl.uniform1f(loc.uWall, surface === 'wall' ? 1 : 0);
      gl.uniform2f(loc.uLevel, this.levels[0] * P.Audiogain, this.levels[1] * P.Audiogain);
      gl.uniform1f(loc.uMirror, P.Mirror);
      gl.uniform2f(loc.uRes, this.canvas.width, this.canvas.height);
    });
  }
}
