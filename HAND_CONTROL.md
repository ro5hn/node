# Microscope hand control

The look is a microscope. The pools are the slide and the wall is the eyepiece. Visitors steer the microscope with one hand in front of a webcam.

```
laptop webcam ── scripts/hand_osc.py (MediaPipe) ── OSC ──▶ NODE engine: pool1 :7001, pool2 :7002, wall :7003
```

The .tox files can't use our camera directly, because they run inside NODE's TouchEngine. So hand tracking runs on the laptop and is sent over OSC, the same way the god-mode controls are. The kiosk relay polls once per second, which is too slow for hands, so don't route hand data through it.

## Gestures

| Gesture | Does |
|---|---|
| Open palm, moved | Drags the slide (pan) |
| Hand closer to / further from the camera | Zooms in/out (`--zoommode pinch` brings back pinch + up/down) |
| Fist | Magnet: the cells/ferrofluid are pulled toward your fist |
| No hand for 10 s | Autopilot: a slow drift and zoom |

## OSC contract (laptop → every .tox)

`osc_exec` already maps an address to the parameter of the same name (first letter upper, rest lower). So the TD side only needs these parameters on `ca`:

| Address | Parameter | Range | Meaning |
|---|---|---|---|
| `/zoom` | `Zoom` | 1 to 6 | Magnification; 1 = whole surface |
| `/viewx` `/viewy` | `Viewx` `Viewy` | 0 to 1 | Centre of the view in the surface's unzoomed frame (y up) |
| `/magnetx` `/magnety` | `Magnetx` `Magnety` | 0 to 1 | Magnet position, same frame |
| `/magneton` | `Magneton` | 0 to 1 | Eased: 1 while a fist is held |
| `/handon` | `Handon` | 0/1 | A hand is tracked |
| `/gesture` | `Gesture` | 0 to 3 | 0 none, 1 palm, 2 pinch, 3 fist (for the hint overlay) |

The view values are already smoothed, clamped inside the surface, and eased for a weighty feel. TD should apply them directly, with no extra smoothing.

## TD side (to build in `build_v6.py`)

1. Add the parameters above to `ca`, on a new "Scope" page.
2. **Wall = eyepiece:** sample the cell render at `uv = view + (uv − 0.5) / zoom`. Add a circular eyepiece vignette (black outside the circle), a shallow depth-of-field blur toward the rim, and slight chromatic aberration. Fade the vignette in as zoom goes above 1.
3. **Pools = slide:** draw a thin glowing ring showing the view rectangle (`view ± 0.5/zoom`), only while zoom > 1.05.
4. **Magnet:** while `Magneton > 0.05`, use (`Magnetx`, `Magnety`) as the magnet position instead of the wandering attractor. Blend strength by `Magneton`. Make it work in every style mode, not just Ferro.
5. **Hint overlay** (wall, small, bottom corner): pinch = zoom, palm = move, fist = magnet. Highlight the active `Gesture`, and fade the overlay out after a few seconds of `Handon` = 0.

## Running it on the laptop

```bash
pip3 install mediapipe opencv-python python-osc
python3 scripts/hand_osc.py --host <NODE engine IP>          # pool1/pool2/wall on 7001/7002/7003
python3 scripts/hand_osc.py --host 127.0.0.1 --ports 7001    # local test against node_mvp.toe
```

- On the first run, the script downloads the MediaPipe hand model next to itself.
- **Camera permission:** macOS will ask whether your terminal app can use the camera. Say yes.
- **Preview window:** shows the landmarks, the detected gesture, and the pinch ratio, so you can tune the thresholds live.
- **Keys:** `q` quit, `r` reset view, `m` mirror.
- **Tuning flags:** `--pangain`, `--zoommode`, `--far`, `--near`, `--zoomgain`, `--ease`, `--idle`, `--pinch`, `--maxzoom`.
- `--print` prints every value it sends.

## Risks to check early

- **Network:** the laptop must reach NODE's engine over UDP. Ask the organizers for the engine IP, and confirm that OSC from your laptop is received (the `[bio] osc` log line).
- **Lighting:** MediaPipe needs the hand to be lit. In a dark projector room, put a small light near the webcam, aimed at where visitors stand.
- **Per-surface worlds:** each .tox runs its own simulation. So the pool "slide" and the wall "eyepiece" aren't literally the same specimen unless the wall zooms into the pools' NDI feed (`NODE_POOL1/2`, currently 800×800, which gets soft at high zoom). Simplest: the wall zooms into its own world, and the pool ring is just a cue.
