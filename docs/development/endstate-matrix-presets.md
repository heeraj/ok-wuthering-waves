# Endstate Matrix — account preset guide

Phase I, Nightmare's End, December 29, 2026. Recommendations are based on
the uploaded Singularity Expansion roster and circuit screens, not a damage
simulation or an assumption of signature weapons. Recheck them for future
cycles. This document is an original checkpoint guide, not a frame-timed macro.

## How to use the update

In Tasks → Triggers → Auto Combat, enable Auto Combat. Set **Adaptive Team
Rotation** to **Endgame challenge (manual entry)**, then choose **Endstate Matrix
preset**. Named choices display boss, circuit, and roster. Auto-match recognizes
the exact equipped roster; Off retains ordinary adaptive matching. Set Off
outside Matrix (the manual endgame scope also covers other challenge modes).
Select the team, resonance modes, circuit and equipment in the game yourself,
then enter/start the fight. No game menus, circuit selection, Vigor spending
or team assignment are automated. The current on-field character is the entry
point, so select the suggested first character before starting if possible.
The Info/Log panel reports matched preset, circuit, advice and actual selected
handoff order. A stale selection is logged, never forces an incorrect roster.

The existing dedicated Augusta, Carlotta/core and Aero Rover/core handlers
are preserved. Other presets use a curated cyclic order with the existing
native and guided character handlers, full Concerto checks, burst protection,
bounded recovery, and the existing generic combat fallback. A native switch
lock can redirect a handoff; a degraded fallback is logged. This update does
not add new verified animation detectors, exact new skill scripts, boss
identification, circuit proc confirmation, or automated dodge/parry logic.
Manual defense is still supported. In particular, compare the intended
checkpoints below against live logs before calling a rotation optimized.

## Allocation and circuit selection

These are starting recommendations, not a mandatory battle order. Because
HP carries over, use an appropriate team for the next living boss and leave
well-built teams for later high-value rounds if the earlier rounds can be
cleared with backups. For a three-team Stability Accords attempt, consider
Carlotta, Aemeath and Augusta or Xuanling depending on your builds and the
boss sequence. For Singularity Expansion use remaining Vigor as needed.

| Group | DPS | Partner | Support | Circuit | Best matchup / avoid |
|---|---|---|---|---|---|
| 1 | Carlotta | Zhezhi | Buling | General Enhancement | Heron, Feilian; Mimic also good |
| 2 | Aemeath | Lynae | Mornye | Enhancement: Tune Break | Hyvatia; manually use Tune Rupture modes |
| 3 | Augusta | Iuno | Shorekeeper | Basic DMG Enhancement | Feilian, Heron; avoid Suhsin |
| 4 | Xuanling | Rebecca | Chisa | Enhancement: Negative Status | Suhsin, Feilian; avoid Heron |
| 5 | Phrolova | Roccia | Cantarella | Basic DMG Enhancement | Mimic, Feilian, Suhsin; avoid Heron |
| 6 | Galbrena | Rebecca | Mornye | Basic DMG Enhancement | Heron/Mimic; Suhsin possible |
| 7 | Cartethyia | Aero Rover | Baizhi | Enhancement: Negative Status | Hyvatia/Heron; avoid Feilian |
| 8 | Jinhsi | Yinlin | Buling | General Enhancement | Feilian/Heron; avoid Hyvatia |
| 9 | Camellya | Sanhua | Verina | General Enhancement | Suhsin/Mimic; avoid Heron |
| 10 | Hiyuki | Changli | Shorekeeper | Enhancement: Negative Status | Heron/Feilian; experimental without Chisa |
| 11 | Jiyan | Mortefi | Baizhi | General Enhancement | Suhsin/Hyvatia/Heron; avoid Feilian |
| 12 | Zani | Phoebe | Verina | Enhancement: Negative Status | Feilian/Heron/Suhsin; avoid Hyvatia |

