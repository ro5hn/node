# Sound CA: Cellular Automata Driven by Sound

A real-time TouchDesigner piece in which sound grows a cellular automaton (CA). Live microphone input or an audio file is analyzed every frame, and the result decides where new cells appear, which rule the grid follows, what colors the cells take, and how the background moves. The output is built for a projector or large screen.

Built as a team project (3 members). Tested on TouchDesigner 2025.33500 (Windows).

## What it does

- **Sound plants cells.** The spectrum is split into one frequency band per grid column (bass on the left, treble on the right). When a band gets louder than its own recent average, it seeds live cells in its column. Changes in the sound create cells, not just overall loudness.
- **Timbre picks the rule.** The brightness (spectral centroid) and noisiness (spectral flatness) of the sound switch the CA between Life-like rules:

  | Sound | Rule | Behavior |
  |---|---|---|
  | Dark, bass-heavy | Maze (B3/S12345) | Slow, branching walls |
  | Middle | Life (B3/S23) | Classic Game of Life |
  | Brighter | HighLife (B36/S23) | Self-replicating patterns |
  | Brightest | Morley (B368/S245) | Fast-moving gliders |
  | Noisy (cymbals, distortion) | Day & Night (B3678/S34678) | Large flipping blobs |

- **Color follows the sound that made the cell.** Seeded cells take the color of their frequency, and newborn cells inherit the average color of their parents, so different sounds grow into different colored "species".
- **Beats** can advance the CA one generation and stamp patterns (gliders, spaceships, R-pentominoes) where the sound just changed.
- **Three backgrounds:**
  - *Sound waves*: glowing lines that grow taller and faster with loudness, pulse on beats and bend with the spectrum.
  - *Painting*: any image. Above a skyline, the paint flows along the picture's own brushstrokes. Louder sound swirls it faster, and bright yellow areas (stars, moon) glow on beats. Designed around Van Gogh's *The Starry Night*.
  - *Plain color*.

## Files

| File | Purpose |
|---|---|
| `build_sound_ca.py` | Builds the whole `sound_ca` component inside TouchDesigner |
| `sound_ca.tox` | The saved component (created by you from the build script) |

## Setup

1. Open TouchDesigner and go to `/project1`.
2. Create a **Text DAT** (Tab → DAT → Text) and load or paste `build_sound_ca.py`. Line 1 should say `v5.3`.
3. Right-click the Text DAT → **Run Script**.
4. Open the Textport (Alt+T). A good build ends with:
   ```
   sound_ca v5.3 built at /project1/sound_ca with no problems.
   shader sim: compiled OK
   shader painting_fit: compiled OK
   shader paint_flow: compiled OK
   shader display: compiled OK
   ```
5. Right-click `sound_ca` → **Save Component .tox** to export it.

Running the script again replaces the existing `/project1/sound_ca`.

## Running it

1. Select `sound_ca` and press **P** to open its parameters.
2. On the **Sound CA** page, choose the sound source: *Microphone* or *Audio file*. For the mic, go inside `sound_ca`, select the `mic` node and set its **Device**.
3. Make sure the timeline is playing.
4. To view: turn on the node viewer, or right-click `sound_ca` → **View**.
5. For a projector: inside `sound_ca`, select `stage_window`, choose the monitor and press **Open**.

## Parameters

**Sound CA:** sound source and audio file, threshold, seed rate, input gain, *change vs loudness* (how much seeding follows changes rather than volume), step mode (fixed rate, on beat, every frame), steps per second, grid size, output resolution, pause, clear, random.

**Patterns:** rule (Auto follows the sound, or lock to one rule), custom rule in `B.../S...` form, rule hold time, brightness offset, noise threshold for Day & Night, stamp pattern, stamp trigger (every beat or button only), stamps per trigger, stamp now, show rule name.

**Colors:** palette (Spectrum, Fire, Ocean, Neon, Custom A→B, Single), hue shift, saturation, brightness, colors A and B, background color, trails and trail length, spectrum strip, cell colors (palette or painting), cell opacity.

**Background:** background mode (waves, painting, plain), wave color, brightness, number of waves, waviness, speed, reaction to sound, how much the waves follow the spectrum.

**Painting:** image file, skyline (only the area above it moves), swirl speed, swirl reaction to sound, stroke slide length, wind, star pulse on beats, shimmer with spectrum.

## How it works

```
mic / audio file ─► source switch ─► audio (Script CHOP) ─► bands (CHOP to TOP) ─┐
                                        │                                         │
                                        └─ sets rule, step, stamps, wave motion   │
                                                                                  ▼
start (Constant) ─► feedback ─► sim (GLSL: CA rules + seeding + stamps) ─► sim_out ─┐
                        ▲__________________________|                               │
                                                                                   ▼
painting_file ─► painting_fit ─► painting_blur ─► paint_flow (GLSL: flow map) ─► display (GLSL) ─► label ─► out1
```

- **`audio` (Script CHOP, Python/numpy):** keeps a rolling 2048-sample buffer, runs an FFT, maps it to log-spaced bands (40 Hz–12 kHz), normalizes loudness, measures how each band changed, detects beats on the low bands, computes brightness and noisiness, picks the rule, and writes uniforms to the shaders.
- **`sim` (GLSL TOP in a feedback loop):** one pixel per cell. Applies the current birth/survive rule as bitmasks, adds audio seeding and stamps, and stores each cell's color and glow trail.
- **`paint_flow` (GLSL TOP):** turns the blurred painting's brightness gradient 90° to get stroke directions, then slides two copies of the painting along them and crossfades between the copies, so the brushwork stays sharp.
- **`display` (GLSL TOP):** draws the background, cells, trails, star glow and spectrum strip.
- **`features` (Constant CHOP):** live readout of brightness, noisiness, level and beat, for tuning.

## Troubleshooting

- **Red/blue checkerboard:** a shader failed to compile. Check the `shader ...` lines in the Textport, or the `info_*` DATs inside `sound_ca`.
- **Painting does not load:** rename the image to a simple name without spaces (e.g. `starry_night.png`). macOS screenshot names contain a hidden special space that TouchDesigner may not open.
- **Patterns only react to volume:** make sure you are on v5.3. Earlier versions ran the audio Script CHOP in time-slice mode, which blocked the per-frequency bands.
- **No reaction to the mic:** check the `mic` device, the OS microphone permission, and the `audio` node (it should show moving bands). Lower **Threshold** or raise **Input gain**.
- **A setting has no effect:** the build prints warnings for any parameter missing in your TouchDesigner version.

## Background and credits

Cellular automata have a long history in music, mostly in the other direction (CA generating sound): Xenakis, Eduardo Miranda's CAMUS and Chaosynth, and the review by Burraston and Edmonds (2005). This project goes from sound to CA and compares several feature-to-rule mappings.

*The Starry Night* (Vincent van Gogh, 1889) is in the public domain.
