# Futuristic Aisha — look test

Rebuilds Aisha from scratch as a futuristic animated-movie character: smooth organic forms (metaballs + subdivision), not boxes. Same identity — dark skin, long braids with beads, doctor — now a sleek futuristic medical officer: white coat, glowing teal trim, flared collar, boots.

## Run

```bash
blender -b --python build_future_aisha.py
```

Blender 4.0.2, Cycles, 64 samples, 512x512 renders. Outputs `Aisha_future_front.png`, `Aisha_future_face.png` and `Aisha_future.blend` in this folder.

## Notes

- Face is the strongest part of this method; hands are simplified.
- Not rigged or animated yet — that comes only if Razik approves this look for the cast.
