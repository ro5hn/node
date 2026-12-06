# Bio game of NODE

Interactive TouchDesigner piece for NODE's *Human in the Loop* hackathon (Exhibition 2, Track 3 – Interactive Experiences).

The two LED pools are petri dishes of living matter. The central touchscreen is a "god mode" climate controller. Patterns grow in the pools, flow up onto the projector wall and collide there.

| Surface | Resolution | Role |
|---|---|---|
| Projector wall | 8640 × 2160 (4:1) | Shared macro-atmosphere where both species meet |
| LED pool 1 | 1600 × 1600 | Petri dish 1 (orange species), fed by iPad 1 |
| LED pool 2 | 1600 × 1600 | Petri dish 2 (blue species), fed by iPad 2 |

## How it works

```
 iPad 1 + iPad 2                               NODE playback machine (TouchEngine)
 ─────────────                                 ───────────────────────────────────
 iPad 1 camera + mic ── NDI ──────────────────▶ pool 1 NDI input (+ Audio NDI)
 iPad 2 camera + mic ── NDI ──────────────────▶ pool 2 NDI input (+ Audio NDI)
                                                       │
                                world (1280×640, 4×2 units) – Gray-Scott RD + advection
                                ┌──────────────── wall (y 1..2) ────────────────┐
                                │                                               │
                                └──[pool 1]────────[bridge]────────[pool 2]─────┘
                                                       │
                                display: this surface's window of the world → out_1
                                drone: pool densities → stereo sine drone → out_4
```

- **The world.** It's one Gray-Scott reaction-diffusion simulation on the GPU (8 steps per frame, rgba32float).
  - The four channels are U, V (the two chemicals), species dye, and energy glow.
  - An upward current (*Gravity*) carries growth from the pools onto the wall.
  - Curl noise (*Swirl*) and drifting feed/kill noise (*Mutation*) keep it alive.
  - The *Bridge* corridor between the pools is closed by default. Opening it lets organisms migrate from pool 1 to pool 2.
- **Inputs, per pool.**
  - Audio volume triggers nutrient bursts.
  - Bright camera pixels and silhouettes seed new growth.
  - Video is never stretched or cropped: it's contain-fit.
- **Proof of input.** A square in the middle of the wall shows both camera feeds and both audio levels. Turn it off with *Show input square*.
- **Surfaces.** Each instance of the .tox renders one window of the world.
  - *Surface* = `auto` picks the wall for wide outputs and pool 1 for square ones.
  - You can also set `wall`, `pool1`, `pool2` or `atlas` (the whole world, for debugging).
- **Logging.** The .tox writes `[bio] …` lines to NODE's app log through the template's `Log()`. They report resolution, surface, NDI sources and connection, and OSC.

## Files

| Path | What |
|---|---|
| `tox/node_bio_v3.tox` | **Current submission**: NODE's `template` COMP with our network in `custom_content/ca` |
| `tox/archive/` | Earlier submissions (v2: Game of Life + contain-fit video) |
| `touchdesigner/node_mvp.toe` | Full dev project: the laptop rig (`/node_mvp`) plus the template being developed (`/template`) |
| `touchdesigner/node_template_original.toe` | NODE's original template, for reference |
| `scripts/` | Python build scripts that generate the networks, in the order below |

Build scripts. Run them inside TouchDesigner in this order, with `exec(open('<path>').read())` in the Textport:

1. `build_node_mvp.py`: builds the laptop rig in `/node_mvp`.
   - Camera and mic inputs, with audio and camera check views
   - Output windows with screen-ID overlays
   - The control panel, with OSC in on port 7000 for TouchOSC
2. `build_ndi.py`: adds NDI out and OSC out to the laptop rig, and the NDI/OSC receivers inside the template.
3. `build_exhibition2.py`: sets the template resolution to 8640×2160 and adds the wall preview with the 32×8 pixel-map grid.
4. `build_tox_v2.py`: makes the video contain-fit, adds the fill graphic, the logging and a unique NDI name.
5. `build_bio.py`: **v3**. Replaces the automaton with the Bio game world and the stereo drone, and swaps in the god-mode controls.

The scripts were written against TouchDesigner 2025.32460 (macOS, Non-Commercial). A few parameters were also tweaked live in TD after a script ran. In each case the script was patched afterwards to match, so re-running the scripts should reproduce the saved `.toe`.

## Running it

**On the laptop** (input station and control panel):

1. Open `touchdesigner/node_mvp.toe`. Allow Camera, Microphone and Local Network access for TouchDesigner in macOS Privacy settings.
2. On `/node_mvp`, Setup page:
   - Set **Engine IP** to the playback machine's IP. That's where OSC controls are sent.
   - **NDI stream name** should match the .tox's *Pool 1/2 NDI source* fields (default `RO5H_CA_CAM`).
3. **Test mode** on + **Open outputs** opens windowed previews. *List monitors* prints the display indices.

**The .tox** (`/template`):

1. On `template/custom_content/ca`, Setup page, set **NDI extra IPs** to the sending laptop's or iPads' IPs on the venue network. This is the fallback when NDI discovery is blocked.
2. Right-click `template` → *Save Component .tox…* and upload it.
3. Read the `[bio]` lines in NODE's log to confirm resolution, surface, NDI and OSC.

### Controls (OSC addresses on port 7001 = parameter names, real values)

