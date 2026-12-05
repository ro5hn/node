# build_sound_ca.py  (v5.3: display shader uses 3 inputs, fixes the checkerboard)
# Builds the "Sound CA Stage" as a Base COMP inside TouchDesigner.
#
# How to use:
#   1. In TouchDesigner, create a Text DAT anywhere (e.g. in /project1).
#   2. Paste this whole file into it.
#   3. Right-click the Text DAT > Run Script.
#   4. A Base COMP called "sound_ca" appears in /project1 (an old one is replaced).
#   5. Right-click sound_ca > Save Component .tox...  -> sound_ca.tox
#
# What changed in v2:
#   - Seeding follows CHANGES in each frequency band (adaptive per-band contrast),
#     and overall volume is normalized, so a new instrument or note stands out
#     even when the track is uniformly loud.
#   - The CA rule itself changes with the timbre of the sound:
#       dark / bass-heavy  -> Maze      (B3/S12345)  slow, structural growth
#       middle             -> Life      (B3/S23)     classic
#       brighter           -> HighLife  (B36/S23)    replicators
#       brightest          -> Morley    (B368/S245)  fast moving gliders
#       noisy (cymbals,    -> Day & Night (B3678/S34678) blobby, flipping
#        distortion)
#   - Every cell carries a color: seeded cells take the color of the frequency
#     that created them, and newborn cells inherit the average color of their
#     parents, so different sounds grow visibly different "species".
#   - A label on screen shows the current rule.
#
# Added in v3 (parameters are on three pages: Sound CA, Patterns, Colors):
#   - Patterns: pick a fixed rule or type your own (e.g. B36/S23), and stamp
#     gliders, spaceships, R-pentominoes, rings or random blobs on each beat,
#     placed where the sound just changed, in a random direction.
#   - Colors: six palettes (Spectrum, Fire, Ocean, Neon, Custom A-to-B, Single),
#     hue shift, saturation, brightness, background color, trail length.
#
# Added in v4 (Background page):
#   - Glowing blue waves behind the cells. Louder sound makes them taller and
#     faster, beats make them pulse, and each wave bends up where the spectrum
#     is strong. Color, number of waves, waviness, speed and reaction are adjustable.
#
# Added in v5 (Painting page, and Background > Background = Painting):
#   - Load any image (e.g. The Starry Night). Above the skyline, the paint flows
#     along the picture's own brushstrokes and circles its bright spots, while
#     staying sharp. Dark green areas (the cypress) stay still. Louder sound
#     swirls it faster, beats push it forward and make the stars and moon pulse,
#     the spectrum adds shimmer, and the CA cells can take the painting's colors.

SIM_SHADER = """
// Sound-driven Life-like CA (simulation pass)
// input 0: feedback (previous generation)   input 1: spectrum bands (W x 1)
// state: r = alive, g = trail glow, b = color (0..1)
uniform float uFrame;
uniform float uThresh;
uniform float uSeed;
uniform float uStep;
uniform vec3 uFlags;   // x = clear, y = randomize, z = pause
uniform vec3 uRule;    // x = birth bitmask, y = survive bitmask, z = trail decay
uniform vec4 uStamp;   // x,y = centre cell, z = bits of rows 0-2, w = bits of rows 3-4 (0,0 = none)

layout(location = 0) out vec4 fragColor;

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

void main() {
    ivec2 size = textureSize(sTD2DInputs[0], 0);
    ivec2 p = ivec2(gl_FragCoord.xy);
    vec4 cur = texelFetch(sTD2DInputs[0], p, 0);
    float h = hash(vec2(p) + vec2(uFrame * 7.13, uFrame * 3.71));

    if (uFlags.x > 0.5) { fragColor = TDOutputSwizzle(vec4(0.0, 0.0, cur.b, 1.0)); return; }
    if (uFlags.y > 0.5) {
        float r = step(h, 0.2);
        fragColor = TDOutputSwizzle(vec4(r, r, fract(h * 37.0), 1.0));
        return;
    }
    if (uFlags.z > 0.5) { fragColor = TDOutputSwizzle(cur); return; }

    float alive = step(0.5, cur.r);
    float next = alive;
    float col = cur.b;

    // Life-like step with birth / survive bitmasks (wraparound edges)
    if (uStep > 0.5) {
        int n = 0;
        float csum = 0.0;
        for (int dy = -1; dy <= 1; dy++)
            for (int dx = -1; dx <= 1; dx++) {
                if (dx == 0 && dy == 0) continue;
                ivec2 q = (p + ivec2(dx, dy) + size) % size;
                vec4 s = texelFetch(sTD2DInputs[0], q, 0);
                if (s.r > 0.5) { n++; csum += s.b; }
            }
        int mask = (alive > 0.5) ? int(uRule.y + 0.5) : int(uRule.x + 0.5);
        next = float((mask >> n) & 1);
        // newborn cells inherit their parents' average color
        if (alive < 0.5 && next > 0.5) col = csum / float(max(n, 1));
    }

    // Audio seeding: a band that just got louder plants cells in its column,
    // colored by that band's frequency
    int specW = textureSize(sTD2DInputs[1], 0).x;
    float band = texelFetch(sTD2DInputs[1], ivec2(min(p.x * specW / size.x, specW - 1), 0), 0).r;
    float amt = clamp((band - uThresh) / max(1.0 - uThresh, 0.001), 0.0, 1.0);
    if (h < amt * uSeed) {
        next = 1.0;
        col = (float(p.x) + 0.5) / float(size.x);
    }

    // Stamp a 5x5 pattern (glider, spaceship, ...) centred on uStamp.xy
    if (uStamp.z + uStamp.w > 0.5) {
        ivec2 l = (p - ivec2(uStamp.xy) + size + 2) % size;
        if (l.x < 5 && l.y < 5) {
            int idx = l.y * 5 + l.x;
            int bits = (idx < 15) ? (int(uStamp.z + 0.5) >> idx) : (int(uStamp.w + 0.5) >> (idx - 15));
            if ((bits & 1) == 1) {
                next = 1.0;
                col = (uStamp.x + 0.5) / float(size.x);
            }
        }
    }

    float trail = (uStep > 0.5) ? max(next, cur.g * uRule.z) : max(next, cur.g);
    fragColor = TDOutputSwizzle(vec4(next, trail, col, 1.0));
}
"""

