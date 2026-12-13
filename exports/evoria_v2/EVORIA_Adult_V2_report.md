# EVORIA Adult V2 Report

## Successful checks
- Exported GLB: `EVORIA_Adult_V2.glb`
- GLB size: 0.877 MiB (919216 bytes)
- Script triangle count: 14266 (budget <= 15000)
- Preview renders: front, side, 3/4, back, silhouette
- Cycles CPU samples: 64
- Export settings: Y Up, no camera, lights, or ground in GLB, Draco off
- Clips: idle 96; walk 32; run 24; happy 48; training 72; attack 36; hit 24; victory 60; evolution 120

## Executed import and GLB checks
- PASS: V2 GLB import — armatures=1, meshes=141
- PASS: Required skeleton — missing=none
- PASS: Skeleton hierarchy — failures=none
- PASS: Nine animation clips — missing=none
- PASS: Animation idle finite values — frame target=96, keyframe curves=230
- PASS: Loop continuity idle — endpoint mismatches=none
- PASS: Animation walk finite values — frame target=32, keyframe curves=230
- PASS: Loop continuity walk — endpoint mismatches=none
- PASS: Animation run finite values — frame target=24, keyframe curves=230
- PASS: Loop continuity run — endpoint mismatches=none
- PASS: Animation happy finite values — frame target=48, keyframe curves=230
- PASS: Animation training finite values — frame target=72, keyframe curves=230
- PASS: Animation attack finite values — frame target=36, keyframe curves=230
- PASS: Animation hit finite values — frame target=24, keyframe curves=230
- PASS: Animation victory finite values — frame target=60, keyframe curves=230
- PASS: Animation evolution finite values — frame target=120, keyframe curves=230
- PASS: GLB excludes cameras — cameras=0
- PASS: GLB excludes lights — lights=0
- PASS: Triangle budget — triangles=14346
- PASS: GLB size — bytes=919216
- PASS: glTF 2 Y-Up export — magic=b'glTF', version=2
- PASS: GLB embedded JSON and binary — declared=919216, actual=919216
- PASS: PBR materials found — materials=8
- PASS: Emissive materials — emissive=2
- PASS: Transmission material — transmission=1
- PASS: No external GLB images — images=0

## Not executed
- Pixel-level inspection of every 3D silhouette was performed as rendered images, but no external visual similarity reference was supplied.
