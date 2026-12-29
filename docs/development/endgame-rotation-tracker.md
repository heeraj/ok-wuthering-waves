# Endgame rotation tracker and roadmap

Last updated: 2026-12-29.
Current combat baseline: [`9a46305`](https://github.com/heeraj/ok-wuthering-waves/commit/9a46305e1d69afe7c2dd091c7a347e06ce1b8cd7).
Read the [changelog](endgame-changelog.md) for implemented changes and the
[Matrix guide](endstate-matrix-presets.md) for suggested teams/circuits.

## Status key

- **Implemented / offline:** code exists or a specific mock/offline check passed; not a live-combat guarantee.
- **Live reported:** a human observed gameplay; not independently measured and not necessarily reproducible with another build.
- **Needs retest:** a fix exists or improvement was reported, but more full cycles are required.
- **Open / research:** known defect, missing checkpoint or proposed improvement; no claim of implementation.

## Latest live observations

These are sanitized, user-reported observations from preview testing, not a
benchmark. Build, gear, circuit, starting HP and timing were not consistently
recorded for earlier trials. Percentages below are remaining boss HP, not damage
multipliers. Exact builds must be rechecked before direct comparisons.

| Mode / boss | Team | Observation | Status |
| --- | --- | --- | --- |
| Tower / Hazard Tower | Augusta / Iuno / Shorekeeper | Two full rotations and Shorekeeper perfect Intros reported; later Augusta was interrupted and stalled below half HP. | Needs retest: preserve opener, late realm, perfect Intro and same-field recovery. |
| Matrix / Impermanence Heron | Carlotta / Zhezhi / Buling | 3,921 team points; result 35.55% HP remaining. Carlotta repeated a field cycle, followed by manual support switch and apparent unplanned swaps. | Open: honor burst phase and planned Concerto handoff; verify actual Buling support build. |
| Matrix / Heron → Hyvatia | Jiyan / Mortefi / support | Heron cleared, Hyvatia 98.93% HP remaining. Missing initial setup and purposeful quick-swaps reported. | Open: dedicated opener and buffed Liberation window. |
| Matrix / multiple bosses | Cartethyia / Aero Rover / support | User requested better control of six green Aero Erosion stacks and Rover/support buff order. | Open: stack measurement and final Liberation checks. |
| Matrix / Suhsin | Jinhsi / Yinlin / support | Need coordinated-attack stacking, early setup where appropriate, and Moonlit Heron handoff discipline. | Open: test Incandescence buildup and buffed nuke. |
| Matrix / Suhsin | Phrolova / Roccia / Cantarella | Earlier attempt left about 37% HP; retest result showed 29.86% remaining. User reported the improved rotation went well. Starting HP/time/circuit equivalence not established. | Live reported / needs repeat: switch-only Maestro, Roccia and Cantarella checkpoints. |
| Matrix / Suhsin → Mimic | Camellya / Sanhua / Verina | Cleared remaining Suhsin, then Mimic was about 90% HP. Sanhua left with nearly full Concerto; manual switch back was needed to obtain Camellya's Intro. | Open regression: strict handoff and correct regular Heron timing. |
| Tower / unspecified | Lingyang / Sanhua, optional Baizhi | Repeated skill attempts without enhanced state or confirmed hit, then stalled; added Baizhi also failed to start attacking in a reported run. | Open: targeting, phase detection and optional support entry. |

No result is yet recorded here for the next proposed Aemeath / Lynae / Mornye
test. Keep a separate entry for each new attempt instead of silently overwriting
an older result. Avoid posting raw screenshots, UIDs, credentials or personal
account builds in the public tracker.

## Rotation improvement backlog

| Priority | Team / subsystem | Next verification or change | Definition of done |
| --- | --- | --- | --- |
| High | Camellya / Sanhua / Verina | Recheck Concerto on fresh frames before planned Sanhua → Camellya; regular/Phantom Heron if explicitly equipped immediately before valid handoff. Investigate unexpected native switch or recovery handoff. | Two consecutive valid planned handoffs, no premature switch and no fabricated Intro; interruption/missed-Echo case tested. |
| High | Carlotta / Zhezhi / Buling (and Mornye variants) | Confirm support opener, Zhezhi Forte/skill chain and Outro, Carlotta R stance/shot progress and exit; do not restart a second full field pass after a completed burst. | Complete buffed burst and next support handoff twice; recover a missed shot without repeated R spam. |
| High | Lingyang / Sanhua / optional support | Guard target acquisition, enhanced Forte state, skill cooldown and lion dance phase; recover same-field before degrading. | No repeated ineffective E loop; log cause and resume or safely pause when target state is lost. |
| High | Augusta / Iuno / Shorekeeper | Validate Augusta-first setup and direct pass-back conditions, shield/stack and Majesty checks; preserve late Shorekeeper realm and healing. | Two or more uninterrupted cycles with observed Intros and successful interrupted-fight recovery; no premature support swap. |
| High | Phrolova / Roccia / Cantarella | Retest immediate switch-only post-R path, Hecate activity, teammate skill/Echo sequence and correct return. | Repeat two cycles and one interrupted cycle; log verified full vs explicitly degraded partial handoffs separately. |
| High | Cartethyia / Aero Rover / support | Verify Aero Rover form/Outro, sword states and six-stack Aero Erosion preservation (or correct alternate stack plan), final R and return. | Checkpoints are based on observed signals, no inventing stack count; two cycles and interrupted recovery. |
| High | Jiyan / Mortefi / support | Separate opener from steady-state loop; use only intentional pre-buff quick-swaps, then full Mortefi Outro to Jiyan. | Verify Resolve, Mortefi R, intended Intro and complete Jiyan burst before normal swap. |
| High | Jinhsi / Yinlin / support | Research and implement appropriate opening, Incandescence gain through coordinated attacks, Unison/Outro conditions and Moonlit Heron timing. | Confirm resource evidence and skill multiplier window; distinguish normal vs special Outro, test interrupted and no-hit cases. |
| Medium | Buling / universal supports | Record gear-dependent Concerto differences, healing/Forte checkpoint and appropriate Liberation opportunity; do not assume refined weapon. | Test alternate support substitutions with same recipient and no stale resource state. |
| Medium | Other Matrix presets | Aemeath / Lynae / Mornye, Galbrena, Xuanling, Hiyuki, Zani and other listed alternatives: validate their own burst, buff and resource checkpoints. | Per-preset first/steady cycle, interrupted fight and correct boss/circuit selection. |
| Medium | Universal recovery | Keep intended route/progress across short interruptions; distinguish death, stage transition, missing HUD, manual swap and genuine stall. | Continue when stage/party are verified; explicitly log degraded/native continuation or pause; do not claim success without result evidence. |
| Medium | Shared endgame modes | Repeat live coverage below without accidental navigation or attacks during read-only waits. | Correct combat entry, bounded wave/room continuation, clean stage end and no unintended retry. |

Detailed research notes: [Cartethyia, Jiyan and Jinhsi](advanced-rotation-research.md);
[Phrolova regression](phrolova-maestro-recovery.md) (earlier rationale; latest
behavior is documented in the changelog). Owner priority can change after new tests.

## Mode coverage and validation

| Game mode | Integration available | Live validation status |
| --- | --- | --- |
| Tower of Adversity | Assisted task and shared manual-entry scope | Individual live trials reported; continued regression testing needed. |
| Endstate Matrix | Shared manual-entry scope and advisory presets | Multiple live trials reported; known rotation issues above. |
| Whimpering Wastes | Shared manual-entry scope | Needs dedicated wave-transition and final-result tests. |
| Tactical Hologram | Shared manual-entry scope | Needs dedicated live boss/interrupt/result tests. |
| Fantasies of the Thousand Gateways | Shared manual-entry scope | Needs dedicated room-transition and result tests. |
| Weekly / overworld bosses | Bosses and instances (or All combat) | Needs separate live coverage. |
| Tacet Suppression / Forgery / Simulation | Optional shared on-demand combat where supported | Needs per-task live coverage; no new navigation claim. |
| Ordinary world | Native fast combat or optional adaptive scope | Verify scope does not prolong short encounters when disabled/boss-only. |

## How to record each new test

Copy this template into a new dated observation or issue; keep raw traces local
and remove account-identifying details from any shared excerpt.

```text
Date (local) / commit SHA:
Mode / stage / boss:
Combat entry: assisted Tower / shared Auto Combat
Team and slot order / starting character:
Rotation profile or Matrix preset / circuit:
Relevant gear policy (e.g. regular Heron slot, Nightmare Heron, none):
Starting HP / ending HP / score / stage time (if shown):
Planned handoff sequence:
Observed handoff sequence and full Concerto / Intro evidence:
Burst / Forte / Liberation checks:
Manual dodge/parry/switch or other intervention:
Stall/interruption and recovery outcome:
Pass / partial / failed / not observed:
Sanitized log evidence (optional):
Follow-up / retest needed:
```

For numerical comparisons, use the same boss, stage, build, gear, circuit and
starting resource/HP state; report differences rather than assume they match.
If a result is unknown, say unknown. A sent key, accepted switch or timer loss
does not itself establish a successful hit, buff, Intro or clear.

## Maintenance routine

1. Every gameplay change: add the feature/fix, commit reference if known,
   validation scope and remaining limitations to the [changelog](endgame-changelog.md).
2. Every live trial: append a sanitized observation, mark its build and any
   manual intervention, and update the corresponding backlog status.
3. A failing offline test remains a failure until a passing rerun is observed;
   document focused versus full-suite coverage and avoid bypassing launcher checks.
4. Mark an issue resolved only when its acceptance checks pass; keep an
   understandable history of regressions and follow-up fixes.
5. Update the README's current summary as major capabilities change. Keep
   upstream release notes intact and do not publish a version/tag until explicitly
   prepared and approved.
