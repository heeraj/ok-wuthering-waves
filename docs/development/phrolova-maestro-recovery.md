# Phrolova / Roccia / Cantarella — Matrix regression (2026-12-29)

Observed user test: Phrolova's R animation returned normally at 14:38:52,
but the generic native continuation saw 89% Concerto and started the
ordinary Phrolova routine again. Retargeting blocked for ~7 seconds. A
subsequent active-slot change reloaded Phrolova as Jiyan (0.615 versus
the earlier ~0.90 Phrolova match); the entire route was rebuilt in error.
Roccia then handed off to the misidentified slot rather than Cantarella.

## Intended route
Phrolova -> Roccia -> Cantarella -> Phrolova, regardless of slot order.
Phrolova builds notes and uses Scarlet Coda before Liberation; Hecate
continues off-field. Roccia's heavy attacks benefit from Phrolova's Outro;
Roccia passes Havoc/basic amplification to Cantarella. Cantarella's
skills and Echo casts support Hecate, then her Outro buffs Phrolova.
The existing native routines remain the baseline, not a measured
frame-perfect implementation.

References:
- https://www.prydwen.gg/wuthering-waves/characters/phrolova
- https://www.prydwen.gg/wuthering-waves/characters/cantarella
- https://wuwaguide.kurogames.com/en/?role_id=1608&strategy_id=14083

## Recovery
- Keep the existing successful R animation timestamp as estimated Maestro
  evidence until the next switch-in or nominal 24-second duration expires.
- Try verified full-Concerto handoff first. If still partial, use up to two
  short normal-attack Hecate cue passes, never restart ordinary E/R.
- In the shared adaptive engine only, preserve Hecate by permitting one
  deliberate Phrolova -> Roccia partial handoff if required. Never mark an
  Intro unless the existing switch engine observes full Concerto.
- For the explicit endgame scope, a fresh two-read stable manual slot
  change during this exact trio's Maestro phase preserves roster identity,
  character objects, order and timestamp. A changed count/uncertain slot,
  revive screen or expired stage is not adopted.
- Limit post-R retarget waits to 0.8s for this trio with positive health
  evidence; continue only with current-slot HUD and fresh enemy health.
- Give Roccia/Cantarella one opportunity for a ready teammate Echo before
  full-Concerto handoff if native execution did not request it. Respect
  separately selected Heron timing.
- No new automatic dodge/parry actions, no changes to other team orders,
  and no automatic Matrix navigation.

## Validation and remaining limitations
The new focused unit tests exercise fixed order, Maestro continuation,
full-vs-partial swap, expired/switched-in R markers, and stable/unstable
manual slot reconciliation. The prior six Heron tests remain passing.
These are mock-based checks, not live damage/animation validation.
The 89% observation may be actual missing Concerto or an imperfect ring
measurement. No global threshold relaxation. No new portrait template or
direct Hecate visual detector. Exact notes, successful hits, coordinated
attack cadence, and Cantarella's full enhanced chain still require a
recorded live trial. The dedicated Tower task retains its normal full
Concerto requirement; the partial switch is shared adaptive only.