The 12 groups consume 36 Vigor (30 distinct characters). Rebecca, Mornye,
Shorekeeper, Buling, Baizhi and Verina appear twice, everyone else once.
Verify actual Vigor and portraits; no unowned or trial-only characters
are intentionally assigned. Matrix restricts weapon/Echo reuse across
teams; choose demo builds where necessary and verify any second-use support
equipment with the in-game lineup validation. We do not know current
weapon, Sequence, Er or Echo for most of this roster. For a real test, log
the actual equipment and mode before spending Vigor.

Alternatives (replace groups, do not add on top of the main allocation):
- Xuanling / Rebecca / Shorekeeper and Hiyuki / Changli / Chisa can replace
  groups 4 + 10 together. This frees Chisa to supply Hiyuki's status synergy,
  while Xuanling still gets Rebecca's Heavy amplification.
- Aemeath / Denia / Chisa, Fusion Burst mode, Negative Status circuit, is a
  strong alternative for Suhsin or Mimic when Hyvatia is already cleared.
  Replace group 2 and free Chisa from group 4 or 10 as appropriate. It
  cannot be combined with both other Chisa presets. Use the available
  Shorekeeper Vigor or drop the conflicting backup group.
- Use the in-game special Computational Support only when eligible unused
  five-star support slots can be sacrificed without losing a better team.
  The screenshot shows a +45% damage-taken circuit and two available uses;
  do not consume a reserved character or gear just to trigger it.

## Why the circuits

Screen values (Phase I): General improves overall damage taken by 20%
and specifically skill damage taken by 20%. Negative Status adds 25%
damage taken for 30 seconds on a status-inflicted target and boosts
Fusion Burst damage taken by 80%. Basic DMG Enhancement is not a generic
Basic Attack buff: it gives a 2-second 25% damage boost on shield gain,
65% Echo-skill damage, and 25% personal damage after Unison Response for
30 seconds. Tune Break grants 25% team damage for 30 seconds on Tunability
Shifting; the rest of the circuit includes Tune-specific conditions.

Heron resists Havoc; its bonus requires actual Tune Concord Shifting, not
just an ordinary break. Hyvatia resists Spectro and favors actual Tune
Rupture damage. Feilian resists Aero plus has damage reduction that is
mitigated by repeated Tune Break hits. Suhsin resists Electro and rewards
Unison Response specifically, not an ordinary Intro; it may lose its
resistances after the required stacks. No owned dedicated Unison/Concord
pair is verified in the screenshot. Mainline nonmatching teams are
therefore alternatives based on elements and their own circuit, not
claims to proc those boss mechanics. Mimic is the neutral matchup.

## Rotation checkpoints

**Notation**: E = skill, R = Liberation, Q = Echo, B = basic, H = held
basic/heavy. An Outro arrow requires observed full Concerto and successful
handoff. A Fury/Forte gauge differs from Concerto and Resonance Energy.
Do not use a fixed attack count after an interrupt or with a different
weapon; confirm the gauge, attack state, cooldown and intended hit first.
When equipment lacks Concerto/Energy effects, add a kit-appropriate filler
sequence only if needed. This is the intended manual reference for live
validation; not every native detector can verify every checkpoint yet.

### 1. Buling → Zhezhi → Carlotta → Buling

Buling: enter with healing skill, use the appropriate basic/Heavy
trigrams to obtain both Yin/Yang, use Harmony Liberation, Echo and Outro
with full Concerto. Zhezhi: Intro, fill Forte, E and conjuration Heavy;
complete the three enhanced E teleports, use R and Echo (if Moonlit, Echo
near the outgoing handoff). Carlotta: enter with Zhezhi's skill/Glacio
amplification; two E actions, aerial basic and enhanced H when Substance
is filled; R stance, four follow-up shots and final strike, then refill
with E pair. If R unavailable or a shot was interrupted, check stance
and cooldown rather than immediately replay or swap. Buling uses Rejuvenating
Glow if available; weapon-specific Concerto checks matter. Existing Carlotta
dedicated profile retained; this is not a new frame-perfect opener.

