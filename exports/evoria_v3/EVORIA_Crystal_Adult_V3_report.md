# EVORIA Crystal Adult V3 Report

## Successful checks
- Exported GLB: `EVORIA_Crystal_Adult_V3.glb`
- GLB size: 2.462 MiB (2581616 bytes)
- Script triangle count: 12098 (Adult target <=25000; no mandatory 15000 limit)
- Preview renders: front, side, 3/4, back, silhouette
- Motion renders: walk, run, attack, evolution peak
- UV maps: smart-project UVMap on mesh surfaces
- Textures: PBR base-color PNGs, body map target 2048x2048, secondary maps 1024x1024
- Cycles CPU samples: 64
- Export settings: Y Up, no camera, lights, or ground in GLB, Draco off
- Clips: idle 96; walk 32; run 24; happy 48; training 72; attack 36; hit 24; victory 60; evolution 120

## Executed import and GLB checks
- PASS: V3 GLB import — armatures=1, meshes=152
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
- PASS: Adult triangle target — triangles=12178 (target<=25000)
- PASS: GLB size — bytes=2581616
- PASS: glTF 2 Y-Up export — magic=b'glTF', version=2
- PASS: GLB embedded JSON and binary — declared=2581616, actual=2581616
- PASS: PBR materials found — materials=8
- PASS: Emissive materials — emissive=2
- PASS: Transmission material — transmission=1
- PASS: UV maps — meshes_with_uv=152/152
- PASS: GLB embedded images — images=8
- PASS: Imported skin modifiers — skinned_meshes=151/152

## Not executed
- Android medium-device frame-rate test: not available in this environment.
- Cross-stage LOD budget: no other stages were built by policy.
- Pixel-level inspection of every 3D silhouette was performed as rendered images, but no external visual similarity reference was supplied.
