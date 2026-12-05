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
 laptop / iPads                                NODE playback machine (TouchEngine)
 ─────────────                                 ───────────────────────────────────
 camera + mic ── NDI "RO5H_CA_CAM" ──────────▶ ca/ndi_in1, ndi_in2 (+ Audio NDI)
 god-mode panel ─ OSC  → <engine IP>:7001 ───▶ ca/osc_in → ca's parameters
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

## Live web version (`web/`)

A WebGL2 port of the same world for the upload form's live-URL option. One Node server keeps shared settings and relays inputs over a WebSocket; every page runs its own copy of the sim.

```
cd web && npm install && npm start      # http://localhost:8080
```

| URL | Use |
|---|---|
| `/?surface=wall` | Projector wall (8640×2160) |
| `/?surface=pool1`, `/?surface=pool2` | LED pools (1600×1600) |
| `/?surface=auto` | Wide screens become the wall; square screens become pool 1, then pool 2 |
| `/?surface=atlas` | Whole world on one screen |
| `/?surface=control` | God mode for the kiosk: sliders, reset, drag to seed life |
| `/?surface=input&pool=1` (or `2`) | iPad camera + mic station for a pool |

Set `NODE_KEY=<secret> npm start` when the server is public. The control and iPad pages then need `&key=<secret>`; without it they can't change the world or send input. Wall and pool pages only watch, so they don't need the key.

Add `&debug=1` (or press `d`) for fps, connection and density. Double-click a surface for fullscreen. Camera and mic need HTTPS (or localhost). Audio starts after the first click or tap. With no input for 8 s, *Autofeed* adds fake audio bursts so the world keeps growing.

### Idea 2: Human beings (`/dance`, `/join`)

Same server, different URLs, so switching between ideas is just opening the other links. Visitors scan a QR code, build an avatar on their phone and drop it in. Avatars dance in circles in the pools, get restless, drift across the wall, meet others and form new circles. Every meeting leaves a thread on the wall. Ghost dancers keep it alive when the room is empty. The server runs one shared world, so every screen shows the same people.

| URL | Use |
|---|---|
| `/dance?view=wall`, `pool1`, `pool2`, `auto`, `atlas` | Screens (same layout as idea 1) |
| `/dance?view=control&key=<secret>` | Kiosk console: tempo, stickiness, max circle size, ghosts, Spotlight / Gather / Scatter / Clear threads, night, names, QR, tap an avatar to hide its name or remove it |
| `/join` | Phone page (the wall's QR code points here) |

Spotlight pulls two strangers together; if both are visitors, each phone shows the other's avatar so they can find each other in the room. Set `PUBLIC_URL=https://your.host` so the QR code points to the public address (otherwise it uses the request's host).

## Known gaps / next steps

- **How NODE loads the .tox.** If it's loaded once per surface, each instance runs its own world, and `auto` can't tell pool 1 from pool 2. Options: upload one .tox per surface with *Surface* set, or ask NODE to accept a single `atlas` output.
- **Not built yet:**
  - Using voice pitch (only volume is used now)
  - Species chosen from the camera's dominant colors
  - Touchscreen control of filter and reverb on the drone
- **iPads.** The final version will use iPads as NDI sources and a touch control panel.
- **Audio feedback.** If the mics can hear the room speakers, the drone will trigger nutrient bursts on its own. Keep *Volume* low.

## Dev note: tdmcp bridge

`node_mvp.toe` contains a `tdmcp_bridge` COMP: a Web Server DAT on port 9980 that lets an AI assistant edit the project. It listens on all network interfaces. Leave arbitrary exec off (`TDMCP_BRIDGE_ALLOW_EXEC=0`, the default) on shared networks, or delete the COMP.
