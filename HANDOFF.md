# Handoff: Bio game of NODE

Context for an engineer or agent taking over. Read `README.md` first for the overview. This file covers the state, the constraints and the gotchas that aren't obvious from the code.

## 1. What we're building, and for whom

- **Event.** NODE Foundation's *Human in the Loop* creative hackathon, Palo Alto, Dec 4–6 2026.
  - Space: Exhibition 2, Track 3 (Interactive Experiences).
  - Surfaces: a projector wall at 8640×2160 and two floor LED pools at 1600×1600 each.
  - Test card: https://nodefoundation.com/space/pixelmap/8640x2160 (32×8 grid, cells A1–H32, corners TL/TR/BL/BR).
- **Concept, "Bio game of NODE".**
  - The pools are petri dishes. Two iPads in front of the pools (mic + camera) feed each pool.
  - A central touchscreen is a "god mode" climate controller.
  - The hosted `vercel/` kiosk offers species, four visitor faders plus Zoom, and a microscope pad (drag pans, pinch or Zoom looks closer, hold attracts). Long-press the NODE logo for god mode; each .tox polls every 0.5 s.
  - Each pool reads its own iPad over NDI (`iPad 1` / `iPad 2` by default; set in *NDI source 1 contains*).
  - Patterns grow in the pools, flow up onto the wall and collide there.
  - A generative drone is driven by each pool's cell density.
  - The full brief is in the team's prompt, summarized in README.
- **Team requirements so far:**
  - **One .tox** for everything, to keep it simple.
  - **Video must never be stretched or cropped.** Contain-fit it and fill the leftover space with graphics.
  - **A small "proof of input" square in the center of the wall** (camera + audio level per pool).
  - **Each pool reads its own iPad over NDI.**

## 2. How NODE runs submissions (confirmed so far)

- **Submission format.** A `.tox` of NODE's `template` COMP (right-click `template` → *Save Component .tox…*).
  - We can **upload repeatedly** to test on the real system.
  - The organizers confirmed their engine **can receive NDI and OSC**.
  - The laptop and the playback machine are on the **same network**, possibly Wi-Fi only.