DISPLAY_SHADER = """
// Colors the grid for the big screen
// input 0: simulation   input 1: spectrum bands   input 2: painting (moving sky)
uniform vec4 uView;    // x = trails on, y = spectrum strip on, z = cell opacity, w = cells use painting colors
uniform vec4 uPal;     // x = palette index, y = hue shift, z = saturation, w = brightness
uniform vec4 uColA;    // rgb = custom color A (low frequencies), w = background mode (0 waves, 1 painting, 2 plain)
uniform vec4 uColB;    // rgb = custom color B (high frequencies), w = star pulse
uniform vec4 uBg;      // rgb = background color, w = shimmer
uniform vec4 uWave;    // x = phase, y = loudness, z = beat pulse, w = waves on
uniform vec4 uWave2;   // rgb = wave color, a = intensity
uniform vec3 uWave3;   // x = number of waves, y = waviness, z = spectrum shaping

layout(location = 0) out vec4 fragColor;

// Glowing sound-driven waves behind the cells
vec3 waves(vec2 uv) {
    if (uWave.w < 0.5) return vec3(0.0);
    float spec = texture(sTD2DInputs[1], vec2(uv.x, 0.5)).r;
    float L = clamp(uWave3.x, 1.0, 12.0);
    float amp = 0.012 + uWave.y * 0.10 + uWave.z * 0.04;
    float thick = 0.0035 + uWave.z * 0.004;
    vec3 acc = uWave2.rgb * 0.10 * (1.0 - uv.y);          // soft glow from below
    for (int k = 0; k < 12; k++) {
        float fk = float(k);
        if (fk >= L) break;
        float y0 = (fk + 1.0) / (L + 1.0);
        float w = sin(uv.x * 6.28318 * uWave3.y * (1.0 + 0.3 * fk) + uWave.x * (1.0 + 0.25 * fk) + fk * 1.7)
                + 0.5 * sin(uv.x * 6.28318 * uWave3.y * 2.3 - uWave.x * 1.25 + fk);
        float y = y0 + amp * w + uWave3.z * spec * 0.12;
        float d = abs(uv.y - y);
        float glowLine = exp(-(d * d) / (thick * thick)) + 0.25 * exp(-d * 28.0);
        acc += uWave2.rgb * glowLine * (0.45 + 0.55 * fk / max(L - 1.0, 1.0));
    }
    return acc * uWave2.a;
}

// t = 0 for cells born from low frequencies, 1 for high
vec3 pal(float t) {
    int k = int(uPal.x + 0.5);
    t = fract(t + uPal.y);
    vec3 c;
    if (k == 0)      c = 0.5 + 0.5 * cos(6.28318 * (vec3(0.85) * t + vec3(0.0, 0.33, 0.67)));   // spectrum
    else if (k == 1) c = clamp(vec3(t * 3.0, t * 3.0 - 1.0, t * 3.0 - 2.0), 0.0, 1.0) * 0.85
                         + vec3(0.15, 0.03, 0.0);                                                 // fire
    else if (k == 2) c = mix(vec3(0.02, 0.18, 0.5), vec3(0.3, 0.95, 0.85), t)
                         + vec3(smoothstep(0.8, 1.0, t) * 0.4);                                  // ocean
    else if (k == 3) c = mix(vec3(1.0, 0.1, 0.75), vec3(0.1, 0.95, 1.0), t);                     // neon
    else if (k == 4) c = mix(uColA.rgb, uColB.rgb, t);                                                   // custom
    else             c = uColA.rgb;                                                                  // single color
    float g = dot(c, vec3(0.299, 0.587, 0.114));
    return mix(vec3(g), c, uPal.z) * uPal.w;
}

void main() {
    vec2 uv = vUV.st;
    ivec2 size = textureSize(sTD2DInputs[0], 0);
    vec2 g = uv * vec2(size);
    ivec2 p = clamp(ivec2(g), ivec2(0), size - 1);
    vec4 s = texelFetch(sTD2DInputs[0], p, 0);

    int bgMode = int(uColA.w + 0.5);
    vec3 bg = uBg.rgb;
    vec3 paint = texture(sTD2DInputs[2], uv).rgb;
    if (bgMode == 0) bg = uBg.rgb + waves(uv);
    else if (bgMode == 1) {
        // stars and moon: bright, yellowish parts of the painting pulse on beats
        float spec = texture(sTD2DInputs[1], vec2(uv.x, 0.5)).r;
        // soft glow: average the painting on two rings around this pixel
        vec3 halo = vec3(0.0);
        vec2 px = 1.0 / vec2(textureSize(sTD2DInputs[2], 0));
        for (int i = 0; i < 12; i++) {
            float a = 6.28318 * float(i) / 12.0;
            vec2 ring = vec2(cos(a), sin(a)) * px;
            halo += texture(sTD2DInputs[2], uv + ring * 14.0).rgb;
            halo += texture(sTD2DInputs[2], uv + ring * 30.0).rgb;
        }
        halo /= 24.0;
        float l = dot(paint, vec3(0.299, 0.587, 0.114));
        float lh = dot(halo, vec3(0.299, 0.587, 0.114));
        float star = smoothstep(0.55, 0.8, l) * smoothstep(0.0, 0.12, (paint.r + paint.g) * 0.5 - paint.b);
        float glow = smoothstep(0.45, 0.75, lh) * smoothstep(0.0, 0.12, (halo.r + halo.g) * 0.5 - halo.b);
        bg = paint * (1.0 + uBg.w * spec * 0.5)
           + vec3(1.0, 0.85, 0.45) * (star * 0.5 + glow * 0.6) * uColB.w;
    }

    vec3 c = (uView.w > 0.5) ? paint * 1.5 + 0.08 : pal(s.b);
    float cellAlpha = uView.z;
    vec3 col = bg + c * s.g * 0.45 * uView.x * cellAlpha;
    col = mix(col, mix(c, vec3(1.0), 0.2), s.r * cellAlpha);

    // thin dark gap between big cells
    float cellPx = uTDOutputInfo.res.z / float(size.x);
    vec2 f = fract(g);
    col = mix(col, col * 0.5, step(0.88, max(f.x, f.y)) * step(6.0, cellPx) * s.r);

    // spectrum strip along the bottom
    if (uView.y > 0.5) {
        int specW = textureSize(sTD2DInputs[1], 0).x;
        float b = texelFetch(sTD2DInputs[1], ivec2(min(p.x * specW / size.x, specW - 1), 0), 0).r;
        if (uv.y / 0.07 < b) col = mix(col, pal(uv.x), 0.5);
    }
    fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
"""

