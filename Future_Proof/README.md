# Futuristic cast rebuild

The original procedural GLB library (26 + Aria) reads as boxy, "square
shaped robot" characters. This folder holds the rebuild in a futuristic
animated-movie style: smooth organic forms, big expressive eyes, sleek
garments with glowing trim — same 27 identities from `build/specs.py`.

## Files

- `build_future_aisha.py` — the first one-off Aisha proof (static look test
  only: no rig, no morphs, no animations, no GLB).
- `build_future.py` — the parametric cast builder. One character per run:
  `blender -b --python build_future.py -- <Name> [samples] [resolution]`
  It builds the character in Blender from `build/specs.py`, then:
  - creates the 39-bone armature (same skeleton as the procedural GLBs)
  - parents every mesh with automatic weights
  - creates the 16 morph targets (Happy, Sad, Angry, Fear, Surprise,
    Shock, Confused, Disgust, Crying, Blink, JawOpen, MouthEE, MouthOH,
    MouthAH, MouthTH, MouthW) on Head, Lips, brows and eyelids, using the
    same Gaussian-weighted formulas as the procedural builder
  - builds the 14 animation clips (Idle, IdleBreathing, Walk, Run,
    TurnLeft, TurnRight, Sit, StandUp, LookAround, Talk, Smile, Sad,
    Angry, Surprise) as NLA tracks, named so the glTF exporter merges
    bone and morph tracks into single clips
  - renders front + face Cycles previews
  - saves `<Name>_Future.blend` and exports `<Name>_Future.glb`

## Lessons baked into the builder

- Metaball resolution must be well below the smallest ball radius (0.03,
  not 0.12) or the conversion produces empty meshes.
- Braid/hair points are fractions of height, not absolute metres.
- All 14 NLA tracks start at frame 0 and play simultaneously, so renders
  must mute NLA and reset pose bones + shape keys to rest first.
- Shape-key curves live on the Key data-block, not the object — keyframe
  through `obj.data.shape_keys.animation_data`, and name the NLA track
  after the clip so the exporter merges bone + morph tracks.
- Clear the armature parenting (keep the Armature modifiers) before export
  or the validator emits NODE_SKINNED_MESH_NON_ROOT for every mesh.

## Validation (Aisha, the reference character)

- Khronos glTF-Validator: 0 errors, 0 warnings
- Three.js GLTFLoader: 39 meshes, all skinned, 96 morph entries
  (6 meshes × 16), exactly the 14 named clips, 29,452 triangles

## Notes

- One Future GLB per character (no separate Realtime variant yet).
- Binary outputs (.blend, .glb, .png) live only in the workspace; this
  repository holds text sources only.
- Aria's freckles are modelled here (tiny spheres) — the procedural
  builder had no freckle system.
