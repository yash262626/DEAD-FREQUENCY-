# Changelog

## 0.15 — Three new chapters, campaign graphics upgrade, MIT licence
- **Three new chapters** (the campaign is now a prologue + 16 chapters): **08 NORTHLINE** (uplink relay gallery — two Kesslers on one line, told apart by asking what was never said on a radio; the dish path is cut), **10 THE FORECAST DESK** (the Directorate's floor — the forecast band was filed and made to come true; Contingency Order 98/16 names the Arlen family; a transit code that comes from Daniel's own future voice), **14 UNDELIVERED** (deep-lift stop B — a year of held post; read Adaeze Okafor's letter on the air or carry it out by hand, with consequences in chapter 15 and the epilogues of endings A and D). New Game+ adds three P.K. documents.
- **Renumbering:** old chapters 8–13 are now 9, 11, 12, 13, 15, 16. Every chapter keeps its old number as a stable key (entity ids, power flags, layout seed); save version 2 converts version-1 saves and the chapter-select unlock automatically.
- **Graphics (Medium and up, every chapter):** the modelled gloves, torch and live HX-7 receiver from the vertical slice; modelled furniture (desks with CRTs, drawer cabinets, metal racks, stools, radio sets, TVs) and wall fixtures and clutter (fire alarms, power and utility boxes, extinguishers, wall lamps, cameras, boxes, toolboxes, wet-floor signs) from the CC0 Poly Haven models already in the project; reflective puddles on wet floors; light scattering in the haze and a per-chapter colour grade. **High and up:** the slice's 2K/4K Poly Haven surfaces on walls, floors, ceilings and trim. Low keeps the old look. Clutter and puddles start at High and the colour grade at Ultra; dense CC0 clutter casts no shadows. Collision, navigation and interaction are unchanged at every quality level. Cost measured on this GPU-less machine (software renderer, chapter 1, 1280×720): High 0.96 → 0.81 fps, Medium 2.70 → 2.57 fps; GPU frame rates not measured.
- **MIT LICENSE** for the project's own work (third-party components keep their own licences); README updated.
- Docs: story bible (new canon sections, clue tracker, codes, open threads), character bible (Kate Hale, Adaeze Okafor, the line-tap operator, the holding clerk, the Colonel's Forecast Bureau), chapter references renumbered.

## 0.14 — Blender production for Unreal: the Listener, the environment kit, first-person assets (not imported into Unreal yet)
- **The Listener** (`unreal/DeadFrequency/SourceArt/Characters/Listener/`): layered anatomical sculpt and trumpet membrane head, QuadriFlow game mesh (90k triangles) with LODs at 46k, 23k and 9k, 4096 px texture sets (base colour, DirectX normal, ORM, subsurface mask) composed from 4096 px bakes, a 100-bone skeleton on Unreal mannequin names with membrane strut chains, per-digit finger weights, eight clips (idle, walk, stalk, run, crawl, listen, attack, drag), physics capsules. FBX files re-imported and checked; QC renders and one video per clip.
- **Environment kit** (`SourceArt/Environment/`): 36 original modular pieces — walls (plain, doorway, damaged), pillar, floors (plain, drain), ceiling, pipes, elbow, valve, brackets, pipe bundle, cable tray, hanging cables, breaker panel, junction box, isolator, transformer, three lamps, door frame and steel door with a wired-glass vision panel, vent grille, duct, catwalk, railing, ladder, operator console, CRT monitor, radio rack, main receiver, debris. UCX collision, box-projected and unique UVs, a wear vertex-colour mask, 12 CC0 Poly Haven texture sets with a checksummed manifest; per-category render sheets and the assembled corridor and comms room.
- **First person** (`SourceArt/FirstPerson/`): Daniel's arms made to the character bible — weathered orange Northline jacket with reflective stripes, charcoal hoodie cuffs, fingerless work gloves, bare fingertips with nails (4096 px maps); the HX-7 receiver (lit 88.0 MHz LCD, nameplate, knob, antenna) and the flashlight (diamond knurl, side switch) with composed 2048 px texture sets; one skeleton with prop bones so the props follow the hands (Leader Pose); grips fitted by closing the hand on each prop; eight clips (idle, walk, sprint, radio raise / tune / lower, torch toggle, interact). FBX re-imported and checked; renders and a video from the player's eye.
- Pipeline in `tools/blender/ue/` (`listener4.py`, `env4.py` + `kit_assets.py`, `fp4.py` + `fp_arms.py`, `fp_props.py`, `fp_tex.py`), CC0 fetcher `tools/ue/fetch_cc0.py`. Licences in `SourceArt/LICENSES.md`.
- Not done yet, needs the owner's PC: importing into Unreal 5.8, materials, compiling the C++, the playable slice and RTX 3060 measurements.

## 0.13 — Unreal Engine 5 migration: plan, separate project, converted data, core code (not compiled yet)
- **Plan** (docs/24): inventory of everything that must carry over, project architecture (class-by-class mapping from the Godot scripts), Blender → Unreal asset pipeline and licensing rules, the Unreal vertical slice's acceptance criteria, performance targets and scalability for RTX 3060-class PCs, timeline, team, budget, decisions and risks.
- **Separate project** `unreal/DeadFrequency/` for Unreal Engine 5.8 (Lumen, Nanite, virtual shadow maps, TSR, DX12 SM6, Enhanced Input, AI module, CommonUI, StateTree); binary content goes through Git LFS. The Godot game in `game/` is unchanged and remains the playable backup.
- **Story data converted** by `tools/ue/godot_to_ue.py`: 13 chapters, prologue, 4 endings and the slice as JSON, with items, achievements, credits, titles and the Listener's mimicry; `PARITY.md` confirms 640 of 640 voice lines with the same ids, speakers and text. Found 9 mimicry lines missing from the recording script (649 lines to record).
- **C++ foundation (written, not compiled):** story runtime that runs the Godot event scripts command for command; radio and transmitters; first-person player (movement, stamina, lean, torch cells, footsteps as AI noise, interaction, hiding); the Listener's controller (8 states, AI Perception hearing with the Godot localisation rules, sight, learning, mimicry, New Game+ adaptations); run and profile with CRC-sealed saves and a backup slot; game mode with checkpoint starts; graphics, control, accessibility and audio settings on Unreal's scalability levels.

## 0.12 — second reference pass on the vertical slice (awaiting approval)
- **Listener v3** toward the owner's new creature reference: pale, translucent, veined flesh with dried blood; a deep trumpet-shaped membrane head (dark red inside with black pores, pale outside, mucus strands); hunched stalking stance with the arms hanging to the floor (forward-kinematics checked); bone-heat gaps re-weighted (floating skull nodules fixed); depth-aware subsurface scattering (no more blocky bleeding).
- **Environment:** wet-wall shader (water running down the corridor walls and pooling at their feet), damp floors everywhere, ground mist, stronger light shafts and bloom, a darker, more contrasty grade; a red emergency lamp closing the first corridor; a dying fluorescent tube (light, glass and haze cone flicker together); crates, a toolbox and a bin; the comms room re-lit by its practicals.
- **Live security feed:** a real camera in the corridor renders the scene (the Listener included) onto a CRT in C3-14 at 12 frames a second, with scanlines, roll and noise. First-person models stay off it (render layer 2).
- **Presentation:** chapter cards in signal red over a burning horizon with a lattice mast and blinking beacon; main menu staged in the slice corridor with a heartbeat line under the logo; minimal HUD in high-quality levels (objective header, torch battery and charge, receiver charge).
- **Evidence:** all views re-captured at native 3840 × 2160 plus a new creature-in-the-comms-room view; new studio views; gameplay video re-recorded.
- Tools: `tools/pack_creature_maps.py` (bakes → game textures), `tools/gen_wall_streaks.py`; `listener_v2.py` gains an `anim` stage (re-key animations without rebuilding).

## 0.11 — 4K graphics pass on the vertical slice (awaiting approval)
- **The Listener v2**, rebuilt toward the owner's reference sheet (original design): 2.27 m emaciated, asymmetric body with an uneven ribcage, long four-joint clawed fingers, translucent skin; a pleated, veined acoustic membrane head with slits, pores and cartilage rods; 4K skin maps, 2K membrane, 1K claws; subsurface scattering, transmission and a wet clearcoat; 78-bone rig; idle, listen, walk, run, search, crawl and attack animations chosen by the AI state; three body LODs switched by distance.
- **First person:** worn leather gloves; the HX-7 shows a live seven-segment display (frequency, band, signal bars) and its tuning knob turns as you tune; the torch hand clicks when the light toggles.
- **Environment:** red emergency lamps along the corridor, a wet-floor shader (world-space puddles and streaks: darker, glossier, flatter), leak, rust, grime and creature-smear decals, 4K Poly Haven surfaces for the corridor walls and floor.
- **Graphics settings:** presets Low, Medium, High, Ultra and Cinematic; 3840 × 2160 window resolution; 3D render scale 50–150 % (the 3D world renders in its own viewport); texture quality Full/Half; shadow quality; reflections; ambient occlusion; anti-aliasing (FXAA, MSAA 2×/4×/8×); view distance; V-Sync; frame-rate limit.
- **Benchmark mode:** `--benchmark` (and `--benchmark --4k`) flies the slice per preset and writes average fps, 1 % low and worst frame to `benchmark.txt`, for measuring on real GPUs.
- **Godot 4 isolated visual benchmark** (`benchmark_godot4/`, docs/22): the slice rebuilt from the same assets in Godot 4.7 with SDFGI, shadowed volumetric fog, decals, TAA and skin SSS; side-by-side evidence and an engine evaluation. No migration started.
- **Evidence:** native 3840 × 2160 in-game captures (`docs/screenshots/slice4k/`), a silent 720p gameplay recording of the slice (`docs/media/slice_gameplay.mp4`, `tools/record_slice.sh`), asset and texture specifications (docs/23).
- Tests: new `texq` suite; `sliceshots` gains creature close-ups (membrane, crawl, searching while you hide) and native-4K options; `slicerec` recording controller.

## 0.10 — vertical slice (visual target, awaiting approval)
- Sublevel 3 service corridor and communications room rebuilt as an authored scene: bevelled architecture, pipes, trays, doors, raised floor, suspended ceiling, equipment racks, operator console with CRTs, main receiver, signage, chart, clock (02:43), papers, cables.
- 27 CC0 Poly Haven models and 14 2K Poly Haven surfaces (fetched by `tools/fetch_polyhaven.py`, listed in THIRD_PARTY_NOTICES).
- Baked global illumination (Godot CPU lightmapper via `addons/df_tools`), reflection probes, flickering and rotating lights, light shafts with depth fade, puddles, steam, drips, colour grade.
- New first-person models: gloved hands, knurled torch (hot spot + spill + beam), HX-7 receiver with a live frequency/band/signal display (the HUD receiver panel is hidden in the slice).
- New Listener: original sculpted creature with a membrane "ear", baked skin maps, 42-bone rig, idle/walk/run/listen/attack animations driven by the existing AI.
- Playable: menu entry and `--slice`; scripted encounter (hide under the desk); new `slice` test suite (13 checks) and `sliceshots` / `sliceperf` utilities.
- Docs: 21 (visual audit, engine decision, migration plan, evidence).

## 0.9.x — production upgrade

### Windows release work
- Built-in self-check: `DeadFrequency.exe --smoketest` (15 checks, log + screenshots, exit code).
- The exported Windows exe was run under Wine 9.0 (virtual display, software OpenGL) and passed all 15 checks. Not yet run on real Windows hardware.
- Clean release package (`tools/package_release.sh`): exe, player README, credits generated from the in-game list, privacy, third-party notices, Godot and font licence texts, SHA-256 checksums.
- CI: imports textures on a fresh checkout, runs every suite including New Game+, exports, runs the Wine smoke test and uploads the release zip (defined, not yet run).
- Local play-time log (`playtest.json`: unpaused time, deaths, completion per chapter) and `tools/playtest_report.py`, so campaign length can be measured instead of estimated.
- The pause menu opens when the window loses focus during play; it shows time played.

### Presentation
- Second reveal rebuilt as a CRT terminal (scanlines, glow, live carrier trace; STATUS: ALREADY INSIDE turns red and glitches before the title). Text unchanged.
- SIGNAL LOST screen with red static; settings show a readable controls table (the old footer overlapped the list); compact pause menu.
- Visual upgrade: 20 CC0 PBR material sets from ambientCG (triplanar walls, floors, ceilings, props), light fixtures with volumetric shafts, dust, sparks, steam, drips, water shader, rock/snow/gravel exterior, new Listener model with animated limbs and sound-tracking dish, better human figures, first-person hands with torch and receiver.
- Audio upgrade: adaptive music (tension and chase layers, silence when it is close), footsteps per surface, the Listener's rasp and dish snaps, fear breathing; recorded voice-over is picked up automatically by file name (recording package in `docs/vo/`: 640 lines, 24 characters).

### Gameplay
- New Game+ "Second Signal": the Listener remembers the previous run's habits at half strength (lockers, radio use, lures, sprint escapes), 88.0 MHz transmissions, the Kessler thread, encounter variants, an achievement.
- Two-part objectives in Ch 8 (two-person lockdown release held with a crate; Directorate Annex relays) and Ch 11 (deep lift: keycard + Evelyn's voiceprint reel).
- Atomic saves with `.bak` fallback and clear messages; resolution setting; the receiver returns to the player's own frequency after scripted transmissions.
- Content: 640 spoken, subtitled lines (7,673 words) across 24 characters, plus documents and tapes.

## 0.9.x — expansion passes
- **Pass 1 — optional wings (Ch 1–12).** Each chapter gains a side area with its own puzzle and story payoff: lost property (the count is 42, not 41), Okafor's office and unsent letter, Brandt's quarantine (tape + hide set-piece), the residents' radio club (a 1998 log of a caller named Arlen), Ruiz's workshop, the Directorate's "Subject D" memo, Rami Haddad's last broadcast on 104.4 ("Hale is on every channel at once"), the 1:20 Aperture prototype, the 02:30 tram manifest and Cross's tape, the containment roll call (badge-locked; the 23 appear on 107.9), Box 19, and the Run 19 operator log.
- **Pass 2 — Listener set-pieces** on key pickups and loud puzzle solutions (Ch 1, 2, 3, 4, 6, 7, 11).
- **Pass 3 — second objective chains**: Ch 5 tunnel door needs main power *and* primed hydraulics; Ch 9 traction needs the switch order *and* a traction fuse. Either order.
- **Pass 4 — The Forty-Second.** Jonah Pell's 1998 calls about a stranger in an orange jacket (Ch 2, 3, 7, 11); hearing all four unlocks a fifth in the Archive and a new achievement.
- Keypad codes on interactable objects (drawers, cabinets).
- Content at the end of the passes: 538 subtitled lines.

## 0.9.0 — complete campaign build
- Opening cinematic (2:15) and title reveal; 13 chapters; second title reveal; chapter cards; four endings; end credits.
- Systems: first-person controller, flashlight, inventory, health, interaction, doors/keys/codes, physics puzzle, ordered-switch and rotation puzzles, hiding, throwing, receiver with four bands + hidden carriers, journal, objectives, subtitles, saves/checkpoints, menus, settings, gamepad.
- The Listener: eight-state AI with hearing, short-range sight, bounded learning, mimicry, cloaked and blind variants.
- Procedural audio, procedural art, Windows/Linux export presets, automated test suite, 15 production documents.