FIT_SHADER = """
// Crops the painting to fill the output frame without stretching
layout(location = 0) out vec4 fragColor;
void main() {
    vec2 sz = vec2(textureSize(sTD2DInputs[0], 0));
    vec2 o = uTDOutputInfo.res.zw;
    float ia = sz.x / sz.y, oa = o.x / o.y;
    vec2 uv = vUV.st;
    if (ia > oa) uv.x = (uv.x - 0.5) * (oa / ia) + 0.5;
    else         uv.y = (uv.y - 0.5) * (ia / oa) + 0.5;
    fragColor = TDOutputSwizzle(vec4(texture(sTD2DInputs[0], uv).rgb, 1.0));
}
"""

FLOW_SHADER = """
// Moves the painting's sky along its own brushstrokes ("flow map").
// Two copies of the painting slide along the stroke directions and crossfade,
// so the brushwork stays sharp however long it runs.
// input 0: painting   1: painting, blurred
uniform vec4 uFlow;   // x = phase (advanced by the sound), y = slide length in px, z = skyline (0..1 from bottom), w = wind
layout(location = 0) out vec4 fragColor;

vec3 blurAt(vec2 uv) { return texture(sTD2DInputs[1], uv).rgb; }
float lum(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

void main() {
    vec2 uv = vUV.st;
    vec2 px = 1.0 / vec2(textureSize(sTD2DInputs[1], 0));
    float r = 3.0;
    // brightness gradient of the blurred painting, turned 90 degrees:
    // the paint follows the strokes and circles the stars and moon
    float gx = lum(blurAt(uv + vec2(px.x * r, 0.0))) - lum(blurAt(uv - vec2(px.x * r, 0.0)));
    float gy = lum(blurAt(uv + vec2(0.0, px.y * r))) - lum(blurAt(uv - vec2(0.0, px.y * r)));
    vec2 t = vec2(-gy, gx);
    float m = length(t);
    vec2 dir = t / (m + 0.01) * smoothstep(0.0, 0.02, m) + vec2(uFlow.w, 0.0);

    vec3 b = blurAt(uv);
    float off = lum(b) * 2.0;                       // hides the crossfade rhythm
    float t1 = fract(uFlow.x + off);
    float t2 = fract(uFlow.x + off + 0.5);
    vec3 c1 = texture(sTD2DInputs[0], uv - dir * (t1 - 0.5) * uFlow.y * px).rgb;
    vec3 c2 = texture(sTD2DInputs[0], uv - dir * (t2 - 0.5) * uFlow.y * px).rgb;
    float w1 = 1.0 - abs(2.0 * t1 - 1.0);
    vec3 moved = c1 * w1 + c2 * (1.0 - w1);

    vec3 orig = texture(sTD2DInputs[0], uv).rgb;
    float sky = smoothstep(uFlow.z - 0.04, uFlow.z + 0.04, uv.y);
    float tree = smoothstep(0.02, 0.10, b.g - b.b) * smoothstep(0.38, 0.22, lum(b));  // keep dark green (cypress) still
    fragColor = TDOutputSwizzle(vec4(mix(orig, moved, sky * (1.0 - tree)), 1.0));
}
"""