| God mode | Range | Inputs | Range |
|---|---|---|---|
| `/Feed` Nutrients | 0.01–0.1 (0.0545) | `/Audiogain` | 0–40 |
| `/Kill` Decay | 0.045–0.07 (0.062) | `/Audioseed` audio → nutrients | 0–1 |
| `/Mutation` | 0–1 | `/Camseed` camera → growth | 0/1 |
| `/Viscosity` | 0–1 | `/Camthresh` | 0–1 |
| `/Gravity` pools → wall | 0–1 | `/Showinputs` | 0/1 |
| `/Swirl` | 0–1 | `/Volume` drone | 0–1 |
| `/Bridge` pool 1 → 2 | 0–1 | | |
| `/Speed`, `/Hue`, `/Pause`, `/Reset` | | | |

The laptop rig also listens on port 7000 for TouchOSC. Values there are 0–1 and get mapped to each parameter's range.

## Smoke test (iPhone NDI → TD → pools + wall)

1. iPhone: install an NDI camera app (e.g. *NDI HX Camera*), join the same Wi-Fi as the laptop, start streaming with mic on. Note the source name and the phone's IP.
2. Mac Terminal: `bash scripts/smoke_net.sh <iphone_ip> [engine_ip]` — subnet, ping, mDNS NDI discovery, NDI TCP ports.
3. TD Textport (with `node_mvp.toe` open):
   `SMOKE = {'source': '<part of iPhone NDI name>', 'sender_ip': '<iphone_ip>'}; exec(open('<abs path>/scripts/smoke_test.py').read())`
   Talk into the phone for ~6 s. It prints PASS/FAIL per link and saves `cam1/2.png`, `out_pool1/pool2/wall/atlas.png` and `smoke_report.txt` to `~/node_smoke`.
   Note: `source` overwrites *Ndisource1/2* on `ca`; pool exports use separate iPad sources.

## v5: one .tox per surface (pools + wall)

`scripts/build_v5.py` builds `/template/custom_content/ca` with a *Role* menu (`pool1` / `pool2` / `wall`). `scripts/export_tox.py` saves all three files to `~/Downloads` (current exports are in `tox/`):

| File | Size | NDI in | NDI out | OSC |
|---|---|---|---|---|
| `node_bio_pool1.tox` | 1600×1600 | `iPad 1` NDI (video + audio) | `NODE_POOL1` (800×800) | 7001 |
| `node_bio_pool2.tox` | 1600×1600 | `iPad 2` NDI (video + audio) | `NODE_POOL2` (800×800) | 7002 |
| `node_bio_wall.tox` | 8640×2160 | `NODE_POOL1`, `NODE_POOL2` | – | 7003 |

Transformation engine:
- **Colours:** the camera is shrunk to 64×36 and a GLSL pass builds a 36-bin hue histogram, each pixel weighted by saturation × value. `palette_exec` smooths it, picks the 3 strongest peaks at least 40° apart and eases the `palette` CHOP towards them. Each colony carries a palette position (B channel); bright camera pixels seed colonies in the nearest palette colour.
- **Mic:** loudness above a 25 s room baseline drives drop rate, size and force; steady room music is subtracted. Low/high bands map voice tone to palette luminance and cell shape, while fast transients spawn drops and pulse cells.
- Pools send voice, tone and cumulative hit counts to the wall over OSC at 30 Hz (`Audiohost` / `Audioport`, defaults `127.0.0.1:7003`); the wall uses max voice and voice-weighted tone.
- **Look:** Gray-Scott field (maze regime) rendered as bump-lit tubes (normal from the V gradient, diffuse + specular), rim light at the membrane edge, a dark tinted background, an energy glow, then a 1/6-res blur added back as bloom (*Glow*).
- **Wall:** each pool's stream enters along its half of the bottom edge, rises with *Gravity* and swirls with large curl-noise vortices. Its palette is pool 1's top hue, pool 2's top hue (forced complementary if they match) and their mix.

Rebuild + export: `exec(open('<abs path>/scripts/build_v5.py').read())`, then `exec(open('<abs path>/scripts/export_tox.py').read())`. The laptop rig sends controls to 7001 and 7002 (`osc_out` / `osc_out2`); the wall has no live control yet.

## v6: single cells behind frosted glass + kiosk

- `scripts/build_v6.py` replaces the v5 labyrinth with single cells. Same roles, sizes, NDI and OSC ports as v5.
- Colours: the camera's top 5 hues. Volume sets spawn rate and cell size.
- *Look → Model* picks one of 5 looks: ink, section, fluoro, pebble, watercolor. *Glass* and *Grain* control the frosted-glass pass (refraction, blur, haze, grain).
- `vercel/` hosts the visitor kiosk with a species picker, four visitor faders plus Zoom, and a microscope pad (drag to pan, pinch or Zoom to look closer, hold to attract). Long-press the NODE logo for god mode; each .tox polls every 0.5 s.
- Each pool reads its own iPad over NDI (`iPad 1` / `iPad 2` by default; set in *NDI source 1 contains*).

## Known gaps / next steps

- **Wall .tox.** Not exported yet. Each .tox runs its own world, so the pools don't feed the wall across files yet.
- **Not built yet:**
  - Tune tone bands and hit sensitivity against real iPad voices
  - Species chosen from the camera's dominant colors
  - Touchscreen control of filter and reverb on the drone
- **iPads.** Each pool reads its own iPad over NDI (`iPad 1` / `iPad 2` by default; set in *NDI source 1 contains*).
- **Audio feedback.** If the mics can hear the room speakers, the drone will trigger nutrient bursts on its own. Keep *Volume* low.

## Dev note: tdmcp bridge

`node_mvp.toe` contains a `tdmcp_bridge` COMP: a Web Server DAT on port 9980 that lets an AI assistant edit the project. It listens on all network interfaces. Leave arbitrary exec off (`TDMCP_BRIDGE_ALLOW_EXEC=0`, the default) on shared networks, or delete the COMP.