### 2. Mornye → Lynae → Aemeath → Mornye

Mornye: if no Intro, build Rest Mass with E/B and heavy into wide-field mode;
with Intro, go straight to enhanced field. Use inversion Heavy, field/R,
Echo and finish Concerto. Lynae: manually select Tune Rupture; activate
her R, charge the full heavy, perform all three enhanced jump stages and
aerial finisher before passing to Aemeath. Aemeath: Tune Rupture selected;
Mech entry and flight, first R, finish Mech basic chain, alternate the
enhanced skill into human-form basics and back, charged Mech II Heavy,
second R finisher and enough final hits to Outro. Do not leave after R1.
Use Tune Break when the mechanic becomes available. With lower ER, verify
R1 availability before starting the amplified burst; do not stall for
fixed cooldown or confuse R2 with R1 energy cost.

### 3. Shorekeeper → Iuno → Augusta → Shorekeeper

Shorekeeper: build Forte and use held attack, E with Variation proc,
Q for Fallacy, finish R late before Outro; return on the enhanced Intro
after the two allied Intros if still in field. Iuno: E before R for
Stonard R5, fill lunar resources and finish Absolute Fullness. Pass
directly to Augusta without an intermediate switch. Augusta: collect
Forte/Majesty, shield and enhanced skill chain; spend second Liberation
in the intact Heavy amplification window, complete sunborne strikes and
finisher before returning to Shorekeeper. First-intro/pre-fight setup is
not injected by shared combat: present native/dedicated profile begins
at current actor. Known supplied builds: Augusta Thunderflare Dominion R1,
100% ER; Iuno Stonard R5, 109.2% ER; Shorekeeper Variation R5, 255% ER.
Do not demand ER for Augusta's second Liberation; verify Majesty/Forte
and R2 readiness independently of R1. Manual dodge if interrupted.

### 4. Chisa → Rebecca → Xuanling → Chisa

Chisa: fill Forte with basics, skill and Liberation as available;
complete enhanced saw/heavy sequence, apply Havoc Bane and exit with
full Concerto. Rebecca: use skill, both weapon modes and Heavy sequences
to fill Fervor, land finisher and R for team ATK; pass directly into
Xuanling (Heavy amplification expires on swap). Xuanling: Q early,
Azure basic sequence, switch to Feather, use Feather H and aerial
follow-up, three bloom attacks, R then return to Azure and consume the
enhanced heavy. Confirm the four Plume-building events, not merely E
key presses. Don't introduce double-Feather quickswap before the stable
loop is verified. With Suhsin, Xuanling is the damage dealer—not an
assumed Unison proc from Rebecca.

### 5. Phrolova → Roccia → Cantarella → Phrolova

Start on Phrolova if possible: collect six notes using basic finishers,
E, enhanced attacks and Q; consume Forte with Scarlet Coda, R summons
Hecate, then Outro. Roccia: Intro, finish the fourth basic, R, E and
all three airborne bounces; cast Echo and use full Outro. Cantarella:
use Intro and her transform/extra Echo casts in the appropriate window,
finish enhanced Perception Drain on field, then full Outro to Phrolova.
Phrolova uses enhanced Intro on the return and repeats note-building,
Forte and R. The team depends on Hecate continuing off-field rather than
treating every character as a conventional healer → sub-DPS → DPS cycle.
If signature not owned, check actual damage/weapon conditions; restore
complete Echo timing before blaming missing ER (Phrolova R has no normal
energy cost).

### 6. Mornye → Rebecca → Galbrena → Mornye

Mornye uses the same enhanced Heavy/field loop as group 2. Rebecca
builds and spends Fervor, finishes R and full Outro. Galbrena uses
her stance skills, transformed basic/heavy chain and finale; account
for Sinflame and the additional Afterflame from distinct team Echo
casts while in the appropriate state. Finish the burst before swapping.
Rebecca/Mornye are available alternatives, not Galbrena's premium
dedicated Echo buffer. If they are out of Vigor, this group is skipped.

