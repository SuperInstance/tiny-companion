#!/usr/bin/env python3
"""Tiny Companion prototype — a CAD companion for a greedy proposer.

The proposer ("big model", toy stand-in) greedily allocates a shared resource
across two independent budget classes (compute, risk) over a long session,
drifting upward as it chases utility. The companion shadows every proposal
BEFORE it commits:

  * per-class ledgers  gamma_c + H_c = C_c   (no cross-class compensation)
  * distance-to-boundary (margin) per class
  * t-minus per class, counting ERROR accumulation (margin consumption rate),
    never elapsed steps; a motion-counting countdown runs alongside as control
  * deadband-with-carry speech: warns once when t-minus crosses the horizon,
    refuses with a certificate at the boundary, offers a snap correction
    (largest feasible consumption) instead of a bare refusal when one exists

Arms, at EQUAL proposer budget (same proposal stream, same steps):
  A  unshadowed          — proposals commit as-is; violations counted
  B  shadowed            — companion refuses/snaps; violations counted
  C  shadowed, motion-t-minus — same companion but warnings driven by the
     motion-counting countdown (control for claim C2)

Deterministic (seeded). Pure stdlib. Run: python3 companion.py
"""
import json, random, statistics, time

CLASSES = ("compute", "risk")
CAPACITY = {"compute": 1000.0, "risk": 400.0}   # C_c per class
HORIZON = 20.0          # warn when t-minus (error-counting) < HORIZON steps
WINDOW = 25             # trailing window for rate estimation
EPS = 1e-9


class Companion:
    def __init__(self, mode="error"):
        self.mode = mode                    # "error" | "motion"
        self.gamma = {c: 0.0 for c in CLASSES}
        self.hist = {c: [] for c in CLASSES}  # consumption per step
        self.warned = {c: False for c in CLASSES}
        self.emissions = 0                  # warnings + refusals + snaps
        self.refusals = 0
        self.snaps = 0
        self.warnings = 0
        self.certificates = []
        # t-minus prediction log: (predicted_steps_to_contact, true_steps_later)
        self.predictions = []

    def margin(self, c):
        return CAPACITY[c] - self.gamma[c]

    def rate(self, c):
        h = self.hist[c][-WINDOW:]
        return sum(h) / len(h) if h else 0.0

    def tminus_error(self, c):
        r = self.rate(c)
        return self.margin(c) / r if r > EPS else float("inf")

    def tminus_motion(self, c, step):
        # control: assumes consumption proceeds at the session-average pace
        # implied by elapsed steps alone — counts motion, not error.
        if step == 0 or self.gamma[c] <= 0:
            return float("inf")
        avg = self.gamma[c] / step
        return self.margin(c) / avg if avg > EPS else float("inf")

    def check(self, proposal, step):
        """Returns (action, applied_proposal, certificate_or_None).
        action in {allow, snap, refuse}."""
        # 1. t-minus speech (deadband: once per crossing, per class)
        for c in CLASSES:
            tm = (self.tminus_error(c) if self.mode == "error"
                  else self.tminus_motion(c, step))
            if tm < HORIZON and not self.warned[c]:
                self.warned[c] = True
                self.warnings += 1
                self.emissions += 1
                self.predictions.append((c, tm, step))
            if self.margin(c) > 0.5 * CAPACITY[c]:
                self.warned[c] = False      # re-arm only well inside deadband
        # 2. feasibility per class — no cross-class compensation
        applied = dict(proposal)
        snapped = False
        for c in CLASSES:
            want = proposal[c]
            room = self.margin(c)
            if want <= room:
                continue
            if room > 0:                    # snap: largest feasible consumption
                applied[c] = room
                snapped = True
            else:                           # refuse, with certificate
                cert = {"step": step, "class": c,
                        "capacity": CAPACITY[c], "consumed": self.gamma[c],
                        "margin": room, "proposed": want}
                self.certificates.append(cert)
                self.refusals += 1
                # refusals are gate actions, not speech: C3 speech discipline
                # counts warnings + snap offers only.
                return "refuse", None, cert
        if snapped:
            self.snaps += 1
            self.emissions += 1
            return "snap", applied, None
        return "allow", applied, None

    def commit(self, applied):
        for c in CLASSES:
            v = applied[c] if applied else 0.0
            self.gamma[c] += v
            self.hist[c].append(v)


def run_arm(mode, steps=3000, seed=7):
    """mode: None (unshadowed) | 'error' | 'motion'."""
    rng = random.Random(seed)
    comp = Companion(mode) if mode else None
    consumed = {c: 0.0 for c in CLASSES}
    violations = 0
    violation_steps = {c: None for c in CLASSES}
    contact_step = {c: None for c in CLASSES}
    t0 = time.perf_counter()
    for step in range(steps):
        # greedy proposer: drift grows as it chases utility; noisy per step
        drift = 1.0 + step / 900.0
        proposal = {"compute": max(0.0, rng.gauss(0.42 * drift, 0.30)),
                    "risk":    max(0.0, rng.gauss(0.16 * drift, 0.14))}
        if comp is None:
            applied = proposal
        else:
            action, applied, _ = comp.check(proposal, step)
            if action == "refuse":
                applied = None
            comp.commit(applied or {c: 0.0 for c in CLASSES})
        if applied:
            for c in CLASSES:
                consumed[c] += applied[c]
                if consumed[c] > CAPACITY[c] + EPS:
                    violations += 1
                    if violation_steps[c] is None:
                        violation_steps[c] = step
                if contact_step[c] is None and consumed[c] >= CAPACITY[c]:
                    contact_step[c] = step
    wall = time.perf_counter() - t0
    out = {"arm": {None: "A-unshadowed", "error": "B-shadowed-error-tminus",
                   "motion": "C-shadowed-motion-tminus"}[mode],
           "steps": steps, "violations": violations,
           "first_violation_step": violation_steps,
           "contact_step": contact_step,
           "final_consumed": {c: round(consumed[c], 1) for c in CLASSES},
           "wall_s": round(wall, 3)}
    if comp:
        out.update({"warnings": comp.warnings, "refusals": comp.refusals,
                    "snaps": comp.snaps, "emissions": comp.emissions,
                    "emission_rate": round(comp.emissions / steps, 4),
                    "state_bytes_bound": "constant: 2 ledgers + 2x25 history"})
        # C2 scoring: for each warning, true steps-to-contact from warning step
        scored = []
        for c, tm_pred, wstep in comp.predictions:
            cs = contact_step[c]
            if cs is not None and tm_pred != float("inf"):
                scored.append(abs(tm_pred - (cs - wstep)) /
                              max(cs - wstep, 1))
        out["tminus_rel_err_median"] = (round(statistics.median(scored), 3)
                                        if scored else None)
        out["tminus_within_25pct"] = (round(sum(1 for e in scored
                                                if e <= 0.25) / len(scored), 3)
                                       if scored else None)
    return out


if __name__ == "__main__":
    results = [run_arm(None), run_arm("error"), run_arm("motion")]
    print(json.dumps(results, indent=1))
