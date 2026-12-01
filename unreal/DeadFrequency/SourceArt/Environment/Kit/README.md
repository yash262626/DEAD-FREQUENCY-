# Environment kit: underground facility (Unreal Engine 5.8)

Modular pieces for the corridors and the communications room of the vertical slice: walls, floors, ceilings,
pipes and brackets, cable trays, electrical equipment, lights, doors, vents and ducts, catwalks, railings and
ladders, the operator console, CRT monitors, the radio rack, the main receiver, and debris. All geometry is
original and built by `tools/blender/ue/kit_assets.py` (one function per piece); surface textures are CC0
Poly Haven sets (see `../CC0/manifest.json` and `../../LICENSES.md`).

> **Status: checked in Blender, not yet imported into Unreal.** Every piece has been rebuilt, rendered from two
> sides plus a wireframe (`Renders/sheet_kit_*.jpg`), exported, and re-imported to check names, collision hulls,
> UV channels and vertex colours (`Export/validation.json`). The assembled corridor and comms room are rendered in
> `Renders/scene_*.jpg` (EEVEE, 1920 x 1080, volumetric haze). Unreal import, material instances, lighting and performance are checked on
> the owner's PC.

## Conventions
- **Units and grid:** centimetres, Z up, 100 cm grid. Walls are 400 or 200 long, 320 high, with the room-side
  face on y = 0 (thickness goes to +y) and the pivot at the bottom of the room-side face at x = 0. Floors and
  ceilings are 400 × 400 tiles with the pivot at a corner. Pipes run along +X from the pivot.
- **UV0 (`UVMap`):** world-scale box projection, so tiling textures keep one texel density across the kit
  (1 UV = 200 cm for architecture; small props use 40-150 cm per UV, set per piece in `kit_assets.py`).
- **UV1:** non-overlapping unwrap for masks, decals and baked lighting if it is ever used (Lumen does not need it).
- **Vertex colour `Wear`:** R convex-edge wear, G cavities, B height above the floor (fades from 1 at the floor
  to 0 at 320 cm). Drive edge chipping, grime in cavities and damp/dirt at the base in the master material.
- **Collision:** simple convex hulls named `UCX_<Mesh>_NN`, exported beside the mesh. Import with *Auto
  Generate Collision* off so these are used.
- **Normals:** weighted normals with sharp edges kept, exported as custom normals (*Import Normals*).
- **Nanite:** enable Nanite on every static piece here (no hand-made LODs are needed for these meshes). Keep the
  translucent glass and the emissive lamp lenses in their own material slots so they can stay non-Nanite if a
  material needs it.