- **The .tox runs inside a TouchEngine (Engine COMP)** on NODE's machine, not on ours. Local Video Device In / Audio Device In inside the .tox would use *their* hardware, which is why all inputs arrive over NDI and OSC.
- **Template rules** (from the template's annotation):
  - Only change things inside `template/custom_content`.
  - **Do not change the output nodes** (`out_1` TOP = video, `out_4` CHOP = audio, `out_3` = fps, `out_2` DAT).
  - Resolution comes in through the `params` In CHOP → `null1` → `custom_content/resolution`. Note: channel 0 is literally named `1920` (a template quirk), so read it by index: `op('../resolution')[0]`, `[1]`.
  - `template/default_resolution` is set to 8640×2160.
  - Logging: the template's extension `Log()` (promoted on `template`) appends to `template/log`, and NODE forwards it to their app log.
- **Unknown, and the top open question:** how one .tox drives three surfaces.
  - It's either loaded once per surface (each instance gets its own resolution through `params`), or one output gets mapped across all three.
  - The `[bio]` log lines from the next upload answer this (see §6).

## 3. What's in the network now

### `/template/custom_content/ca` (the submission)

- **The world:** one Gray-Scott reaction-diffusion field at `Simw`×`Simw/2` (default 1280×640), rgba32float.
  - World coordinates are 4×2 units.
  - The wall is at y ∈ [1,2].
  - Pool 1 is at x ∈ [0.5,1.5], y ∈ [0,1]; pool 2 at x ∈ [2.5,3.5], y ∈ [0,1].
  - The bridge corridor is x ∈ [1.5,2.5], |y−0.5| < 0.12 (habitat = `Bridge`). Everything else in y < 1 is dead space.
  - Each pool's top edge touches the bottom of the wall.
- **Channels:** R = U, G = V (the living matter), B = species dye (0 = pool 1/orange, 1 = pool 2/blue), A = energy glow.
- **Chain:** `init` → `world_fb` (Feedback) → `inject` (inputs, once per frame) → `step1`…`step8` (advection + RD; `world_fb.par.top` = `step8`) → `world` (Null).
  - `display` renders this surface's window of `world`, plus the proof-of-input square, into `out1`.
  - `density` (1×1, rgb = average V in pool 1, pool 2, wall) → `dens` CHOP → `drone_l`/`drone_r` sine oscillators → `drone` (merge) → `out2`.
- **Surface selection:** the `surface` text DAT (`name()`, `rect()`, `showinputs()`) reads the *Surface* parameter: auto/wall/pool1/pool2/atlas.
  - `auto` means aspect > 1.5 → wall, otherwise pool1.
  - So in auto mode, **pool 2 can never be auto-detected**.
- **Inputs:** `ndi_in1`/`ndi_in2` (NDI In TOP) → `cam1`/`cam2` (a switch to black when width ≤ 160; NDI's placeholder is 128×128).
  - Each pool keeps the level → lag → gain chain and adds low/high band levels plus a fast RMS path. A 25 s room baseline is subtracted before voice drives drops; tone maps the low/high ratio to palette luminance and cell shape; transients trigger drop bursts and a cell pulse.
  - Pools send voice, tone and cumulative hit counters to the wall via `audio_out` at 30 Hz; `Audiohost` / `Audioport` default to `127.0.0.1:7003`. The wall uses max voice, voice-weighted tone and counter increments as hits.
- `ndi_pick` (Execute DAT) keeps each NDI In on the source whose name contains *Ndisource1/2*; pool defaults are `iPad 1` and `iPad 2`.
- *Ndiextraips* holds sender IPs as a fallback when mDNS discovery is blocked.
- **OSC:** `osc_in` on port *Oscport* (7001) → `osc_exec` sets the `ca` parameter of the same name (raw values; pulses fire on > 0.5). `reset_exec`: `Reset` → `world_fb.resetpulse`.
- **Logging:** `logger` (Execute DAT) writes `[bio] resolution/surface/ndi_sources/ndi_in1/ndi_in2/osc` lines through the template's `Log()` whenever a value changes. It checks every 60 frames.
- **Shaders:** live in text DATs: `init_frag`, `inject_frag`, `step_frag`, `display_frag`, `density_frag`. Uniforms are on each GLSL TOP's Vectors page and are mostly Python expressions on `ca`'s parameters.

### `/node_mvp` (laptop rig, not submitted)

- **Inputs:** `cam` (Video Device In) and `audio_in` (Audio Device In, rate mode automatic).
  - `cam_ndi` (1280×720) → `ndi_out` (NDI name = *Ndiname*, audio embedded through the `audiochop` parameter).
- **Controls:** the `controls` COMP holds the god-mode and input parameters, with the same names as on `ca`.
  - `ctrl_params` (Parameter CHOP, all parameters except Showid and Spectrumgain) → `osc_out` → *Enginehost*:*Engineport*.
  - **Enginehost is still 127.0.0.1.** It needs the playback machine's IP from the organizers.
  - `osc_in` on port 7000 (with `osc_exec`) takes TouchOSC input, 0–1 values mapped to each parameter's range.
- **Previews:** `tox_preview` (Select of `/template/out_1`) → `out_big` (2160×540, with a 32×8 grid overlay).
  - `out_small1` = camera check (pixels above threshold tinted green). `out_small2` = audio spectrum + level.
- **Windows and panel:**
  - Window COMPs `win_big`, `win_small1`, `win_small2` and `win_panel`, controlled by `win_ctrl`.
  - *Test mode* gives small windowed previews; otherwise windows go fullscreen on the *…mon* display indices.
  - `panel` (Container) holds a status line, three thumbnails and `controls_ui` (a Parameter COMP showing `controls`).
- **`ndi_scan`** (NDI DAT) lists visible NDI sources.
- **`/engine_test`** (Engine COMP) was used to load an exported .tox locally, the same way NODE does. It's currently unloaded with cooking off.
  - **Port clash:** when you turn it on, set `/template/custom_content/ca/osc_in` inactive, because both bind 7001.
- **`/tdmcp_bridge`** is the Web Server DAT (port 9980) that lets an AI assistant drive TD (see §5).

### Verified working (Dec 4, about 9–10 pm)

- Local NDI loopback works: the template received the laptop stream at 1280×720 with audio.
- OSC laptop → template works on 127.0.0.1:7001.
- An Engine COMP loading an exported .tox got NDI video and OSC control. This was with v1/v2, which used the same input chain v3 uses.
- In v3:
  - The world grows in both pools and flows up into the wall area.
  - The proof square renders.
  - The drone CHOP reaches `custom_content/out2`.
  - No cook errors.
- Laptop performance: about 20 fps with the in-project template rendering the full 8640×2160 wall. NODE's machine is expected to be faster. If needed, lower `Simw` or the step count (`STEPS` in `build_bio.py`).
- **Not yet verified on NODE's real system:** v3 hasn't been uploaded yet.

## 4. Build scripts (source of truth)

`scripts/` rebuilds the network. Run them in order in the TouchDesigner Textport with `exec(open('<abs path>').read())`:

`build_node_mvp.py` → `build_ndi.py` → `build_exhibition2.py` → `build_tox_v2.py` → `build_bio.py`

- Each script is idempotent for what it owns: it destroys and recreates its nodes.
- `build_bio.py` rebuilds `ca` from scratch. It keeps *Ndiextraips*/*Oscport* and rebuilds the laptop's `controls` parameters.
- **Keep scripts and the live network in sync.** If you fix something live in TD, patch the script too.
- The committed `.toe` (`touchdesigner/node_mvp.toe`) is the state after all five scripts. On the user's Mac the working copies are `~/Downloads/node_mvp.N.toe` (TD auto-increments) and the scripts in `~/tdmcp-bridge/`.

## 5. Environment and gotchas (learned the hard way)

**Environment:** TouchDesigner **2025.32460**, macOS (Apple-silicon MacBook Air), **Non-Commercial** license.
- NDI In/Out, Audio NDI and the Engine COMP all work on this license.
- Rendering 8640×2160 works.

**Running Python in TD:**
- **tdmcp bridge setup.** In the Textport:
  `from importlib import import_module as _im; import sys; sys.path.insert(0,'/Users/roshannadhani/tdmcp-bridge/modules'); _im('mcp.install').run(modules_dir='/Users/roshannadhani/tdmcp-bridge/modules')`
- Arbitrary exec is off by default. Enable it with `import os; os.environ['TDMCP_BRIDGE_ALLOW_EXEC']='1'` and set it back to `'0'` afterwards. **It listens on all interfaces**, so on venue Wi-Fi anyone on the network could run code.
- **Exec namespace:** in the bridge's exec, `ParMode` and the bare op classes aren't defined. Use `import td; td.glslTOP` and `type(p.mode).EXPRESSION`. In the Textport they're global.

**Operators:**
- **GLSL TOP uniforms** are a sequence: set `g.seq.vec.numBlocks = N`, then `vec{i}name` and `vec{i}value{x,y,z,w}`.
- **CHOP to TOP** gives a mono texture, and GLSL TOPs downstream inherit that format, which comes out grayscale. Set `format = 'rgba8fixed'` explicitly.
- **Window COMP:** the monitor parameter is `display` (int), not `monitor`. Use `justifyoffsetto = 'specifydisplay'`, `size` ∈ {automatic, fill, custom, exclusive}, and pulse `winopen`/`winclose`.
- **Audio Oscillator CHOP:** `wavetype` uses `'sin'`, not `'sine'`.
- **Feedback TOP** keeps its old resolution until `resetpulse`. Pulse it after changing sim resolution.
- **COMP outputs:** connect them with `comp.outputConnectors[i].connect(target.inputConnectors[0])`. `inputConnectors[0].connect(comp)` fails.
- **NDI In:** `name` is a menu of discovered sources ("HOST (STREAM)"). `extraips` takes sender IPs.
- **OSC:** the Parameter CHOP names channels by parameter name (`Audiogain`). OSC In maps `/Audiogain` → channel `Audiogain`, and `osc_exec` capitalizes the first letter.

**macOS:**
- Grant TD Camera, Microphone and **Local Network** access in Privacy & Security, or NDI and devices fail silently.
- The first Video Device In reads 128×128 until access is granted.

**Previews:** the bridge's `get_preview` squashes images wider than 4096 px. Check the wall through `/node_mvp/out_big` (2160×540) or set `default_resolution` smaller temporarily. Don't "fix" geometry because of a squashed preview.

## 6. Immediate next steps

1. **Upload `tox/node_bio_v3.tox`** and collect the `[bio]` log lines. Decide from `resolution`/`surface`:
   - **If it's loaded per surface** (8640×2160, 1600×1600, 1600×1600): pool 2 needs to be told apart. Ask NODE whether one .tox per surface is OK (set *Surface* before each export), or whether they can pass an identifier.
   - Each instance runs its own world, so the pools and the wall won't share state. Keep each instance's sim deterministic, or sync state over the network if shared state matters.
   - **If it's one output:** agree on an atlas layout and render `Surface = atlas`, adjusted to their mapping.
2. **Get the playback machine's IP** and set `/node_mvp` → *Enginehost*. Confirm OSC reaches the engine: the `[bio] osc` line should show the channel count rising above 0.
3. Re-check **Ndiextraips** against the iPad sender IPs before each export.

## 7. Roadmap (from the brief, not built yet)

- **Pool inputs:** each iPad sends video + audio over NDI. Set *Ndisource1 contains* to the matching stream name; per-pool audio and video are wired separately.
- **Audio tuning:** tune the low/high thresholds, room subtraction and hit sensitivity against real iPad voices.
- **Camera dominant color → new species/cell types:** sample the average hue per pool camera and inject it into the dye or a new channel.
- **Central touchscreen UI** (the real god-mode panel: sliders and fluid drag). Options:
  - A web page served by TD (Web Server DAT + WebSocket) that sends the same parameter names
  - TouchOSC
  - The laptop `panel`

  Whatever sends, it must target the same parameter names over OSC on port 7001.
- **Audio:** richer drone (harmonics, filter cutoff and reverb controlled from the touchscreen). Avoid feedback: room speakers feeding the pool mics will trigger nutrient bursts.
- **Visual polish** toward the team's mockups: denser coral/maze patterns, more color variation between species, collision highlights on the wall.
- **Performance tuning** for NODE's machine (steps per frame, sim resolution).

## 8. People and preferences

- **Owner:** ro5h (Roshan Nadhani), GitHub `ro5hn`. Iterates fast at the venue and tests by uploading.
- Wants: one .tox, no stretched or cropped video, visible proof of live input, and the concept above.
- Keep changes small and testable between uploads. Say plainly what was verified versus untested.
