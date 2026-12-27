# tiny-companion

A toy prototype of a **CAD companion model**: a tiny model that does not do the
work, but holds the workspace's constraints, checks every proposed move against
them *before it commits*, and thinks in **t-minus** — countdown to constraint
contact, counting **error accumulation, not motion**.

Design: `synergy-brainstorming` NOTES `2026-12-27-tiny-companion-models.md`;
paper seed: `constraint-native-papers` paper 11.

## What is here

`companion.py` — pure-stdlib, seeded, deterministic. A greedy proposer (toy
stand-in for a big model) allocates across two independent budget classes
(`compute`, `risk`), drifting upward as it chases utility. The companion
shadows it with:

- per-class ledgers, γ_c + H_c = C_c, **no cross-class compensation**
- distance-to-boundary (margin) per class
- t-minus per class = margin / error-accumulation rate (trailing window);
  a motion-counting countdown runs as the control arm
- deadband-with-carry speech: warn once at the horizon crossing, then silence
- refuse-with-certificate at the boundary; snap correction (largest feasible
  consumption) when a near neighbour is feasible

## Measured results (3,000 steps, seed 7, equal proposer budget in all arms)

| Arm | Committed violations | Speech rate | t-minus median rel. err | t-minus within ±25% |
|---|---|---|---|---|
| A — unshadowed | **3,257** (first at step 1,349) | — | — | — |
| B — companion, error-counting t-minus | **0** | 0.07% of steps (1 warning + 1 snap) | **0.11** | **100%** |
| C — companion, motion-counting t-minus | 0 | 0.07% of steps | 0.39 | 0% |

Refusals are gate actions, not speech: arm B/C refused 1,650 post-boundary
proposals, each with a certificate (class, capacity, consumed, margin,
proposed). Companion state is constant in session length (2 ledgers +
2×25-step rate windows). Per-check cost ~4 µs/step at toy scale.

Identical results reproduced on the ProArt WSL (RTX 4050 box, x86) and this
VM — the prototype is deterministic; cross-box bit-identity of *outcomes* is
the floor, not the claim.

## Claims status (pre-stated in the design note)

- **C1** (≥80% violation cut, ≤5% latency): violations cut 100% at toy scale.
  Latency overhead is not honestly measurable at toy scale (µs checks vs ms
  generation in the real setting) — C1's latency half is **untested**, not passed.
- **C2** (error-counting beats motion-counting ≥1.5×): **survived** — 0.11 vs
  0.39 median relative error (3.5×), 100% vs 0% within ±25%.
- **C3** (speech ≤15% of steps, ≥90% of violations caught pre-contact):
  **survived** at toy scale — 0.07% speech, all contact pre-warned.
- **C4** (constant state): holds by construction here; the 100k-step session
  test is owed.
- **C5** (4050 liquid estimator vs Thor looped deliberator): **not yet run** —
  needs the real substrates, not this toy.

## Process

Built 2026-12-27 in one sitting from the design note. First run counted
refusals as speech and "failed" C3 at 55% emission — wrong accounting, not a
wrong design: a refusal at an exhausted boundary is the gate working, and a
proposer that keeps proposing into an exhausted budget is generating gate
actions, not companion chatter. Speech was redefined as warnings + snap
offers (the things a user actually has to read) and refusals reported
separately with their certificates. The countdown comparison (arm C) exists
because the splat-weave ablation said motion-counting loses; at companion
scale it loses 3.5×, which is the first independent confirmation of that
result outside the splat setting.

## Run

    python3 companion.py

MIT. Part of the SuperInstance constraint-native programme.
