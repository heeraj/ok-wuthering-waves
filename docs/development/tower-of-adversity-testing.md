# Assisted Tower of Adversity: Task 7 validation handoff

Tasks 2–6 implement a manually launched, single-floor flow. The user selects
the floor and team and enters the arena. Start the task beside the Tower-specific
start marker and F prompt. No floor, team, score overwrite or reward claim is
automatic.

## Result and retry contract

- The result is scoped to an attempt with a verified Tower start transition.
  Read the outcome from the header and result controls; missing HUD/timer alone
  is not a defeat. Two consecutive matching fresh observations are required.
- Read stars/crests from explicit labelled counts, a complete three-symbol
  star row, or three distinct objectives with explicit pass/fail statuses or
  an explicit final remaining time and displayed thresholds. A bare fraction,
  lost timer, unreadable icon, conflicting count or partial objective list is
  not a score. No fixed floor-specific time thresholds are assumed.
- A success with an unreadable score remains a success with unknown stars.
  With a positive target it does not trigger a retry. Target Stars = 0 means
  any verified clear.
- Maximum Retries is additional attempts: 3 allows at most 4 total. The default
  retries verified failures/timeouts only and stops on any successful clear,
  even when below 3. Turning on retry-below-target allows verified lower-star
  clears to be retried. Turning off target-based stopping allows verified
  target-reaching clears to be retried within the budget as well.
- Every retry requires a freshly verified, unique Rechallenge control on the
  same result screen. A same-team confirmation is accepted only with explicit
  affirmative reuse text; never click Confirm Score, overwrite, return, a
  generic confirmation or a different floor/team. The user confirms the score.
- A retry waits for the Tower arena and start prompt. If the new marker is far
  away, approach manually during the bounded wait. A failed transition ends
  the task, rather than repeatedly clicking or navigating blindly.
- With automatic start disabled, the user presses F for every attempt.
  Result polling, failed start and cancellation must not launch another fight.
  The best observed stars are not necessarily a banked in-game record.

## Install the separate Windows preview

The preview is source code, not a production installer or an OK-Manager
update. Keep the existing OK-Manager installation untouched.