## Pieces
| Mesh | Category | Size (cm, X × Y × Z) | Triangles | Material slots | UCX hulls |
|---|---|---|---|---|---|
| `SM_Wall_400` | Architecture | 400 × 33 × 320 | 1402 | Concrete_Dirty, Paint_Wall, Metal_Rust, Rubber, Paint_Hazard | 1 |
| `SM_Wall_200` | Architecture | 200 × 33 × 320 | 970 | Concrete_Dirty, Paint_Wall, Metal_Rust, Rubber, Paint_Hazard | 1 |
| `SM_Wall_Doorway_400` | Architecture | 400 × 33 × 320 | 1076 | Concrete_Dirty, Paint_Wall, Metal_Rust, Rubber, Paint_Hazard | 3 |
| `SM_Wall_Damaged_400` | Architecture | 400 × 62.4 × 321 | 6907 | Concrete_Dirty, Paint_Wall, Metal_Rust, Rubber, Paint_Hazard | 1 |
| `SM_Pillar_40` | Architecture | 44.6 × 44.6 × 320 | 864 | Concrete_Dirty, Paint_Wall, Paint_Hazard | 1 |
| `SM_Floor_400` | Architecture | 400 × 400 × 20 | 444 | Concrete_Floor, Metal_Rust | 1 |
| `SM_Floor_Drain_400` | Architecture | 400 × 400 × 20 | 2244 | Concrete_Floor, Metal_Rust, Metal_Grate | 1 |
| `SM_Ceiling_400` | Architecture | 400 × 400 × 63 | 832 | Concrete_Dirty, Metal_Rust, Ceiling_Tiles | 2 |
| `SM_Pipe_Straight_200` | Pipes | 201.5 × 24 × 24 | 1412 | Metal_PaintedGreen, Metal_Rust | 1 |
| `SM_Pipe_Straight_400` | Pipes | 401.5 × 24 × 24 | 1520 | Metal_PaintedGreen, Metal_Rust | 1 |
| `SM_Pipe_Elbow90` | Pipes | 52.8 × 24 × 52.8 | 2252 | Metal_PaintedGreen, Metal_Rust | 2 |
| `SM_Pipe_Valve` | Pipes | 81.5 × 34.6 × 65 | 4264 | Metal_PaintedGreen, Metal_Rust, Paint_Red, Brass | 2 |
| `SM_Pipe_Bracket` | Pipes | 14 × 34.4 × 20 | 1040 | Metal_Rust, Metal_PaintedGreen | 1 |
| `SM_Pipe_Bundle_400` | Pipes | 400 × 14 × 40 | 2364 | Metal_PaintedGreen, Metal_Rust, Paint_Hazard, Rubber | 1 |
| `SM_CableTray_400` | Cables | 400.1 × 47.4 × 76.6 | 6432 | Metal_Plate, Rubber, Plastic_Bakelite, Metal_Rust | 1 |
| `SM_Cable_Hanging_400` | Cables | 406 × 7.2 × 52.5 | 3136 | Rubber, Plastic_Bakelite, Metal_Rust | 1 |
| `SM_BreakerPanel` | Electrical | 80 × 31 × 230 | 852 | Metal_PaintedGreen, Metal_Rust, Plastic_Bakelite, Paint_Hazard, Brass | 1 |
| `SM_JunctionBox` | Electrical | 32 × 16.1 × 176 | 384 | Metal_PaintedGreen, Metal_Rust, Rubber | 1 |
| `SM_IsolatorSwitch` | Electrical | 24 × 21.5 × 184 | 420 | Metal_PaintedGreen, Paint_Red, Paint_Hazard, Metal_Rust | 1 |
| `SM_Transformer` | Electrical | 139.2 × 78 × 206 | 1536 | Metal_PaintedGreen, Metal_Rust, Paint_Hazard, Rubber | 1 |
| `SM_Lamp_Bulkhead` | Lighting | 22 × 11.4 × 15.4 | 996 | Metal_PaintedGreen, Lamp_Emissive, Metal_Rust | 1 |
| `SM_Lamp_Fluorescent` | Lighting | 128 × 18.5 × 35.6 | 2032 | Metal_PaintedGreen, Lamp_Emissive, Metal_Rust | 1 |
| `SM_Lamp_Emergency_Red` | Lighting | 14 × 14.3 × 14 | 1416 | Metal_PaintedGreen, Lamp_Red, Metal_Rust | 1 |
| `SM_DoorFrame_140x230` | Doors | 156 × 34 × 238 | 648 | Metal_PaintedGreen, Metal_Rust, Paint_Hazard | 3 |
| `SM_Door_Steel` | Doors | 136.6 × 13 × 225 | 1780 | Metal_PaintedGreen, Metal_Rust, Glass, Rubber, Paint_Hazard | 1 |
| `SM_Vent_Grille_60x40` | Vents | 60 × 5.2 × 40 | 568 | Metal_PaintedGreen, Metal_Rust | 1 |
| `SM_Duct_200` | Vents | 200 × 58 × 37 | 652 | Metal_Shutter, Metal_Rust, Metal_PaintedGreen | 1 |
| `SM_Catwalk_200` | Maintenance | 200 × 91 × 26 | 808 | Metal_Grate, Metal_Rust, Metal_PaintedGreen, Paint_Hazard | 1 |
| `SM_Railing_200` | Maintenance | 206 × 10 × 107.4 | 616 | Metal_PaintedGreen, Paint_Hazard, Metal_Rust | 1 |
| `SM_Ladder_300` | Maintenance | 50 × 19.3 × 300 | 1304 | Metal_PaintedGreen, Metal_Rust | 1 |
| `SM_Console_Operator_200` | CommsRoom | 204 × 94 × 130 | 9960 | Metal_PaintedGreen, Plastic_Bakelite, Glass, Brass, Rubber, Lamp_Emissive, Lamp_Red, Paint_Hazard | 2 |
| `SM_CRT_Monitor` | CommsRoom | 36 × 33.2 × 36 | 948 | Plastic_Bakelite, Screen_CRT, Metal_PaintedGreen, Glass | 1 |
| `SM_RadioRack` | CommsRoom | 64 × 82.4 × 207.5 | 13672 | Metal_PaintedGreen, Plastic_Bakelite, Glass, Brass, Lamp_Emissive, Screen_CRT, Rubber | 1 |
| `SM_Receiver_Main` | CommsRoom | 66 × 48.5 × 30 | 2980 | Metal_PaintedGreen, Plastic_Bakelite, Glass, Brass, Lamp_Emissive, Paint_Hazard | 1 |
| `SM_Debris_Chunks` | Debris | 61.7 × 50.6 × 20.8 | 132 | Concrete_Dirty, Metal_Rust | 1 |
| `SM_Debris_Pile` | Debris | 124 × 89.3 × 32 | 1312 | Concrete_Dirty, Metal_Rust, Concrete_Floor | 1 |