AUDIO_SCRIPT = '''
# Script CHOP: raw audio in -> bands out (one channel, Gridw samples).
# Also measures timbre, picks the CA rule, detects beats, and decides when
# the CA steps, writing uniforms on "sim".
import numpy as np

N = 2048          # FFT size
FMIN, FMAX = 40.0, 12000.0

# name, birth mask, survive mask   (bit n set = n neighbours)
RULES = {
    'maze':     ('Maze  B3/S12345',          8,   62),
    'life':     ('Life  B3/S23',             8,   12),
    'highlife': ('HighLife  B36/S23',        72,  12),
    'morley':   ('Morley  B368/S245',        328, 52),
    'daynight': ('Day & Night  B3678/S34678', 456, 472),
}
BRIGHTNESS_ORDER = ['maze', 'life', 'highlife', 'morley']

# 5x5 stamps, rows top to bottom
STAMPS = {
    'glider':     ['.#...', '..#..', '###..', '.....', '.....'],
    'lwss':       ['.#..#', '#....', '#...#', '####.', '.....'],
    'rpentomino': ['.##..', '##...', '.#...', '.....', '.....'],
    'ring':       ['###..', '#.#..', '###..', '.....', '.....'],
}

def parse_rule(text):
    """'B36/S23' -> (birth mask, survive mask). Returns None if unreadable."""
    t = text.upper().replace(' ', '')
    if 'B' not in t or 'S' not in t:
        return None
    b_part = t.split('B', 1)[1].split('/')[0].split('S')[0]
    s_part = t.split('S', 1)[1].split('/')[0].split('B')[0]
    if not all(c in '012345678' for c in b_part + s_part):
        return None
    birth = sum(1 << int(c) for c in set(b_part))
    survive = sum(1 << int(c) for c in set(s_part))
    return birth, survive

def stamp_bits(name):
    if name == 'random':
        a = (np.random.rand(5, 5) < 0.45).astype(int)
    else:
        a = np.array([[1 if c == '#' else 0 for c in row] for row in STAMPS[name]])
    a = np.rot90(a, np.random.randint(4))          # random direction
    if np.random.rand() < 0.5:
        a = np.fliplr(a)
    bits = 0
    for y in range(5):
        for x in range(5):
            if a[y, x]:
                bits |= 1 << (y * 5 + x)
    return bits & 0x7FFF, bits >> 15

def onSetupParameters(scriptOp):
    return

def onPulse(par):
    return

def _choose_rule(st, P, cent, flat, rms, now):
    mode = P.Rulemode.eval()
    if mode != 'auto':
        return mode
    cur = st.get('rule', 'life')
    if cur not in BRIGHTNESS_ORDER and cur != 'daynight':
        cur = 'life'
    if rms < 0.003:                      # silence: keep the current rule
        return cur
    # brightness, plus extra weight on how it differs from the recent average,
    # so changes within a track are exaggerated
    mu = st.get('cmu', cent) * 0.99 + cent * 0.01
    st['cmu'] = mu
    score = cent + 0.6 * (cent - mu) - float(P.Brightshift)
    if flat > float(P.Noiselevel):
        cand = 'daynight'
    else:
        cand = BRIGHTNESS_ORDER[0 if score < 0.30 else 1 if score < 0.42 else 2 if score < 0.55 else 3]
    # hysteresis: a new rule must hold for a moment before switching
    if cand != st.get('cand'):
        st['cand'], st['cand_t'] = cand, now
    if cand != cur and now - st.get('cand_t', now) >= float(P.Rulehold):
        return cand
    return cur

def onCook(scriptOp):
    # Live audio puts this CHOP in time-slice mode, which would stop it from
    # outputting one sample per frequency band. Switch that off first.
    if getattr(scriptOp, 'isTimeSlice', False):
        scriptOp.isTimeSlice = False
    comp = scriptOp.parent()
    P = comp.par
    W = max(16, int(P.Gridw))
    st = scriptOp.storage
    now = absTime.seconds

    # rolling buffer of the most recent N audio samples
    buf = st.get('buf')
    if buf is None or len(buf) != N:
        buf = np.zeros(N, dtype=np.float32)
    sr = 44100.0
    if scriptOp.inputs and scriptOp.inputs[0].numChans:
        inp = scriptOp.inputs[0]
        sr = float(inp.rate)
        x = inp[0].numpyArray().astype(np.float32)
        if len(x) >= N:
            buf = x[-N:].copy()
        elif len(x):
            buf = np.concatenate([buf[len(x):], x])
    st['buf'] = buf
    rms = float(np.sqrt(np.mean(buf ** 2)))

    mag = np.abs(np.fft.rfft(buf * np.hanning(N))) / (N / 4.0)
    freqs = np.fft.rfftfreq(N, 1.0 / sr)

    # ---- timbre features ----
    m = (freqs >= FMIN) & (freqs <= FMAX)
    pw = mag[m] ** 2 + 1e-12
    lf = np.log2(freqs[m])
    cent_raw = float((pw * lf).sum() / pw.sum())
    cent_raw = (cent_raw - np.log2(FMIN)) / (np.log2(FMAX) - np.log2(FMIN))
    cent = st.get('cent', cent_raw) * 0.8 + cent_raw * 0.2
    st['cent'] = cent
    flat = float(np.exp(np.mean(np.log(pw))) / np.mean(pw))
    flat = st.get('flat', flat) * 0.85 + flat * 0.15
    st['flat'] = flat

    # ---- bands, one per grid column ----
    v = np.clip((20.0 * np.log10(mag + 1e-9) + 90.0) / 65.0, 0.0, 1.0)
    hz = sr / N
    edges = FMIN * (FMAX / FMIN) ** (np.arange(W + 1) / W)
    lo = np.minimum((edges[:-1] / hz).astype(int), len(v) - 1)
    hi = np.maximum(lo, np.minimum((edges[1:] / hz).astype(int), len(v) - 1))
    raw = np.array([v[a:b + 1].max() for a, b in zip(lo, hi)], dtype=np.float32)

    prev = st.get('prev')
    if prev is None or len(prev) != W:
        prev = raw.copy()
    sm = prev * 0.5 + raw * 0.5
    st['prev'] = sm

    # per-band slow average -> "what just changed" (contrast)
    mean = st.get('mean')
    if mean is None or len(mean) != W:
        mean = sm.copy()
    mean = mean * 0.985 + sm * 0.015
    st['mean'] = mean
    novelty = np.clip((sm - mean) * 4.0, 0.0, 1.0)

    # overall loudness normalization
    peak = max(st.get('peak', 0.3) * 0.995, float(sm.max()), 0.15)
    st['peak'] = peak
    level = sm / peak

    C = float(P.Contrast)
    bands = np.clip(((1.0 - C) * level + C * novelty) * float(P.Gain), 0.0, 1.0).astype(np.float32)

    # ---- beat detection on the lowest 18% of bands ----
    nl = max(1, int(W * 0.18))
    e = float(sm[:nl].mean())
    avg = st.get('avg', 0.0) * 0.96 + e * 0.04
    st['avg'] = avg
    beat = e > avg * 1.25 and e > 0.2 and now - st.get('lastbeat', -1.0) > 0.18
    if beat:
        st['lastbeat'] = now

    # ---- rule ----
    rule = _choose_rule(st, P, cent, flat, rms, now)
    if rule == 'custom':
        txt = str(P.Customrule.eval())
        parsed = parse_rule(txt)
        if parsed:
            name, birth, survive = 'Custom  ' + txt.upper().replace(' ', ''), parsed[0], parsed[1]
        else:
            name, birth, survive = 'Custom rule not readable, using Life', 8, 12
    else:
        if rule not in RULES:
            rule = 'life'
        name, birth, survive = RULES[rule]
    if name != st.get('rulename'):
        st['rulename'] = name
        st['rule'] = rule
        label = comp.op('label')
        if label is not None:
            label.par.text = name

    # ---- stamps: queue on beat (or button), draw one per frame ----
    trig = P.Stamptrigger.eval()
    if (trig == 'beat' and beat) or st.pop('stampnow', 0):
        st['queue'] = min(16, st.get('queue', 0) + int(P.Stampcount))
    stamp = (0, 0, 0, 0)
    if st.get('queue', 0) > 0 and P.Stamp.eval() != 'none':
        st['queue'] -= 1
        cx = int(np.argmax(novelty)) if novelty.max() > 0.05 else np.random.randint(W)
        cy = np.random.randint(max(1, int(P.Gridh)))
        z, w = stamp_bits(P.Stamp.eval())
        stamp = (cx, cy, z, w)
    elif P.Stamp.eval() == 'none':
        st['queue'] = 0
    decay = 0.6 + 0.38 * float(P.Traillength)

    # ---- when should the CA advance one generation? ----
    dt = min(0.1, max(0.0, now - st.get('t', now)))
    st['t'] = now
    mode = P.Stepmode.eval()
    step = 0
    if mode == 'frame':
        step = 1
    elif mode == 'beat':
        step = 1 if beat else 0
    else:
        acc = st.get('acc', 0.0) + dt
        per = 1.0 / max(1.0, float(P.Stepspersec))
        if acc >= per:
            step = 1
            acc = acc % per
        st['acc'] = acc

    sim = comp.op('sim')
    if sim is not None:
        sim.par.vec3valuex = step
        sim.par.vec4valuex = st.pop('clear', 0)
        sim.par.vec4valuey = st.pop('rand', 0)
        sim.par.vec4valuez = 1 if P.Pause else 0
        sim.par.vec5valuex = birth
        sim.par.vec5valuey = survive
        sim.par.vec5valuez = decay
        sim.par.vec6valuex, sim.par.vec6valuey = stamp[0], stamp[1]
        sim.par.vec6valuez, sim.par.vec6valuew = stamp[2], stamp[3]

    # ---- wave background motion ----
    react = float(P.Wavereact)
    wl = st.get('wlevel', 0.0) * 0.85 + min(1.0, float(level.mean()) * 2.5) * 0.15
    st['wlevel'] = wl
    pulse = 1.0 if beat else st.get('wpulse', 0.0) * 0.88
    st['wpulse'] = pulse
    phase = st.get('wphase', 0.0) + dt * float(P.Wavespeed) * (0.4 + 3.0 * wl * react)
    phase = phase % (8.0 * np.pi)      # wraps without a visible jump
    st['wphase'] = phase
    disp = comp.op('display')
    if disp is not None:
        disp.par.vec5valuex = phase
        disp.par.vec5valuey = wl * react
        disp.par.vec5valuez = pulse * react
        disp.par.vec3valuew = pulse * float(P.Starpulse)
    flow = comp.op('paint_flow')
    if flow is not None:
        fphase = st.get('fphase', 0.0) + dt * float(P.Flowspeed) * (0.1 + 1.2 * wl * float(P.Flowreact))
        if beat:
            fphase += 0.02 * float(P.Flowreact)        # a small push forward on each beat
        st['fphase'] = fphase % 1000.0
        flow.par.vec0valuex = st['fphase']

    feats = comp.op('features')
    if feats is not None:
        for i, val in enumerate((round(cent, 3), round(flat, 3), round(rms, 4), 1 if beat else 0)):
            p = getattr(feats.par, 'const%dvalue' % i, None) or getattr(feats.par, 'value%d' % i, None)
            if p is not None:
                p.val = val

    scriptOp.clear()
    scriptOp.numSamples = W
    ch = scriptOp.appendChan('band')
    ch.vals = bands.tolist()
    return
'''