### 7. Baizhi → Aero Rover → Cartethyia → Baizhi

Baizhi fills You'tan Forte, consumes it via skill/heavy, heals, R, Echo,
then Outro to Rover. Aero Rover builds Forte and uses the enhanced skill
and Liberation to establish Erosion support. Cartethyia generates her
swords in small form, completes retrieval and transforms via Liberation;
finish empowered attacks, consume Erosion for the enhanced finisher and
return from transformation before handoff. Do not force this preset
unless Aero Rover is positively recognized; no other element is a
substitute. Existing dedicated core handler is reused.

### 8. Buling → Yinlin → Jinhsi → Buling

Buling completes the healing/array setup from group 1. Yinlin: apply
marks via skill/basic targets, fill Judgment Points, land enhanced
Heavy to turn them into coordinated-damage marks, R/Q, full Outro.
Jinhsi: Intro, enhanced attack/incarnation chain, build Incandescence
through coordinated damage where available and finish enhanced skill;
R as available, confirm the final nuke before leaving. Yinlin's
targeted Outro is not the perfect match but coordinated damage helps
stacking; Buling supports skill damage. First test whether stack gain
is adequate, not just cycle length.

### 9. Verina → Sanhua → Camellya → Verina

Verina: build and spend Photosynthesis Energy via heavy or aerial
attacks, heal, R for coordinated attacks, Q, full Outro. Sanhua: Intro,
E/R to place ice, time the held heavy release within its moving
Forte window and detonate all ice; if interrupted, verify detonation
and regenerate missing Concerto before Outro. Camellya: receive Basic
Attack amplification, execute normal/enhanced stance chain, release
Ephemeral/budding burst when ready, finish buffed basics then return.
No skipping enhanced attacks merely because Concerto is full.

### 10. Shorekeeper → Changli → Hiyuki → Shorekeeper

Backup only. Shorekeeper late R as in group 3. Changli: accumulate
Enflamement with True Sight attacks, enhanced Heavy, R and next enhanced
Heavy if ready; shorten timing so Hiyuki receives Liberation amplification.
Hiyuki: fill Chafe-related resources, use Frost Splinter and first R,
complete enhanced basic and skill pairs; spend the enhanced finisher
and second R before Outro. If status and damage are inadequate, use the
Chisa variant (swap allocation with Xuanling), rather than extending
ordinary basic spam indefinitely.

### 11. Baizhi → Mortefi → Jiyan → Baizhi

Baizhi complete healing/Concerto phase (as group 7). Mortefi: build
Annoyance through basic and E, consume enhanced E; R for coordinated
attacks, Q, full Outro directly to Jiyan. Jiyan: R stance, empowered
Heavy attacks and available skill, finish Qingloong phase without
swapping out during Mortefi's amplification. Check ER on both if R
is not ready during the next loop. Use manual dodge when the boss
knocks him out of the attack sequence.

### 12. Verina → Phoebe → Zani → Verina

Verina completes healing/Outro phase. Phoebe manually uses Confession
stance (not DPS Absolution), applies Frazzle using enhanced attacks/E,
R and Q; pass onto Zani. Zani fills first Forte, uses enhanced skill,
enters Inferno via R and completes two Nightfall chains with enough
Blaze, then final R and normal skill follow-up, full Outro. Do not
assume advanced three-Nightfall quickswap at S0 with only Phoebe as
Frazzle supplier. Zani can use her skill parry manually to accelerate
the combo if appropriate; bot does not add automatic parry.

### Alternate Fusion team
Chisa → Denia → Aemeath. Select Fusion Burst on Aemeath manually; Chisa
applies status and gives support, Denia builds the Fusion Burst setup
and passes to Aemeath; use her two-form and two-Liberation sequence
from group 2 adjusted for this mode. It is a strong generalist setup,
but mutually exclusive with Chisa's other allocations. No advanced
quickswap or mode-detection change in this update.