80175 triangles across the 36 pieces.

## Materials
Each slot name is the Unreal material (instance) to create. Textured slots use the CC0 set named here, from
`../CC0/Textures/<set>/` (`diff` sRGB base colour, `nor_dx` DirectX normal, `arm` = AO/roughness/metal packed,
import as linear Masks, `disp` height for optional displacement or parallax).

| Slot | Source | Notes |
|---|---|---|
| `M_Concrete_Dirty` | `dirty_concrete` (4K) | bare and broken concrete, spalling, debris |
| `M_Paint_Wall` | `painted_concrete_02` (2K) | tinted green-grey in the preview; tint is a material parameter |
| `M_Concrete_Floor` | `concrete_floor_worn_001` (4K) | add the wet layer: puddle mask from a large noise or a painted mask, darken base colour to about 0.6 and drop roughness to about 0.1 inside puddles |
| `M_Metal_PaintedGreen` | `green_metal_rust` (2K) | painted steel: cabinets, doors, frames, conduits |
| `M_Metal_Rust` | `rusty_metal_02` (2K) | rusted brackets, flanges, kick plates |
| `M_Metal_Plate` | `metal_plate_02` (2K) | tread plate |
| `M_Metal_Shutter` | `painted_metal_shutter` (2K) | duct cladding |
| `M_Ceiling_Tiles` | `ceiling_interior` (2K) | ceiling panels |
| `M_Linoleum` | `old_linoleum_flooring_01` (2K) | comms-room floor (floor tiles re-skinned in the assembly); desaturated to about 20 % and tinted grey-green |
| `M_Metal_Grate` | `metal_grate_rusty` (2K) | catwalk grating (masked if see-through grating is wanted) |
| `M_Rubber`, `M_Plastic_Bakelite`, `M_Brass`, `M_Paint_Hazard`, `M_Paint_Red` | flat PBR values | small parts: seals, knobs, bezels, hazard stripes |
| `M_Glass` | flat | translucent; wired-glass mesh is modelled in the door |
| `M_Screen_CRT` | procedural | dark glass with a faint phosphor glow; in game drive it from a render target or a scanline material |
| `M_Lamp_Emissive`, `M_Lamp_Red` | emissive | pair each lamp with a Rect/Point light in the level Blueprint |

## Unreal import (when the PC is connected)
1. Import `Export/*.fbx` as static meshes: Combine Meshes on, Auto Generate Collision off (UCX hulls are in the
   files), Normal Import Method *Import Normals*, Import Vertex Colours *Replace*, Generate Lightmap UVs off,
   Nanite on, Convert Scene on, Import Uniform Scale 1.0.
2. Import the CC0 textures from `../CC0/Textures/`: `*_nor_dx_*` as Normal maps, `*_arm_*` as Masks (sRGB off).
3. Build one master material with UV0 tiling, the `Wear` vertex-colour layers (edge wear, cavity grime, base
   damp) and a wetness parameter; make the slot materials above as instances of it.
4. Reassemble the corridor and the comms room from `Kit_Assembly.blend` (the piece placements are plain object
   transforms) or lay them out fresh on the 100 cm grid.

## Files
| Path | What |
|---|---|
| `Kit.blend` | every piece at the origin of its own row, with collision hulls and preview materials |
| `Kit_Assembly.blend` | the corridor (12 m) and the comms room assembled from the pieces, lit for the renders |
| `Export/SM_*.fbx` | one static mesh per piece, with its `UCX_` hulls |
| `Export/validation.json` | re-import check of every FBX |
| `kit_report.json` | triangles, sizes, materials, hulls and UV channels per piece |
| `Renders/` | per-category sheets (two angles + wireframe per piece) and the assembled scene |

## Rebuild
```
blender -b --factory-startup --python tools/blender/ue/env4.py -- build      # Kit.blend + kit_report.json
blender -b --factory-startup --python tools/blender/ue/env4.py -- export     # Export/*.fbx + validation.json
xvfb-run -a blender -b --factory-startup --python tools/blender/ue/env4.py -- sheets   # Renders/sheet_kit_*.jpg
xvfb-run -a blender -b --factory-startup --python tools/blender/ue/env4.py -- scene    # Kit_Assembly.blend + renders
```
The CC0 textures are fetched (with checksums) by `tools/ue/fetch_cc0.py`.
