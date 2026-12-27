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