PAREXEC_SCRIPT = '''
# Handles the Clear and Random buttons on the Sound CA page.
def onPulse(par):
    s = op('audio').storage
    if par.name == 'Clear':
        s['clear'] = 1
    elif par.name == 'Random':
        s['rand'] = 1
    elif par.name == 'Stampnow':
        s['stampnow'] = 1
    return
'''


def build():
    root = op('/project1') or op('/')
    old = root.op('sound_ca')
    if old is not None:
        old.destroy()
    base = root.create(baseCOMP, 'sound_ca')

    # ---------- custom parameters (three pages) ----------
    pages = {n: base.appendCustomPage(n) for n in ('Sound CA', 'Patterns', 'Colors', 'Background', 'Painting')}

    def fpar(pg, name, label, val, lo, hi):
        p = pages[pg].appendFloat(name, label=label)[0]
        p.default = val; p.val = val; p.normMin = lo; p.normMax = hi
        return p

    def ipar(pg, name, label, val, lo, hi):
        p = pages[pg].appendInt(name, label=label)[0]
        p.default = val; p.val = val; p.normMin = lo; p.normMax = hi
        return p

    def menu(pg, name, label, names, labels, val):
        p = pages[pg].appendMenu(name, label=label)[0]
        p.menuNames = names; p.menuLabels = labels
        p.default = val; p.val = val
        return p

    def toggle(pg, name, label, val):
        t = pages[pg].appendToggle(name, label=label)[0]
        t.default = val; t.val = val

    def rgb(pg, name, label, vals):
        grp = pages[pg].appendRGB(name, label=label)
        for p, v in zip(grp, vals):
            p.default = v; p.val = v

    # Sound CA page: input and timing
    S = 'Sound CA'
    menu(S, 'Source', 'Sound source', ['mic', 'file'], ['Microphone', 'Audio file'], 'mic')
    pages[S].appendFile('Audiofile', label='Audio file')
    fpar(S, 'Threshold', 'Threshold', 0.35, 0.0, 0.9)
    fpar(S, 'Seedrate', 'Seed rate', 0.04, 0.0, 0.15)
    fpar(S, 'Gain', 'Input gain', 1.2, 0.5, 3.0)
    fpar(S, 'Contrast', 'Change vs loudness', 0.7, 0.0, 1.0)
    menu(S, 'Stepmode', 'Step mode', ['rate', 'beat', 'frame'],
         ['Fixed rate', 'Step on beat', 'Every frame'], 'rate')
    fpar(S, 'Stepspersec', 'Steps per second', 12.0, 1.0, 60.0)
    ipar(S, 'Gridw', 'Grid width (cells)', 320, 32, 1024)
    ipar(S, 'Gridh', 'Grid height (cells)', 180, 18, 576)
    ipar(S, 'Outw', 'Output width (px)', 1920, 320, 3840)
    ipar(S, 'Outh', 'Output height (px)', 1080, 180, 2160)
    toggle(S, 'Pause', 'Pause', 0)
    pages[S].appendPulse('Clear', label='Clear')
    pages[S].appendPulse('Random', label='Random')

    # Patterns page: rules and stamps
    T = 'Patterns'
    menu(T, 'Rulemode', 'Rule',
         ['auto', 'maze', 'life', 'highlife', 'morley', 'daynight', 'custom'],
         ['Auto (follow the sound)', 'Maze', 'Life', 'HighLife', 'Morley', 'Day & Night',
          'Custom (type below)'], 'auto')
    cr = pages[T].appendStr('Customrule', label='Custom rule (B.../S...)')[0]
    cr.default = 'B36/S23'; cr.val = 'B36/S23'
    fpar(T, 'Rulehold', 'Rule hold (sec)', 0.6, 0.0, 3.0)
    fpar(T, 'Brightshift', 'Brightness offset', 0.0, -0.3, 0.3)
    fpar(T, 'Noiselevel', 'Noise -> Day & Night', 0.35, 0.05, 1.0)
    menu(T, 'Stamp', 'Stamp pattern', ['none', 'glider', 'lwss', 'rpentomino', 'ring', 'random'],
         ['None', 'Glider', 'Spaceship (LWSS)', 'R-pentomino', 'Ring', 'Random blob'], 'glider')
    menu(T, 'Stamptrigger', 'Stamp when', ['beat', 'manual'], ['On every beat', 'Only with button'], 'beat')
    ipar(T, 'Stampcount', 'Stamps per trigger', 1, 1, 8)
    pages[T].appendPulse('Stampnow', label='Stamp now')
    toggle(T, 'Showrule', 'Show rule name', 1)

    # Colors page
    C = 'Colors'
    menu(C, 'Palette', 'Palette', ['spectrum', 'fire', 'ocean', 'neon', 'custom', 'single'],
         ['Spectrum', 'Fire', 'Ocean', 'Neon', 'Custom (A to B)', 'Single color (A)'], 'spectrum')
    fpar(C, 'Hueshift', 'Hue shift', 0.0, 0.0, 1.0)
    fpar(C, 'Saturation', 'Saturation', 1.0, 0.0, 2.0)
    fpar(C, 'Brightness', 'Brightness', 1.0, 0.3, 2.0)
    rgb(C, 'Colora', 'Color A (bass)', (1.0, 0.35, 0.2))
    rgb(C, 'Colorb', 'Color B (treble)', (0.2, 0.6, 1.0))
    rgb(C, 'Background', 'Background', (0.008, 0.02, 0.06))
    toggle(C, 'Trails', 'Trails', 1)
    fpar(C, 'Traillength', 'Trail length', 0.8, 0.0, 1.0)
    toggle(C, 'Spectrum', 'Spectrum strip', 1)
    menu(C, 'Cellcolors', 'Cell colors', ['palette', 'painting'],
         ['From palette', 'From painting'], 'palette')
    fpar(C, 'Cellopacity', 'Cell opacity', 1.0, 0.0, 1.0)

    # Background page: sound-driven waves
    B = 'Background'
    menu(B, 'Bgmode', 'Background', ['waves', 'painting', 'plain'],
         ['Sound waves', 'Painting (see Painting page)', 'Plain color'], 'waves')
    toggle(B, 'Waves', 'Wave background', 1)
    rgb(B, 'Wavecolor', 'Wave color', (0.15, 0.45, 1.0))
    fpar(B, 'Waveintensity', 'Wave brightness', 0.8, 0.0, 2.0)
    ipar(B, 'Wavelayers', 'Number of waves', 5, 1, 12)
    fpar(B, 'Waviness', 'Waviness', 1.5, 0.2, 5.0)
    fpar(B, 'Wavespeed', 'Wave speed', 1.0, 0.0, 4.0)
    fpar(B, 'Wavereact', 'Reaction to sound', 1.0, 0.0, 3.0)
    fpar(B, 'Waveshape', 'Follow spectrum', 0.6, 0.0, 2.0)

    # Painting page: a picture whose sky swirls with the sound
    A = 'Painting'
    pages[A].appendFile('Painting', label='Image file')
    fpar(A, 'Skyline', 'Skyline (moving above)', 0.33, 0.0, 1.0)
    fpar(A, 'Flowspeed', 'Swirl speed', 1.0, 0.0, 4.0)
    fpar(A, 'Flowreact', 'Swirl reaction to sound', 1.0, 0.0, 3.0)
    fpar(A, 'Flowlength', 'Stroke slide length (px)', 40.0, 0.0, 150.0)
    fpar(A, 'Wind', 'Wind (drift right)', 0.15, -1.0, 1.0)
    fpar(A, 'Starpulse', 'Star pulse on beats', 1.0, 0.0, 3.0)
    fpar(A, 'Shimmer', 'Shimmer with spectrum', 0.4, 0.0, 1.5)

    # ---------- helpers: keep going if one setting is missing in this TouchDesigner version ----------
    problems = []

    def make(optype, name, x, y):
        o = base.create(optype, name)
        o.nodeX, o.nodeY = x, y
        return o

    def setp(o, name, value=None, expr=None):
        p = getattr(o.par, name, None)
        if p is None:
            problems.append('%s: this TouchDesigner has no parameter "%s"' % (o.name, name))
            return
        try:
            if expr is not None:
                p.expr = expr
            else:
                p.val = value
        except Exception as e:
            problems.append('%s.%s: %s' % (o.name, name, e))

    def wire(dst, idx, src):
        try:
            dst.inputConnectors[idx].connect(src)
        except Exception as e:
            problems.append('connect %s -> %s input %d: %s' % (src.name, dst.name, idx, e))

    def uniform_slots(glsl, n):
        try:  # newer TouchDesigner builds use a sequence for uniforms
            glsl.seq.vec.numBlocks = n
        except Exception:
            pass

    def uniform(glsl, i, name, **comps):
        setp(glsl, 'vec%dname' % i, name)
        for c, v in comps.items():
            if isinstance(v, str):
                setp(glsl, 'vec%dvalue%s' % (i, c), expr=v)
            else:
                setp(glsl, 'vec%dvalue%s' % (i, c), v)

    def section(title):
        print('  building:', title)

    # ---------- audio (CHOPs) ----------
    section('audio input')
    mic = make(audiodeviceinCHOP, 'mic', -800, 300)
    afile = make(audiofileinCHOP, 'audiofile', -800, 150)
    setp(afile, 'file', expr="parent().par.Audiofile")
    sw = make(switchCHOP, 'source', -600, 220)
    wire(sw, 0, mic)
    wire(sw, 1, afile)
    setp(sw, 'index', expr="0 if parent().par.Source.eval() == 'mic' else 1")

    # play the audio file through the speakers (silent for the mic, to avoid feedback)
    mon = make(mathCHOP, 'monitor', -600, 60)
    wire(mon, 0, afile)
    setp(mon, 'gain', expr="1 if parent().par.Source.eval() == 'file' else 0")
    dout = make(audiodeviceoutCHOP, 'speakers', -400, 60)
    wire(dout, 0, mon)

    section('sound analysis')
    # live readout of the sound features (view this node to tune thresholds)
    feats = make(constantCHOP, 'features', -400, 380)
    try:
        feats.seq.const.numBlocks = 4
    except Exception:
        pass
    for i, n in enumerate(['brightness', 'noisiness', 'level', 'beat']):
        if getattr(feats.par, 'const%dname' % i, None) is not None:
            setp(feats, 'const%dname' % i, n)
        else:
            setp(feats, 'name%d' % i, n)

    cb = make(textDAT, 'audio_script', -400, 520)
    cb.text = AUDIO_SCRIPT
    audio = make(scriptCHOP, 'audio', -400, 220)
    setp(audio, 'callbacks', cb.name)
    if getattr(audio.par, 'timeslice', None) is not None:
        setp(audio, 'timeslice', False)
    wire(audio, 0, sw)
    bands = make(choptoTOP, 'bands', -200, 220)
    setp(bands, 'chop', audio.name)

    # ---------- CA (TOPs) ----------
    section('cellular automaton')
    start = make(constantTOP, 'start', -400, -150)
    setp(start, 'outputresolution', 'custom')
    setp(start, 'resolutionw', expr="parent().par.Gridw")
    setp(start, 'resolutionh', expr="parent().par.Gridh")
    for c in ('colorr', 'colorg', 'colorb'):
        if getattr(start.par, c, None) is not None:
            setp(start, c, 0)
    fb = make(feedbackTOP, 'feedback', -200, -150)
    wire(fb, 0, start)

    simdat = make(textDAT, 'sim_pixel', 0, -320)
    simdat.text = SIM_SHADER
    sim = make(glslTOP, 'sim', 0, -150)
    setp(sim, 'pixeldat', simdat.name)
    wire(sim, 0, fb)
    wire(sim, 1, bands)
    setp(fb, 'top', sim.name)
    uniform_slots(sim, 7)
    uniform(sim, 0, 'uFrame', x="absTime.frame % 4096")
    uniform(sim, 1, 'uThresh', x="parent().par.Threshold")
    uniform(sim, 2, 'uSeed', x="parent().par.Seedrate")
    uniform(sim, 3, 'uStep', x=0)
    uniform(sim, 4, 'uFlags')
    uniform(sim, 5, 'uRule', x=8, y=12, z=0.9)
    uniform(sim, 6, 'uStamp')
    simout = make(nullTOP, 'sim_out', 200, -150)
    wire(simout, 0, sim)

    # painting chain: file -> fit to frame -> blur (for stroke directions) -> swirling sky
    section('painting background')
    pin = make(moviefileinTOP, 'painting_file', -400, -500)
    setp(pin, 'file', expr="parent().par.Painting")
    fitdat = make(textDAT, 'fit_pixel', -200, -650)
    fitdat.text = FIT_SHADER
    pfit = make(glslTOP, 'painting_fit', -200, -500)
    setp(pfit, 'pixeldat', fitdat.name)
    wire(pfit, 0, pin)
    setp(pfit, 'outputresolution', 'custom')
    setp(pfit, 'resolutionw', expr="parent().par.Outw")
    setp(pfit, 'resolutionh', expr="parent().par.Outh")
    pblur = make(blurTOP, 'painting_blur', 0, -650)
    wire(pblur, 0, pfit)
    if getattr(pblur.par, 'size', None) is not None:
        setp(pblur, 'size', 24)
    flowdat = make(textDAT, 'flow_pixel', 200, -650)
    flowdat.text = FLOW_SHADER
    pflow = make(glslTOP, 'paint_flow', 200, -500)
    setp(pflow, 'pixeldat', flowdat.name)
    wire(pflow, 0, pfit)
    wire(pflow, 1, pblur)
    uniform_slots(pflow, 1)
    uniform(pflow, 0, 'uFlow', x=0.2, y="parent().par.Flowlength",
            z="parent().par.Skyline", w="parent().par.Wind")

    # final image (8 uniform slots, fits every TouchDesigner version)
    section('display')
    dispdat = make(textDAT, 'display_pixel', 400, -320)
    dispdat.text = DISPLAY_SHADER
    disp = make(glslTOP, 'display', 400, -150)
    setp(disp, 'pixeldat', dispdat.name)
    wire(disp, 0, simout)
    wire(disp, 1, bands)
    wire(disp, 2, pflow)
    setp(disp, 'outputresolution', 'custom')
    setp(disp, 'resolutionw', expr="parent().par.Outw")
    setp(disp, 'resolutionh', expr="parent().par.Outh")
    uniform_slots(disp, 8)
    P_ = "parent().par."
    uniform(disp, 0, 'uView', x=P_ + "Trails", y=P_ + "Spectrum", z=P_ + "Cellopacity", w=P_ + "Cellcolors.menuIndex")
    uniform(disp, 1, 'uPal', x=P_ + "Palette.menuIndex", y=P_ + "Hueshift", z=P_ + "Saturation", w=P_ + "Brightness")
    uniform(disp, 2, 'uColA', x=P_ + "Colorar", y=P_ + "Colorag", z=P_ + "Colorab", w=P_ + "Bgmode.menuIndex")
    uniform(disp, 3, 'uColB', x=P_ + "Colorbr", y=P_ + "Colorbg", z=P_ + "Colorbb", w=0)   # w = star pulse, set by the audio script
    uniform(disp, 4, 'uBg', x=P_ + "Backgroundr", y=P_ + "Backgroundg", z=P_ + "Backgroundb", w=P_ + "Shimmer")
    uniform(disp, 5, 'uWave', w=P_ + "Waves")                                             # x,y,z set by the audio script
    uniform(disp, 6, 'uWave2', x=P_ + "Wavecolorr", y=P_ + "Wavecolorg", z=P_ + "Wavecolorb", w=P_ + "Waveintensity")
    uniform(disp, 7, 'uWave3', x=P_ + "Wavelayers", y=P_ + "Waviness", z=P_ + "Waveshape")

    # rule name label over the image
    section('label and output')
    label = make(textTOP, 'label', 400, 0)
    setp(label, 'text', 'Life  B3/S23')
    for parname, val in [('outputresolution', 'custom'), ('alignx', 'left'), ('aligny', 'top'),
                         ('bgalpha', 0), ('fontsizex', 28), ('positionx', 30), ('positiony', -30)]:
        if getattr(label.par, parname, None) is not None:
            setp(label, parname, val)
    if getattr(label.par, 'resolutionw', None) is not None:
        setp(label, 'resolutionw', expr="parent().par.Outw")
        setp(label, 'resolutionh', expr="parent().par.Outh")
    over = make(overTOP, 'with_label', 600, -250)
    wire(over, 0, label)
    wire(over, 1, disp)
    lsw = make(switchTOP, 'label_switch', 800, -150)
    wire(lsw, 0, disp)
    wire(lsw, 1, over)
    setp(lsw, 'index', expr="1 if parent().par.Showrule else 0")
    out = make(outTOP, 'out1', 1000, -150)
    wire(out, 0, lsw)

    # ---------- buttons + big-screen window ----------
    section('buttons and window')
    pe = make(parameterexecuteDAT, 'buttons', 0, 400)
    pe.text = PAREXEC_SCRIPT
    setp(pe, 'op', base.path)
    setp(pe, 'pars', 'Clear Random Stampnow')
    if getattr(pe.par, 'onpulse', None) is not None:
        setp(pe, 'onpulse', True)
    win = make(windowCOMP, 'stage_window', 1000, 100)
    setp(win, 'winop', lsw.path)

    # ---------- shader diagnostics: one Info DAT per GLSL TOP ----------
    section('shader diagnostics')
    for i, g in enumerate([sim, pfit, pflow, disp]):
        info = make(infoDAT, 'info_' + g.name, 1300, -650 + i * 150)
        setp(info, 'op', g.name)

    # ---------- report ----------
    if problems:
        print('sound_ca v5.3 built with %d warning(s):' % len(problems))
        for p in problems:
            print('   -', p)
    else:
        print('sound_ca v5.3 built at', base.path, 'with no problems.')
    print('Right-click sound_ca > Save Component .tox to export.')
    try:  # after things have cooked for a second, list node errors and shader compile errors
        run("b = op(args[0])\n"
            "errs = [(c.name, c.errors()) for c in b.findChildren(depth=1) if c.errors()]\n"
            "print('sound_ca node check:', 'no errors' if not errs else '')\n"
            "[print('   -', n, ':', e) for n, e in errs]\n"
            "for name in ('sim', 'painting_fit', 'paint_flow', 'display'):\n"
            "    info = b.op('info_' + name)\n"
            "    txt = info.text if info is not None else ''\n"
            "    bad = [l for l in txt.splitlines() if 'ERROR' in l.upper()]\n"
            "    print('shader', name + ':', 'compiled OK' if not bad else '')\n"
            "    [print('     ', l) for l in bad[:6]]",
            base.path, delayFrames=60)
    except Exception:
        pass
    return base

build()
