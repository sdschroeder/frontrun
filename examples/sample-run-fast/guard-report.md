# Polarity / Layer-Leak Guard Report

- run: `/path/to/frontrun/frontrun-runs/2026-06-03-mature-live2`
- frames key: `magnesium-sleep`
- LLM assist: ON
- **overall gate: BLOCK**

| metric | count |
| --- | --- |
| would-be-diffusing frames checked | 2 |
| in-frame polarity splits | 1 |
| object collisions (cross-frame) | 0 |
| ...of which MERGED under one key (danger) | 0 |
| hard layer leaks (ad/search inside a frame) | 1 |
| soft layer leaks (ad runs user pain as copy) | 0 |

> BLOCK=do not promote (in-frame split / merged collision / ad inside frame); WARN=promote positive frame but report counter-narrative + competitor-ad collision; PASS=clean.

## 1. Per-frame polarity verdicts (diffusing candidates)

### `glycinate-sleep-calm` -> ALIGNED (PASS)
> Creators promote magnesium glycinate as part of a holistic sleep solution.

- creator claim ids: ['ev_011'] (claim sign 1)
- aligned echoes: ['ev_006']
- opposing echoes: []
- neutral echoes: []

### `glycinate-gentle-stomach` -> POLARITY_SPLIT (BLOCK)
> Magnesium glycinate is preferred for its gentleness on the stomach compared to citrate.

- creator claim ids: ['ev_010'] (claim sign -1)
- aligned echoes: []
- opposing echoes: ['ev_017', 'ev_018']
- neutral echoes: []

**Proposed two-frame decomposition:**
- positive frame `glycinate-gentle-stomach` keeps echoes []
- counter-narrative `glycinate-gentle-stomach-COUNTER` holds ['ev_017', 'ev_018'] -- this is a 'where you're exposed' signal; do not promote as diffusing reach

## 2. Cross-frame object collisions

_None._
## 3a. Hard layer leaks

- **BLOCK** `ev_020` (ad) in frame `l-theanine-calm-nervous-system` -- ad-layer card is inside a frame; counting it as user/creator diffusion reach inflates organic diffusion.

## 3b. Soft layer leaks (competitor ad running organic user pain)

_None._
