# Endgame preview changelog

This is the change history for the community development branch
[`feature/tower-of-adversity`](https://github.com/heeraj/ok-wuthering-waves/tree/feature/tower-of-adversity).
The upstream [release history](../../CHANGELOG.md) remains separate (base: v4.0.2).
No official release tag is implied. See the [rotation tracker](endgame-rotation-tracker.md)
for test observations, open issues and planned work, which are not completed features.

## Unreleased — development preview (through 2026-12-29)

Code baseline: [`9a46305`](https://github.com/heeraj/ok-wuthering-waves/commit/9a46305e1d69afe7c2dd091c7a347e06ce1b8cd7).
The sections below summarize the development branch's accumulated changes,
not an invented numbered release. The full record is in the
[branch commit history](https://github.com/heeraj/ok-wuthering-waves/commits/feature/tower-of-adversity/).

### Tower challenge handling

- Added the manual-entry, single-floor Tower of Adversity (Assisted) task.
- Detect the Tower start marker/prompt, verify the transition, and observe explicit result and objective evidence.
- Support target-star and retry-limit settings. Retry only through verified rechallenge controls; do not fabricate a score or overwrite/confirm one automatically.
- Keep the original installation separate; added the Windows preview launcher and offline validation workflow.

### Team rotation engine

- Added the first equipment-aware Augusta / Iuno / Shorekeeper preview ([`579d58f`](https://github.com/heeraj/ok-wuthering-waves/commit/579d58fe26fa6b213d09e0271e52c274def037e7)).
- Decoupled the enhanced Augusta Majesty Liberation from ordinary Resonance Energy gating ([`929b187`](https://github.com/heeraj/ok-wuthering-waves/commit/929b187ca785ff88ea5452db7b9b267dfe12b327)). This does not make all of Augusta's kit energy-independent.
- Added an optional Augusta-first setup, late Shorekeeper Liberation/Forte handling, and dedicated team profile selection.
- Expanded guided profiles to Carlotta / Zhezhi (including Mornye or eligible optional supports), Lingyang / Sanhua, Cartethyia / Aero Rover, and Xuanling / Chisa.
- Added Generic Auto Combat, Guided Team Rotation and Adaptive Team Rotation choices; adaptive matches known teams, otherwise plans a cycle for supported characters.
- Added bounded same-field recovery and guarded handoffs. When required evidence is unavailable, recovery can degrade to allowed original combat or pause for manual control; it is not a guarantee of uninterrupted combat or successful Intro.
- Added support handling for Buling (internal name `Douling`) and optional Baizhi, Verina and Shorekeeper substitutions. Actual weapon/Echo and resource requirements still matter.

### Shared adaptive combat

- Extended team-aware combat to Auto Combat and opted-in on-demand tasks using the shared combat engine.
- Added scope choices: Off, Bosses and instances, All combat, and Endgame challenge (manual entry).
- Added manual-entry support for Tower, Whimpering Wastes, Endstate Matrix, Tactical Hologram and Fantasies of the Thousand Gateways, with bounded wave/room re-entry ([`8b71fef`](https://github.com/heeraj/ok-wuthering-waves/commit/8b71fef954b655800ecb62d23e180d9a5decf88e)).
- Kept ordinary world fights fast when adaptive is off or scoped only to bosses and instances. No new automatic stage navigation, reward claiming or equipment selection.
- Added manual defense assist/telemetry. Foreground Windows inputs are observations of attempts, not confirmed successful parries or dodges.

### Endstate Matrix and Echo strategy

- Added 15 advisory presets (12 primary, 3 alternatives) for team order, recommended boss and circuit. See the [preset guide](endstate-matrix-presets.md).
- Preset matching honors the recognized equipped roster; mismatched selections do not force a different roster. The user chooses circuit, Resonance Mode, gear, and Vigor in-game.
- Added opt-in regular/Phantom Impermanence Heron main-Echo timing by party slot. It is reserved for a verified planned Outro; Nightmare Heron is excluded. Echo request or switch alone does not prove the buff activated.
- Fixed a preview guard regression when no explicit Heron slot policy was configured ([`e7a5a38`](https://github.com/heeraj/ok-wuthering-waves/commit/e7a5a38f58a3407f822a87b7319fc7da411a0c90)). This followed an earlier failing preview test; do not treat that failed run as a successful validation.

### Latest combat patches: Phrolova trio

- Preserved Phrolova Maestro state, stable roster identity and planned Cantarella handoffs after the reported post-Liberation stall ([`9fcdb14`](https://github.com/heeraj/ok-wuthering-waves/commit/9fcdb142242658a57b0c51bc1cd06b5f92e97c9c)).
- Superseded the earlier post-R filler recovery with a switch-only Maestro handoff: after the observed Liberation transition, try the planned Roccia switch without ordinary attack/skill inputs from Phrolova. A bounded, explicit partial-Concerto exception in shared adaptive mode preserves the off-field window when full Concerto cannot be confirmed; never report it as an Intro.
- Improved Roccia's Nightmare Heron timing/teammate Echo checkpoint and Cantarella's skill-chain opportunity before completing the intended handoff ([`9a46305`](https://github.com/heeraj/ok-wuthering-waves/commit/9a46305e1d69afe7c2dd091c7a347e06ce1b8cd7)).
- Intended loop: Phrolova → Roccia → Cantarella → Phrolova. Initial user-reported retest improved; exact animation, hits, buffs and all resource states are not independently verified.

### Validation and remaining work

- The preview launcher and focused tests are included; a passing mocked/offline test is not a live combat result.
- The latest Phrolova update had focused regression validation reported during development. The complete updated Windows suite and every challenge mode still need repeatable validation.
- Remaining work includes Sanhua's premature handoff, Carlotta's burst completion/repeated field pass, Lingyang skill spam/stalls, Jiyan opener and purposeful quick-swaps, Cartethyia Aero Erosion handling, Jinhsi coordinated stack economy, and consistent recovery across all modes. See the [tracker](endgame-rotation-tracker.md).

### Documentation and tracking

- Added the feature overview to the branch README, this fork changelog, and a rolling rotation test tracker with a shared reporting format.
- Keep the upstream release history and gameplay code unchanged in the documentation-only update.
- Future code changes should include a changelog entry and corresponding tracker updates where relevant; preserve outstanding issues and clearly label test evidence.