## Calibration checklist

For each preset, record actual equipped gear, resonance sequences,
ER, selected Resonance Mode, boss, circuit, whether an Intro/Outro
occurred, burst milestones, number of accepted manual dodges and
interruptions, and the damage/score. Validate two uninterrupted loops
and one manually dodged loop. Watch for the logged "degraded" handoff or
generic fallback. This build tests roster order and wiring, not the
whole combat sequence or score; Tune Break is still manual unless the
existing native routine already uses it. Reassess if the Matrix cycle
changes.

References:
- Current phase and equipment constraints:
  https://gachafans.com/wuwa/guides/endstate-matrix-guide
- Character guides (mechanics/rotation reference, not copied macros):
  https://www.prydwen.gg/wuthering-waves/characters/
- https://www.prydwen.gg/wuthering-waves/characters/aemeath
- https://www.prydwen.gg/wuthering-waves/characters/lynae
- https://www.prydwen.gg/wuthering-waves/characters/yangyang-xuanling
- https://www.prydwen.gg/wuthering-waves/characters/rebecca
- https://www.prydwen.gg/wuthering-waves/characters/phrolova
- https://www.prydwen.gg/wuthering-waves/characters/cantarella
- https://www.prydwen.gg/wuthering-waves/characters/carlotta
- https://www.prydwen.gg/wuthering-waves/characters/zhezhi
- https://www.prydwen.gg/wuthering-waves/characters/augusta
- https://www.prydwen.gg/wuthering-waves/characters/hiyuki
- https://www.prydwen.gg/wuthering-waves/characters/zani


## 29 December 2026 — Heron rotation recovery calibration

Observed test: Carlotta / Zhezhi / Buling, 3,921 team points, Heron
35.55% remaining. The game briefly hid the party HUD after Carlotta's ninth
requested burst R, causing a fresh field; Zhezhi subsequently stalled on
full Forte with E unavailable and the previous policy degraded to original
Auto Combat (unrestricted handoffs). Manual switch inputs are not counted
as bot-confirmed Outros.

Manual-entry Endgame now retains a fixed planned recipient and keeps guarded
recovery on the current actor. A short interrupted HUD gap (at most five
seconds) can restore the observed field checkpoint only for the same recognized
roster, profile and current actor object. Different actors/rosters reselect.
Recognized Carlotta and Zhezhi use guided field steps instead of native
quickswap interlock. Zhezhi attacks while her skill is unavailable. Carlotta
checks actual R cooldown after the burst before any normal handoff; a late
ambiguous cooldown uses paced attacks, not a fresh Liberation opener.
A degraded handoff still requires two fresh full-Concerto readings and no
protected burst; it is not verified optimal combo completion or buff uptime.
An unsafe HUD, unknown form, deceased character or stage end can still stop
or pause inputs. Original short-world combat and non-endgame scope are unchanged.

Current Buling build supplied by user: Lv90; Variation R1 Lv90 (8 Concerto
per eligible Skill, 20s cooldown); 213.8% ER; 22,738 HP; 1,330 ATK; 35.1% CR;
150% CD; 5-pc Rejuvenating Glow, Phantom Fallacy of No Return main.
Use the actual gauge, not the R5 Variation expectation. Log trigram row and
pair types; if at full Concerto after two build rounds and R is actually
available, request R without requiring a perfect pair-classification reading.
Unverified trigrams are not treated as successful Harmony. Do not charge with
an unreadable or insufficient trigram row.

For the next manual-entry Heron A/B test, select Buling on field before
engaging; expected cycle is Buling → Zhezhi → Carlotta → Buling, with full
Concerto at each bot-controlled handoff. Manual dodge/parry remains available.
Score, successful attacks, buffs and actual live timing require another game run.