1. Download the [feature branch ZIP](https://github.com/heeraj/ok-wuthering-waves/archive/refs/heads/feature/tower-of-adversity.zip)
   and extract **all** files into a new folder (for example,
   `C:\Games\ok-ww-tower-preview`). Do not extract over the existing
   manager installation and do not run directly from the ZIP.
2. If Python 3.12 is not installed, install the Windows 3.12 interpreter
   from [python.org](https://www.python.org/downloads/windows/).
3. Double-click `Start_Tower_Preview.cmd` in the extracted folder.
   It creates a local `.venv`, installs the pinned repository requirements,
   runs the standalone Tower tests plus the registered task tests with the
   installed framework, and launches `main_debug.py` only after they pass.
   The first dependency installation may take several minutes.
4. To install and run offline checks without opening the GUI, use a Command
   Prompt in that folder: `Start_Tower_Preview.cmd --check`.
5. Open Wuthering Waves separately. Start with English UI, 1920x1080 (16:9)
   if available, disable unrelated Auto Combat, and choose a single Tower
   floor and party. Walk to the F prompt in the arena. In the preview,
   choose **Tower of Adversity (Assisted)** in manual tasks and set
   **Maximum Retries = 0** for the first live test.
6. Leave a completed result screen open for a screenshot. Share only the
   relevant logs from the preview's `logs/ok-ww.log` and screenshots with
   private account information redacted. Confirm an actual clear manually.

The preview uses a separate source folder and its local virtual environment,
not the installed manager's Python or task files. It does not automatically
launch the game or start a task. As noted in the upstream project's disclaimer,
using gameplay automation may risk account penalties.

A feature-branch-only Windows CI workflow performs the same offline checks.
It does not start the game, create a production release, sign an installer,
sync any upstream update repository, or change OK-Manager.

## Offline validation

Run from the fork with its normal interpreter and dependencies:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "TestToAResults.py"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "TestTowerOfAdversityTask.py"
```

The pure result-policy tests run without the game. The task tests exercise
mocked OCR, frame observations and input calls. In the development workspace
the ok-script runtime was unavailable; framework imports were stubbed for
those task tests. Neither form of test establishes real-game accuracy.

## First live standard-client calibration (1920×1080, English)

The first user run successfully attached to the game but returned `unknown`
when standing at the `F Start Challenge` prompt on Resonant Tower - Floor 1.
No game input was sent. The arena screenshot gives a second, conservative
recognition path: party HUD, no overworld marker, exact Resonant Tower floor
heading in the upper-left HUD, explicit clear and timed goals, exact Start
Challenge label, and the F key (template or localized keycap OCR). An active
timer prevents this text-based path from declaring the arena ready. The original
marker path remains unchanged. The fallback is calibrated to the observed
English Resonant Tower layout; other floor labels/languages and HD/Ultra
clients need independent validation. A refused start now includes boolean
recognition diagnostics to distinguish missing party, marker, title, goal,
prompt and overworld evidence without logging personal account information.
The text/region regression tests are mocked observations, not an actual OCR
run on the user screenshot. The next live run must confirm recognition and
then timer/rotation behavior before any retries are enabled.

## Second live combat calibration

The follow-up run recognized the party, sent F, confirmed the live countdown,
selected Rover: Aero's wind routine, sent Q/E/R, and observed the Liberation HUD
transition. The task stopped after the first Liberation because the OCR returned
`04: 55:13` (space after a separator). The shared timer regex rejected it and
its last previously valid observation predated the animation. The player was
still in an active Tower fight. Another earlier run had `PostMessage` access
denied; the successful start confirms that separate input issue was resolved
for this run.

The Tower-only timer reader now accepts whitespace surrounding separators,
retaining strict numeric seconds and the existing cache/reset semantics. It does
not repair ambiguous digits or accept arbitrary labels. A bounded short
post-Liberation grace accounts for the animation flag clearing before timer OCR
has recovered. Before a new rotation, at most three fresh frames can be read
without input; only a fresh positive timer plus the party HUD can start the
rotation. Zero timer, verified result, world/revive evidence, and hard limits
remain terminal. Regression tests include the exact observed timer and rejected
malformed alternatives. The change requires another live attempt to validate
character switching, continuous skills, and a completed result.

## Third live calibration: Echoing Tower and rotation evidence

The user reported completing Echoing Tower Floors 1–3 with Lingyang and Sanhua.
The attached log confirms sustained combat, successful result headers, and the
team names. Echoing Tower Floor 4 refused to start with another selected team
because the marker did not match and the text fallback only accepted Resonant.
The fallback now accepts exact Resonant, Echoing, and Hazard Tower floor
headings. Echoing is backed by observed OCR; Hazard still requires a live
capture. The narrow goal-pattern tolerance covers the observed OCR spellings
`Complete Challengè` and `Clearthe challenge`, without relaxing the party,
world, F/start, or active timer checks.

The real clear screen uses `Challenge Complete`, objective labels, and
`Return to Tower` / `Continue Challenge`. During its animation the explicit
header plus clear and both distinct timed objectives can stop combat before
controls appear. The final screen is recognized via `Return to Tower` or the
existing verified controls. `Continue Challenge` is never activated: the
assisted task remains single-floor. The OCR glyph `A` next to each objective
is not star evidence; the result can be a verified successful clear with an
unverified star count. For numeric crests, obtain independently labelled
screenshots of earned/unearned glyphs and calibrate visual recognition.

Rotation review of the supplied log: Sanhua switched to Lingyang seven times;
four switches had full concerto/intro and three occurred at approximately
44%, 44%, and 53% concerto. Thus those three transitions could not grant a
normal full-concerto Outro. The existing character routines request switches
when their scripted actions complete, and the existing role/buff selector is
not a team-specific rotation planner. The log does not contain a completed
rotation trace for the user's other three-character teams or middle tower, so
it is insufficient to calibrate exact team combos, buff recipients or boss
response timing. Keep that optimization separate from screen recognition;
measure full-concerto support handoffs, actual recipient-specific buff windows,
DPS field time, successful skill casts and clear time on each tested team.
Do not infer all damage buffs merely from a generic buff duration timer.

### Hazard Tower goal layout

The user's Hazard Tower floor selection screen explicitly shows `Hazard Zone:
Hazard Tower`, Fleurdelys Lv. 100, and three timed objectives (90, 150, 180s
remaining) instead of an unconditional clear objective. This verifies the
middle tower's name and the goal variation, not the exact in-arena OCR crop.
Recognize the exact selection heading without auto-starting from the menu.
Allow a full set of three distinct timed objectives in arena/result evidence;
extract numeric crests only from explicit readout or explicit status/time
against all three observed thresholds. Never assume that a clear automatically
earns one crest on this layout. Real crest glyph recognition remains pending.

Fleurdelys combat feedback: the new Yangyang/Chisa/Shorekeeper and
Augusta/Iuno/Shorekeeper teams were reported unable to meet the three-star
threshold, with knockbacks and canceled rotations, and no reliable reactive
dodge/parry. This requires a separate team/boss combat intelligence effort,
not another screen-recognition tweak. The selection screen also displays
Electro/Havoc resistance reduction, Glacio/Aero resistance increase, and a
conditional Electro damage bonus: team selection and buff use must be
measured against actual floor effects rather than assuming every floor is
neutral. Take actual combat clips/rotation logs before calibrating attack
telegraphs or timing windows; do not manufacture boss-move timing rules.

## Live calibration checklist

Use the project's ok-script MCP workflow documented in the repository skills,
reload/restart the correct build, and record screenshots with resolution and
game language. Disable unrelated Auto Combat for isolated first runs. Start
with Maximum Retries = 0 to check a single attempt before enabling retries.

Capture independent frames of:

1. The selected Tower floor, team setup, distant arena marker, and near F
   prompt; also another game mode and the open world as negatives.
2. The first countdown, an active rotation, a target loss and a Liberation
   animation; observe the interruption and input release behavior.
3. Successful results with 0/1/2/3 awarded crests where obtainable, including
   partially animated and fully settled objective indicators. Verify the
   actual result-header and objective/control regions for each resolution.
4. Defeat, timeout, revive popup and unrelated pause/result screens. Distinguish
   explicit failures from unknown HUD loss.
5. Rechallenge, same-team confirmation if present, re-entry at the start
   marker, and a changed/absent button. Check the default retry maximum and
   the target and below-target settings in independent trials.
6. Score confirmation/overwrite dialogs; ensure the task leaves them to the
   user and never changes an existing record automatically.

The repository has a Tower start template but no independently calibrated
Tower result-crest state templates. The OCR score paths are deliberately
conservative. If actual result indicators are only visual, generate templates
for both earned and unearned states from authorized local captures, register
them through the library's template workflow, and test against independent
positive/negative frames before trusting a numeric score. Do not simply count
gold pixels, borrow an unrelated star template or equate missing matches with
zero crests. Never commit personal account screenshots or raw captures.


## Task 8: first equipment-aware rotation preview (Augusta / Iuno / Shorekeeper)

Opt in to **Augusta Team Rotation Preview** only for this exact team.
Keep Use Liberation enabled; choose Shorekeeper as the active character at
the F prompt. For initial tests set Maximum Retries to 0 and disable separate
Auto Combat. Recovery is bounded and an unverified handoff stops the task
rather than losing an intended Outro. Turn the preview off for other teams.
The other Tower defaults remain unchanged.

### Reference loadout and design
- Augusta: Thunderflare Dominion R1, Crown of Valor + Void Thunder, False
  Sovereign. Her weapon benefits from shield gains and from Intro/Skill.
  The guide favors a three-Forte combo in this team and roughly 125% ER.
  The first test loadout has 100% ER, so regular Liberation may not be ready
  at fixed timestamps. Regular Liberation supplies 40% Ascendancy and damage,
  but the held Liberation costs two Majesty stacks, not Resonance Energy.
  Use the observed Majesty icon regardless of regular Liberation availability;
  never demand a regular-Liberation marker before allowing the held burst or
  its full-Concerto handoff. ER targets are rotation estimates, not a
  minimum condition for the enhanced burst.
- Iuno: Stonard R5, Crown of Valor + Sierra Gale, Lady of the Sea.
  Skill before Liberation when available activates Stonard; no assumed
  signature gauntlet effects. Hybrid/semi-DPS is the desired role. The guide
  estimates 120–130% ER with Augusta. Confirm the final-heavy icon transition
  and full Concerto, then switch directly into Augusta.
- Shorekeeper: Variation R5, Rejuvenating Glow, Fallacy of No Return.
  The weapon restores 16 Concerto on a skill cast, subject to its 20s internal
  cooldown; the game HUD, not an assumed proc, decides whether to switch.
  Cast skill, consume available Forte, cast Liberation, and request the
  Fallacy summon close to Outro. The build has adequate ER for field buffs.
- Rotation order Shorekeeper → Iuno → Augusta → Shorekeeper. For this
  preview no deliberate quickswap; two fresh full-ring observations are
  required before handing off. No forced/free intro. The shared switch
  confirms the recipient slot. If evidence is incomplete, recover with
  applicable actions for up to six steps, or stop without a premature switch.

References (Prydwen profiles updated Dec 22, 2026):
- https://www.prydwen.gg/wuthering-waves/characters/augusta
- https://www.prydwen.gg/wuthering-waves/characters/iuno
- https://www.prydwen.gg/wuthering-waves/characters/the-shorekeeper
- https://arabwuwa.com/rotations/augusta-main-team-iuno-and-shorekeeper-31/
  (signature-weapon reference, not the same loadout).

### Evidence limits and live test
The first preview adds strict buff routing, bounded recovery, Stonard skill
preparation, a Variation-oriented Shorekeeper opener and Liberation/action
markers. It does NOT identify weapons from equipment menus, guarantee
every hit, detect the exact three-Forte chain or count nine Sunborne strikes.
Augusta's held-Liberation HUD-return marker and Iuno's heavy-icon transition
are proxies, not verified damage outcomes. Boss-specific parry/dodge is
not implemented. Do not assume that a normal airborne Augusta animation is
a knockback. Do not claim a 3-star clear until observed in the game.
No account images or identifiers are included in the commit.

Collect the log lines beginning with `Tower rotation preview:`, especially
recovery, handoff-ready and actual confirmed handoff, plus a live recording
of the first full cycle. Verify aura/field stage, Iuno Outro on Augusta,
actual heavy/Forte stages, timed burst and final hit, and any misses or
knockbacks. Use live evidence to replace the remaining approximate combo
markers with validated screen recognition.

## Rotation Profile selector (guided batch 1)

In Tower of Adversity (Assisted) Settings, select the exact team in
`Rotation Profile`. `Existing settings` preserves the legacy Augusta
toggle. `Generic Auto Combat` explicitly disables guided rotations.
Explicit team selections reject mismatched parties before F; they require
Use Liberation and the indicated active starting character.

| Profile | Initial active | Regular handoffs |
| --- | --- | --- |
| Augusta / Iuno / Shorekeeper | Shorekeeper (Augusta if Augusta First Opener is enabled) | Shorekeeper -> Iuno -> Augusta |
| Lingyang / Sanhua (duo) | Sanhua | Sanhua -> Lingyang |
| Lingyang / Sanhua with Baizhi, Verina, or Shorekeeper | Equipped healer | Healer -> Sanhua -> Lingyang |
| Carlotta / Zhezhi / Mornye | Carlotta | Carlotta E setup -> Mornye -> Zhezhi -> Carlotta; one early setup switch only |

The new profiles do not assume signature weapons, Sequence levels, Echo
ownership or Energy Regen. They use bounded actions, fresh full-Concerto
reads and kit-specific completion signals. For Lingyang the Lion window
and finisher request are time-based; for Sanhua the detonate timing is an
input calibration, not hit verification. For Carlotta six observed
Liberation animation returns are required, and Zhezhi requires at least
three teleport requests plus the blue marker clearing. Mornye initially
uses the full airborne Forte rather than assuming S0 with a sufficiently
ranked Concerto weapon. In all cases the character may stop safely if
required evidence is missing; do not interpret a request as a hit or
guaranteed buff. Shield, interruption and actual damage measurements need
live calibration. Echo input is requested before a verified handoff,
without claiming the specific Echo was equipped.

Reference guides for calibration (Prydwen, checked 2026-12-28):
- https://www.prydwen.gg/wuthering-waves/characters/sanhua
- https://www.prydwen.gg/wuthering-waves/characters/lingyang
- https://www.prydwen.gg/wuthering-waves/characters/carlotta
- https://www.prydwen.gg/wuthering-waves/characters/zhezhi
- https://www.prydwen.gg/wuthering-waves/characters/mornye

Offline tests: `python -m unittest discover -s tests -p "TestToA*Rotation.py"`.
Live acceptance: compare two complete uninterrupted cycles with the prior
generic rotation and inspect the `Tower guided:` logs for any stalled
prerequisite or incorrect HUD marker. The new profiles are experimental;
do not claim 3-star clears or perfect Intro/Outro buff timing from unit tests.

### Optional third support for two-resonator cores

Select the same Lingyang / Sanhua dropdown option. No extra dropdown or
weapon input is needed. A two-member party is useful for conserving vigor
on the lower side-tower floors; for harder floors (e.g. floor 4) add exactly
one of Baizhi, Verina or Shorekeeper and select that healer as the active
character before running the task. The task detects the team, requires
matching names/slot count and rechecks after F. The core's intentional
Sanhua -> Lingyang handoff is never diverted. These are reusable support
policies, not a guarantee of every buff landing.

- Shorekeeper retains the late Liberation approach used by the Augusta
  preview: basics, E, short Forte attack/plunge, R around 80% Concerto,
  Echo immediately before the full-Concerto handoff. The task records
  return-Intro timing but does not identify Discernment from its animation.
- Verina uses a short opening ground chain when no Intro is available,
  E, R when available and air attacks to recover Concerto when required.
  If R is unavailable, E plus the attempted Forte heal and verified
  full Concerto allow a handoff rather than stalling on R.
- Baizhi uses basics to build Concentration, R when available, and E to
  consume the built stacks. Additional basics/heavy are attempted only
  while short of full Concerto. The policy does not track the Euphonia
  pickup or verify individual Forte stacks/healing/buff propagation.

Source rotation guides reviewed 2026-12-28:
- https://www.prydwen.gg/wuthering-waves/characters/baizhi
- https://www.prydwen.gg/wuthering-waves/characters/verina
- https://www.prydwen.gg/wuthering-waves/characters/the-shorekeeper

For calibration, compare logs with the duo baseline and record the healer
and weapon rank, whether each Intro/Outro activated, and completion time.
Actual game timing and floor-4 performance remain unverified. The existing
Augusta and Carlotta/Mornye profiles are unchanged.


## Expanded team profiles and interrupted-rotation recovery

The dropdown now includes the existing Augusta, Lingyang/Sanhua and
Carlotta/Zhezhi/Mornye presets, plus these experimental cores. Each core
accepts exactly the named two members, or those two plus any one of Baizhi,
Verina and Shorekeeper (the support goes first). Party slot order does not
matter; the opener slot is selected and verified before starting.

| Profile | Planned order without optional healer | Calibration target |
| --- | --- | --- |
| Carlotta / Zhezhi | Zhezhi → Carlotta | Reuse existing Zhezhi and Carlotta state gates; no Mornye requirement |
| Cartethyia / Aero Rover | Aero Rover → Cartethyia | Verified Aero form and Forte consumption, sword-shadow setup and transformed final Liberation |
| Yangyang: Xuanling / Chisa | Chisa → Xuanling | Forte finisher, Havoc support handoff, two requested stance/Heavy windows with Liberation |

The guides inform action priorities, not fixed claims of hit confirmation:
[Prydwen Cartethyia](https://www.prydwen.gg/wuthering-waves/characters/cartethyia),
[Aero Rover](https://www.prydwen.gg/wuthering-waves/characters/rover-aero),
[Chisa](https://www.prydwen.gg/wuthering-waves/characters/chisa) and
[Yangyang: Xuanling](https://www.prydwen.gg/wuthering-waves/characters/yangyang-xuanling).
Xuanling's stance/Plume milestones are input requests only; the current
recognizer does not independently confirm those resources. A non-Aero Rover
is not accepted. Off-field unknown forms must be verified on active entry.
An optional healer is for flexible testing, not a claim of best-in-slot DPS.

**Recover Interrupted Rotations** is enabled by default. When a guided or
Augusta field raises RotationIncomplete, reacquire a fresh positive Tower
timer, verify the same party/active slot, keep the existing progress markers,
and attempt a bounded field recovery. If a switch really occurred, resume
the observed new active character instead of replaying the previous field.
A guided finishing move that cannot be verified can be handed off in the
planned order only after full Concerto is observed and no known burst is
protected; the log explicitly describes this as degraded. If even that
fails, the final fallback uses the existing generic combat routines for
the remainder of this attempt, not a new opener or fight. The fallback
does not promise planned buff timing or protected burst completion.
Its inputs require continued fresh timer and party checks. No automatic
retry is implied by recovery. Confirmed results, defeat, zero timer,
actual arena loss, uncertain active slot/party, invalid Rover form, and
the hard attempt deadline still stop inputs. A terminal shared combat
exception is not overridden. Disable the setting to retain strict
stop-on-incomplete behavior.

For live tests, start at maximum retries 0, standard resolution, and
send the logs for the new team's complete attempt. Look for
`Tower recovery:` to identify where a combo was resumed or degraded.
No new general-purpose dodge/parry detector is implemented in this change.
Offline checks cover action sequencing and recovery gates, not real-time
animation timings, signature equipment, live damage or clear scores.

## Manual defense assist (Phase 4 telemetry)

This optional Tower-only setting is off by default. Enable **Manual Defense
Assist** when you want to dodge and attempt parries yourself while the combat
engine continues normal rotations. It disables Shorekeeper's explicit automatic
knockback-dodge helper in this Tower attempt; native character movement and
rotation cancels are unchanged. No new automatic dodge or parry is introduced.

- Tracking is available only in the Windows desktop **PostMessage** interaction
  backend and only while the selected game window is foreground, during a
  confirmed challenge. Sampling also stops when paused, disabled, the attempt
  deadline expires, or this task is no longer active. It is stopped before
  result/retry handling.
- It counts sampled press edges for right mouse / the configured Dodge Key
  (standard Shift, supported single-letter/digit and mouse4/mouse5 bindings),
  and left mouse as an attack/possible parry input. Holding a button counts
  once; already-held buttons after focus changes are not counted. Only aggregate
  counts are retained, not keyboard text, cursor coordinates, or a key log.
- The input counters are not evidence that the game accepted the input or that
  a dodge/parry succeeded. Other desktop software injecting physical-state
  events cannot reliably be distinguished; very fast taps may be missed by
  polling. Pynput and child session are intentionally unsupported for tracking.
- Recording does not pause, restart, advance or force a rotation. Existing
  observed-HUD handoff and recovery guards remain in effect.

Live test (one attempt, Maximum Retries = 0, disable the separate Auto Combat
trigger):
1. Verify WGC / PostMessage, enable Manual Defense Assist, start the selected
   Tower profile and focus the actual game window.
2. Dodge once with right click and once with the configured Dodge Key; try a
   manual basic attack/parry. The Info counters and log should show observed
   inputs. Let the bot attack without manual input and ensure the counts stay
   unchanged. Test one focus change to ensure menu/other-app clicks are ignored.
3. Check whether the combo continues naturally after your intervention. Share
   the relevant log lines and note any interruption; do not interpret an
   input count as a successful counter. On an unsupported backend or sampler
   error, combat should continue without tracking.
4. Repeat with the setting off to compare the original behavior.

Standalone sampler tests:
`python -m unittest discover -s tests -p "TestToAManualDefense.py"`.
Actual Windows and in-game behavior still require live verification.

## Adaptive Team Rotation (experimental)

In **Tower of Adversity (Assisted) → Settings**, choose **Combat Mode**:
- Generic Auto Combat overrides the profile and runs the existing native engine.
- Guided Team Rotation preserves the previous Rotation Profile behavior (default).
- Adaptive Team Rotation uses a matching named profile or auto-matches the detected roster when Rotation Profile is Existing settings or Generic Auto Combat. Dedicated profiles take priority. Other recognized 2/3-character parties use the universal planner below; unknown or explicitly mismatched parties stop before challenge start. Existing dedicated opener requirements still apply.

Adaptive initially uses native character handlers for Sanhua, Zhezhi, Carlotta,
Cartethyia, Aero Rover, support Chisa and Yangyang: Xuanling. Native swap requests
are deferred, never treated as a free Intro. Existing guided follow-ups and a live
double-read of full Concerto control the ordered handoff. Native actions and HUD
returns are milestones, not hit confirmations. Shorekeeper, Baizhi, Verina,
Mornye, Lingyang and DPS-configured Chisa retain calibrated guided steps. The
Augusta/Iuno/Shorekeeper profile retains its existing native/guided hybrid and
optional opener, rather than replacing the previously tested cycle.

A native pass has a cooperative 24-second checkpoint budget (animations and
blocking framework calls may extend it). Continuation and recovery are bounded.
Known Carlotta burst, transformed Cartethyia, Zhezhi blue chain and Lingyang Lion
windows prevent degraded handoffs; an unresolved protected phase stops rather
than blindly switching. If no protected phase is observed and recovery cannot
finish, the existing same-party-verified generic fallback remains available
and logs that full rotation/buff completion is unverified. Concerto top-up
responds to the current observed ring; it does not auto-read equipped weapons,
Sequence nodes, energy regeneration, or buffs.

Adaptive enables manual defense assistance regardless of the separate toggle.
The explicit Shorekeeper recovery-dodge helper is suppressed; existing attack
routines' movement/animation cancels are unchanged. Foreground PostMessage
input sampling logs manual dodge and left-click attack/parry inputs where
supported; no automatic dodge/parry detector or success inference is added.

Suggested live acceptance checks on the Standard 1920x1080 client:
1. Start with Sanhua/Lingyang, then repeat with Baizhi or another listed support.
2. Test Carlotta/Zhezhi/Mornye and the two-character core with a universal healer.
3. Test Cartethyia/Aero Rover and Xuanling/Chisa; check each native pass,
   deferred switch, continuation, and confirmed Intro in the log.
4. Repeat Augusta/Iuno/Shorekeeper with the previously tested opener.
5. Manually dodge during a native field and inspect input counters and progress.
   Do not expect a parry-success count. Check no partial swap occurs on HUD loss.
6. Verify Generic and Guided modes still behave as before.

Offline tests: `python -m unittest discover -s tests -p "TestToA*Rotation.py"`.
Live timing, buff uptime, action hits, and three-star performance remain unverified.


## Adaptive universal character rotation (experimental)

Select **Combat Mode = Adaptive Team Rotation**, **Rotation Profile = Existing
settings**. Select the characters yourself. Existing dedicated team profiles
still take precedence; Generic/Guided modes are unchanged.

The planner covers all 59 character classes registered by this revision's
CharFactory, including distinct two-character parties. It uses configured roles,
known next-character damage affinities, and team-wide support priority. It does
not automatically select weapons, read Sequences/ER, calculate DPS, or model every
character-specific buff. The fallback for lesser-known kits is the existing
native handler, not a newly verified optimal rotation. Examples of generated
cycles (not recommendations to acquire characters):

| Example | Planned handoffs |
| --- | --- |
| Jiyan / Mortefi / Verina | Verina → Mortefi → Jiyan |
| Encore / Sanhua / Shorekeeper | Shorekeeper → Sanhua → Encore |
| Jinhsi / Zhezhi / Verina | Verina → Zhezhi → Jinhsi |
| Zani / Phoebe / Shorekeeper | Shorekeeper → Phoebe → Zani |
| Camellya / Roccia / Shorekeeper | Shorekeeper → Roccia → Camellya |
| Xiangli Yao / Yinlin / Verina | Verina → Yinlin → Xiangli Yao |
| Cartethyia / Ciaccona / Shorekeeper | Shorekeeper → Ciaccona → Cartethyia |
| Phrolova / Cantarella / Verina | Verina → Cantarella → Phrolova |

Affinity references: Prydwen's character skill/build/team guides (e.g.
https://www.prydwen.gg/wuthering-waves/characters/mortefi,
https://www.prydwen.gg/wuthering-waves/characters/sanhua,
https://www.prydwen.gg/wuthering-waves/characters/zhezhi,
https://www.prydwen.gg/wuthering-waves/characters/yinlin,
https://www.prydwen.gg/wuthering-waves/characters/iuno,
https://www.prydwen.gg/wuthering-waves/characters/roccia,
https://www.prydwen.gg/wuthering-waves/characters/cantarella).
These affinities are only a small set of directional hints, not imported
rotation scripts or complete team optimization.

The planner reuses known guided and hybrid routines for calibrated actors.
Other actors continue their own native combat passes (up to four initial passes
and two recovery passes; 38s initial, 58s total cooperative field budgets).
When the native routine asks to switch, Adaptive verifies the active party,
full Concerto on fresh frames, and known burst/finisher protection. If the
planned recipient is explicitly blocked by the existing native priority or the
healer lockout, it checks alternatives and logs the deviation. Native requests
are not proof of successful attacks or buffs; free Intro is conservatively not
assumed in universal mode. Build differences are handled through live resource
checks and short basic top-up when stalled, not fixed weapon ownership.
If a protected phase or roster/HUD uncertainty persists, the existing recovery
and safety policy applies rather than forcing a blind rotation. No new
automatic defensive inputs; existing native kit mechanics and cancels remain.

Live test one new duo and one new trio in low floors first. Look for
`Tower universal enabled:`, `native pass #`, Concerto progress, and
`confirmed ... Intro handoff`. Verify actual buffs, finishers, sustained
combat after two loops, and manual dodge/parry behavior in game. Lower floors
do not prove three-star Hazard Tower performance. Send the log from any stall,
with roster/build and stage. Offline tests exercise all 1,711 distinct pairs,
representative triples and slot permutations, invalid parties, full-ring
handoff gates, native timeouts and protected phases; the Windows integration
suite also checks catalog completeness and pre-start selection.

## Shared adaptive combat (endgame and world)

With OK-WW stopped, update the preview files together. Under **Triggers →
Auto Combat → Settings**, set **Adaptive Team Rotation**:

- `Off`: unchanged original Auto Combat.
- `Bosses and instances`: adaptive for a detected boss, timed stage or
  non-world combat HUD; regular world mobs keep the existing fast combat.
- `All combat`: adaptive for every recognized encounter.
- `Endgame challenge (manual entry)`: select specifically before entering
  a challenge. No world-icon, boss-bar or countdown requirement for the
  adaptive scope (normal enemy/party recognition still applies). Read-only
  wait for up to 12 seconds across a wave/room gap when no supported
  countdown is available, followed by normal trigger re-entry on longer
  gaps. No forced post-combat healer swap. Change scope back when finished.

The separate **Adaptive in on-demand combat tasks** switch is off by
default. Enable it to use Bosses and instances or All combat in existing
tasks that call `BaseCombatTask.combat_once`. Manual-entry endgame mode
is intentionally Auto Combat trigger only. Tower's assisted task still has its own
profile/settings and attempt verifier; manually entered Tower fights can
instead use the Auto Combat trigger. Do not run competing combat tasks.
Stage selection, reward collection and mode-specific navigation are not
changed. Manually enter the intended stage and start the encounter.
The equipped team is recognized;
exact supported profiles are preferred, otherwise the universal planner
uses registered characters and native/guided routines. No pre-fight
Tower opener is replayed when Auto Combat takes over.

For a recognized top-center countdown, the trigger waits read-only
between waves, rechecks the party on next enemy detection, and stops on
confirmed timer expiry or disappearance of encounter evidence. Other
layouts rely on the original combat detector plus the bounded manual-entry
gap policy when selected. Score or result UI for every endgame mode has
not been calibrated. Recovery rechecks
the active actor, resources and protected bursts; if safe it falls back
to native combat rather than ending the task on a failed rotation.
Uncertain party/HUD or protected phase may pause for manual control.
Disable/re-enable Auto Combat after correcting the issue. Manual dodge
and parry remain player-controlled; foreground manual-input telemetry
is observational, not proof of a successful defense.

### Endgame challenge coverage and live-test matrix

| Mode | Shared combat behavior | Still manual / not yet calibrated |
| --- | --- | --- |
| Tower of Adversity | Equipped team recognition; supported countdown and wave continuity. Dedicated assisted task also available. | Floor/team selection and result confirmation. |
| Whimpering Wastes | Equipped-team adaptive combat, read-only wave waits, re-arm at next recognized enemy. | Tokens, side transitions, score/results. |
| Endstate Matrix | Equipped-team re-recognition at each new combat entry, no assumed roster/gear across teams. | Team allocation, Vigor/gear restrictions, challenge switches and rewards. |
| Tactical Hologram (all recognized stages, including Shadow Reel) | Same shared boss combat regardless of world icon or timer in manual endgame scope. | Difficulty/entry selection, manual defense, new boss markers/results. |
| Fantasies of the Thousand Gateways | Adaptive combat in each recognized room, bounded waits between encounters. | Sigils, Metaphors, room/path selection and rewards. |

Do not treat this as automatic dungeon navigation or an assurance of a
clear. Each stage needs live captures of active fight, party HUD, wave
transition and end screen. Manually complete mode-specific interactions;
the trigger resumes when it verifies another live encounter. This
includes current/new challenges using the existing HUD, not custom
detectors for every mode. Version 4.0 patch notes:
https://wutheringwaves.kurogames.com/en/main/news/detail/5930
Endstate Matrix details:
https://wutheringwaves.wiki.gg/wiki/Endstate_Matrix
Gateways details:
https://wutheringwaves.wiki.gg/wiki/Fantasies_of_the_Thousand_Gateways

### Buling (internal name Douling)

Buling is planned as a team-wide support, usable in the optional healer
slot of guided cores as well as in universal teams. The guided policy
builds Trigrams with normal attacks and Skill, verifies the row twice
before a held attack, checks for consumption of both a matching pair
and a mixed pair, then requests Liberation and waits for full Concerto
before the planned Outro. Unknown/fewer-than-two Trigrams never permit
a charged attack; the native fallback is guarded against the same
self-damage risk. Pair consumption is a HUD inference, not confirmation
of Harmony or the buff. Exact animation timings, weapon/Sequence and
different resolutions still need live calibration. Prydwen reference:
https://www.prydwen.gg/wuthering-waves/characters/buling

Test Buling / Zhezhi / Carlotta or Buling / Sanhua / Lingyang first;
Buling / Iuno / Augusta also has a universal plan. These are usable
rotation candidates, not measured optimal teams. Observe both enhanced
heavy attacks, Harmony, Echo and full-Concerto Outro. Send the combat
log if the row fails to be detected or the engine pauses.
