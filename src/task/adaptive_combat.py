"""Opt-in adaptive rotation for an already-entered fight.

The existing CombatCheck owns combat detection and the shared switch engine
owns inputs. No Tower timer, arena entry, result handling or reward claim
is required. This is deliberately not an automatic stage-navigation task.
"""
import time

from src.task.matrix_presets import MATRIX_OFF, resolve_matrix_preset
from src.task.toa_adaptive_rotation import AdaptiveTeamRotation
from src.task.toa_echo_policy import configured_heron_policy
from src.task.toa_character_profiles import PHROLOVA_TRIO, plan_party
from src.task.toa_guided_rotation import (
    CARTETHYIA_PROFILE, GUIDED_ORDERS, guided_order)
from src.task.toa_manual_defense import ManualDefenseMonitor
from src.task.toa_team_rotation import AugustaTeamRotation, RotationIncomplete, matching_team
from src.task.toa_universal_rotation import UniversalTeamRotation

SCOPE_SETTING = 'Adaptive Team Rotation'
SCOPE_OFF = 'Off'
SCOPE_BOSSES = 'Bosses and instances'
SCOPE_ALL = 'All combat'
SCOPE_ENDGAME = 'Endgame challenge (manual entry)'
# Append so existing saved selections preserve their meaning.
SCOPE_OPTIONS = (SCOPE_OFF, SCOPE_BOSSES, SCOPE_ALL, SCOPE_ENDGAME)
FARM_SETTING = 'Adaptive in on-demand combat tasks'


def scope_applies(scope, *, in_world, boss, timed=False):
    """Unknown/old settings stay off. Instance detection is a HUD heuristic."""
    return scope in (SCOPE_ALL, SCOPE_ENDGAME) or (scope == SCOPE_BOSSES and (boss or timed or not in_world))


class StageContinuity:
    """Read-only countdown evidence and manual endgame gap policy.

    A timer never authorizes attacks. Only fresh party HUD and the original
    combat detector can start a field. Unknown timers leave normal combat
    detection unchanged outside the explicit manual endgame mode; stale/frozen
    timer evidence is bounded.
    """
    TIMER_GRACE = 6.0
    FROZEN_LIMIT = 20.0
    HARD_LIMIT = 20 * 60
    POLL_INTERVAL = .5
    MANUAL_GAP = 12.0

    def __init__(self, manual_entry=False):
        self.manual_entry = manual_entry
        self.gap_deadline = None
        self.last_seen = None
        self.last_change = None
        self.first_seen = None
        self.remaining = None
        self.last_check = None
        self.ended = False
        self.zero_reads = 0
        self.last_zero = None

    def observe(self, remaining, visible, now):
        if self.ended or not visible or remaining is None:
            return
        if remaining <= 0:
            # A lone OCR misread of 00:00 must not terminate a real stage.
            if self.first_seen is not None and (self.last_zero is None or now - self.last_zero >= .15):
                self.zero_reads += 1
                self.last_zero = now
                self.ended = self.zero_reads >= 2
            return
        self.zero_reads = 0
        self.last_zero = None
        if self.first_seen is None:
            self.first_seen = now
        if self.remaining != remaining:
            self.last_change = now
        self.remaining = remaining
        self.last_seen = now

    def sample(self, task, force=False):
        now = time.monotonic()
        if not force and self.last_check is not None and now - self.last_check < self.POLL_INTERVAL:
            return self.can_wait(now)
        self.last_check = now
        visible, _, _ = task.in_team()
        if visible:
            self.observe(task.get_abyss_remaining_time(force=True), True, now)
        return self.can_wait(now)

    def can_wait(self, now=None):
        now = time.monotonic() if now is None else now
        return (not self.ended and self.last_seen is not None
                and now - self.last_seen <= self.TIMER_GRACE
                and now - self.last_change <= self.FROZEN_LIMIT
                and now - self.first_seen <= self.HARD_LIMIT)

    def begin_gap(self, now=None):
        """Called only after an actual observed fight; never authorizes input.

        The deadline is not extended by repeated enemy evidence until the
        normal detector actually re-enters combat.
        """
        if self.manual_entry and self.gap_deadline is None:
            now = time.monotonic() if now is None else now
            self.gap_deadline = now + self.MANUAL_GAP

    def clear_gap(self):
        self.gap_deadline = None

    def can_wait_for_enemy(self, now=None):
        now = time.monotonic() if now is None else now
        if self.ended:
            return False
        return self.can_wait(now) or (self.gap_deadline is not None and now < self.gap_deadline)

    def can_bridge_active_field(self):
        # The user's explicit endgame selection is enough to try a bounded
        # read-only gap after losing the active HUD. Not enough to attack.
        return not self.ended and (self.manual_entry or self.can_wait())


def select_rotation(task, matrix_choice=MATRIX_OFF):
    """Preserve exact profiles where possible, without an arena-only opener."""
    if plan_party(task.chars) is None:
        return None
    preset, warning = resolve_matrix_preset(matrix_choice, task.chars)
    if warning:
        task.info_set('Matrix preset', 'Standard adaptive matching')
        task.info_set('Matrix circuit', 'Not selected by preset')
        task.info_set('Matrix advice', warning)
        task.log_info(warning, notify=True)
    if preset:
        task.info_set('Matrix preset', preset.label)
        task.info_set('Matrix circuit', preset.circuit)
        task.info_set('Matrix advice', preset.note)
        task.log_info(f'Matrix preset: {preset.label}; {preset.note}', notify=True)
    if matching_team(task.chars):
        return AugustaTeamRotation(task, augusta_first=False)
    matches = [name for name in GUIDED_ORDERS if guided_order(name, task.chars)]
    if len(matches) == 1:
        choice = matches[0]
        # Rover may be configured for another element outside Tower. Only
        # select the Aero-specific profile if the detected form is known.
        if choice != CARTETHYIA_PROFILE or any(
                c.name == 'Rover' and getattr(c, 'display_name', None) == 'Rover: Aero' for c in task.chars):
            profile = AdaptiveTeamRotation(task, choice)
            # Already in combat: never replay Carlotta's pre-fight setup.
            profile.opener_pending = False
            return profile
    return UniversalTeamRotation(task, order=preset.order if preset else None)


class AdaptiveCombatSession:
    SWITCH_TIMEOUT = 12
    HUD_READS = 6

    def __init__(self, task, profile, scope):
        self.task = task
        self.profile = profile
        self.scope = scope
        self.signature = plan_party(task.chars).signature
        self.degraded = False
        self.strict_order = scope == SCOPE_ENDGAME
        self.recovering_actor = None
        if self.strict_order and isinstance(profile, AdaptiveTeamRotation):
            profile.strict_order = True
        self.target = None
        self.source = None
        self.partial_maestro_handoff = False
        self.monitor = None
        self.dodge_inputs = self.attack_inputs = 0
        self.original_lib = task.use_liberation
        self.original_esc = task.esc_count
        stage = getattr(task, '_adaptive_stage', None)
        self.stage = stage if isinstance(stage, StageContinuity) else None

    @property
    def active_profile(self):
        return None if self.degraded else self.profile

    def start(self):
        task = self.task
        task.use_liberation = True
        # Do not let an adaptive retarget open the pause menu.
        task.esc_count = 1
        order = getattr(self.profile, 'order', ('ShoreKeeper', 'Iuno', 'Augusta'))
        task.log_info(f'Adaptive combat enabled ({self.scope}): {" -> ".join(order)}; '
                      'starting from current field, not arena opener.', notify=True)
        self.start_monitor()

    def same_party(self):
        plan = plan_party(self.task.chars)
        return plan is not None and plan.signature == self.signature

    def maestro_control(self, char):
        return (not self.degraded and isinstance(self.profile, UniversalTeamRotation)
                and self.same_party() and self.profile.maestro_control(char))

    def adopt_maestro_manual_slot(self, previous, index):
        # A manual swap while Hecate effects obscure Phrolova's portrait does
        # not change the equipped team. Preserve known identities only in
        # this confirmed ongoing trio and only for a fresh, stable HUD slot.
        task = self.task
        if (not self.strict_order or not self.maestro_control(previous)
                or self.stage is None or not self.stage.can_bridge_active_field()
                or self.source is not None or index not in range(len(self.signature))
                or index == previous.index):
            return False
        for _ in range(2):
            task.next_frame()
            visible, active, count = task.in_team()
            if (not task._in_combat or not visible or active != index
                    or count != len(self.signature)
                    or task.find_one('revive_confirm_hcenter_vcenter', threshold=.8)):
                return False
            self.stage.sample(task)
            if self.stage.ended:
                return False
        target = next(c for c in task.chars if c.index == index)
        now = time.time()
        for c in task.chars:
            c.is_current_char = c is target
            c.has_intro = c.has_sub_dps_intro = False
        previous.last_switch_time = now
        target.last_switch_in_time = now
        self.recovering_actor = None
        self.clear_switch()
        task.log_info(f'Adaptive combat: manual slot {previous.name} -> {target.name}; '
                      'preserving verified Phrolova trio and Maestro marker (Intro unverified)')
        return True

    def ready(self, guided_wait=False):
        """Fresh positive party/combat evidence, no forced Tower timer.

        The existing combat detector handles native lock-on, boss health,
        phase/animation grace, and its own end conditions. We do not extend
        a fight artificially if that detector says it ended.
        """
        self.flush_monitor()
        task = self.task
        for _ in range(self.HUD_READS if guided_wait else 2):
            task.next_frame()
            if not task._in_combat or not self.same_party():
                return False
            if task.find_one('revive_confirm_hcenter_vcenter', threshold=.8):
                return False
            in_team, index, count = task.in_team()
            if not in_team:
                continue
            if count != len(self.signature) or index not in range(count):
                return False
            if self.stage is not None:
                self.stage.sample(task)
                if self.stage.ended:
                    return False
            return bool(task.in_combat())
        return False

    def current(self):
        if not self.ready(guided_wait=True):
            return None
        in_team, index, count = self.task.in_team()
        char = self.task.get_current_char()
        if (not in_team or count != len(self.signature) or char is None or char.index != index
                or not any(c is char for c in self.task.chars)):
            return None
        return char

    def protected(self, char):
        if isinstance(self.profile, AdaptiveTeamRotation):
            return self.profile.protected_for_fallback(char)
        # Augusta's dedicated preview has no generic fallback hook.
        if self.profile.actor is char:
            if char.name == 'Augusta':
                return not self.profile.augusta_burst_seen and bool(char.check_majesty())
            if char.name == 'Iuno':
                return bool(self.task.find_feature('iuno_heavy', box='box_extra_action', threshold=.6))
        return False

    def resume_interrupted_field(self, previous):
        """Only reuse observed field state after a short HUD gap, same roster and slot.
        Never carry a checkpoint across a changed party or a manual switch.
        """
        if not self.strict_order or not previous.strict_order or self.signature != previous.signature:
            return False
        profile = previous.profile
        if (not isinstance(profile, AdaptiveTeamRotation)
                or type(profile) is not type(self.profile)
                or profile.order != self.profile.order or previous.degraded):
            return False
        char = self.current()
        if char is None or profile.actor is not char or profile.native_running:
            return False
        # A new native pass may have been interrupted before its observations
        # were merged. Recover from current HUD instead of inventing milestones.
        self.profile = profile
        self.recovering_actor = char
        self.task.log_info(f'Adaptive combat: HUD recovered; resuming {char.name} checkpoint, no new field opener')
        return True

    def perform(self):
        char = self.current()
        if char is None:
            raise RotationIncomplete('adaptive combat: active fight/party slot not verified')
        if self.degraded:
            char.perform()
            return
        if self.recovering_actor is not char:
            self.recovering_actor = None
        try:
            if self.strict_order and self.recovering_actor is char:
                if isinstance(self.profile, AdaptiveTeamRotation):
                    if not self.profile.recover(char):
                        self.profile.guarded_recovery_step(char)
                else:
                    char.switch_next_char()  # Augusta's bounded kit-specific recovery
            else:
                self.profile.perform(char)
        except RotationIncomplete as error:
            current = self.current()
            if current is None:
                raise
            if current is not char:
                self.task.log_info('Adaptive combat: actual switch observed; resume active field (Intro unverified)')
                return
            self.task.log_info(f'Adaptive combat: interrupted {char.name}: {error}; resume current progress')
            try:
                if isinstance(self.profile, AdaptiveTeamRotation):
                    if self.profile.recover(char):
                        return
                elif self.profile.actor is char:
                    # Augusta preview's existing prepare_handoff has its own
                    # bounded recovery and fresh resource gates.
                    char.switch_next_char()
                    return
            except RotationIncomplete as exc:
                self.task.log_info(f'Adaptive combat: recovery incomplete: {exc}')
            current = self.current()
            if current is None:
                raise error
            if current is not char:
                return
            if self.strict_order:
                # Preserve the current field checkpoint. Recovery remains
                # under the same recipient, resource and protected-phase gates.
                self.recovering_actor = char
                self.task.log_info(f'Adaptive combat: {char.name} guarded recovery; keeping planned order')
                if isinstance(self.profile, AdaptiveTeamRotation):
                    try:
                        self.profile.guarded_recovery_step(char)
                    except RotationIncomplete:
                        if self.current() is not char:
                            raise
                        char.sleep(.25, check_combat=False)
                else:
                    # Dedicated Augusta's next iteration resumes its own
                    # prepare_handoff rather than restarting the native turn.
                    char.sleep(.25, check_combat=False)
                return
            if self.protected(current):
                raise RotationIncomplete(f'{current.name}: protected phase still active; no generic swap') from error
            self.degraded = True
            self.task.log_info('Adaptive combat: verified party still fighting; using original Auto Combat '
                               'for the remainder of this fight (full buffs unverified).', notify=True)

    def prepare_switch(self, char):
        if self.current() is not char:
            raise RotationIncomplete('adaptive combat: actor changed before handoff')
        profile = self.active_profile
        profile.prepare_handoff(char)
        target = profile.next_target(char, True)
        if target is char or not any(c is target for c in self.task.chars):
            raise RotationIncomplete('adaptive combat: no verified handoff recipient')
        if target.get_switch_priority(current_char=char, has_intro=True, target_low_con=False) <= 0:
            raise RotationIncomplete('adaptive combat: planned recipient is currently locked')
        # Never force an Intro. Confirm the ring again before the existing
        # switch routine reads its own live/cache state.
        if self.current() is not char or self.task.get_current_con() != 1:
            raise RotationIncomplete('adaptive combat: full Concerto lost')
        self.task.next_frame()
        if self.current() is not char or self.task.get_current_con() != 1:
            raise RotationIncomplete('adaptive combat: full Concerto not confirmed')
        heron = configured_heron_policy(profile)
        if heron is not None and heron.is_wearer(char) and not self.maestro_control(char):
            def guard():
                if (self.current() is not char or self.task.get_current_con() != 1
                        or profile.next_target(char, True) is not target
                        or target.get_switch_priority(current_char=char, has_intro=True, target_low_con=False) <= 0):
                    raise RotationIncomplete('Heron handoff: Concerto or intended target changed')
            heron.prepare(char, target, guard)
            guard()
            self.task.next_frame()
            guard()
        char.current_con = 1
        self.source, self.target = char, target

    def phrolova_maestro_handoff(self, char):
        if (not self.maestro_control(char) or self.current() is not char
                or tuple(self.profile.order) != PHROLOVA_TRIO):
            raise RotationIncomplete('Maestro handoff: actor/phase not verified')
        target = next(c for c in self.task.chars if c.name == 'Roccia')
        if target.get_switch_priority(current_char=char, has_intro=False, target_low_con=False) <= 0:
            raise RotationIncomplete('Maestro handoff: planned recipient locked')
        # Allow just this one planned partial-Concerto transition. If the
        # normal switch engine sees full in the meantime it may upgrade to
        # real Intro, but never force one.
        self.source, self.target = char, target
        self.partial_maestro_handoff = True
        try:
            self.task.log_info('Adaptive combat: Maestro recovery -> Roccia; full Concerto not confirmed')
            self.task._generic_switch_next_char(char)
            self.finish_switch()
        finally:
            self.clear_switch()

    def choose_target(self, current_char, has_intro):
        if ((not has_intro and not self.partial_maestro_handoff) or current_char is not self.source or self.target is None
                or not self.same_party()):
            raise RotationIncomplete('adaptive combat: full-Concerto transaction not verified')
        return self.target

    def transition_ready(self, current_char, switch_to, has_intro, started_at, in_team=None):
        task = self.task
        if self.stage is not None and self.stage.ended:
            raise RotationIncomplete('adaptive combat: stage timer expired')
        if (not task._in_combat or time.time() - started_at >= self.SWITCH_TIMEOUT
                or not self.same_party() or (not has_intro and not self.partial_maestro_handoff) or current_char is not self.source
                or switch_to is not self.target
                or task.find_one('revive_confirm_hcenter_vcenter', threshold=.8)):
            raise RotationIncomplete('adaptive combat: switch ended, timed out or became uncertain')
        # The shared switch loop may pass False or a complete tuple; read the
        # current party HUD rather than authorizing attacks on stale data.
        visible, index, count = task.in_team()
        if not visible:
            return False
        if index not in (current_char.index, switch_to.index) or count != len(self.signature):
            raise RotationIncomplete('adaptive combat: unexpected slot during switch')
        if self.stage is not None:
            self.stage.sample(task)
            if self.stage.ended:
                raise RotationIncomplete('adaptive combat: stage timer expired')
        # When the destination has appeared, let the shared engine finish
        # Intro and switch bookkeeping even if the lock-on is momentarily gone.
        return index == switch_to.index or bool(task.in_combat())

    def finish_switch(self):
        char, target = self.source, self.target
        if self.task.get_current_char() is not target or (not target.has_intro and not self.partial_maestro_handoff):
            raise RotationIncomplete('adaptive combat: expected handoff not confirmed')
        if not target.has_intro:
            self.task.log_info(f'Adaptive combat: confirmed {char.name} -> {target.name} planned swap without Intro')
            return
        if char.name == 'ShoreKeeper':
            char.outrotime = char.last_outro_time
            char.dodge_count = 5
        heron = configured_heron_policy(self.profile)
        if heron is not None:
            heron.finish(char, target)
        self.task.log_info(f'Adaptive combat: confirmed {char.name} -> {target.name} Intro handoff')

    def clear_switch(self):
        self.source = self.target = None
        self.partial_maestro_handoff = False

    def _sampling_active(self):
        task = self.task
        return (task._in_combat and getattr(task, '_shared_rotation_session', None) is self
                and task.executor.current_task is task and not task.executor.paused
                and not task.paused and task._enabled and not task.executor.exit_event.is_set())

    def start_monitor(self):
        task = self.task
        task.info['Manual Dodge Inputs'] = 0
        task.info['Manual Attack / Parry Inputs'] = 0
        try:
            self.monitor, reason = ManualDefenseMonitor.for_interaction(
                task.executor.interaction, task.key_config.get('Dodge Key', 'lshift'),
                active=self._sampling_active)
            if self.monitor:
                self.monitor.start()
            else:
                task.log_info(f'Adaptive combat: manual input tracking unavailable ({reason}).')
        except Exception:
            self.stop_monitor()
            task.log_info('Adaptive combat: manual input tracking unavailable; manual play continues.')

    def flush_monitor(self):
        if self.monitor is None:
            return
        pending, failed = self.monitor.drain()
        if pending.dodge or pending.attack:
            self.dodge_inputs += pending.dodge
            self.attack_inputs += pending.attack
            self.task.info['Manual Dodge Inputs'] = self.dodge_inputs
            self.task.info['Manual Attack / Parry Inputs'] = self.attack_inputs
            self.task.log_info(f'Adaptive combat: manual dodge +{pending.dodge}, '
                               f'attack/parry +{pending.attack}; success unverified.')
        if failed:
            self.task.log_info('Adaptive combat: manual input tracking stopped.')

    def stop_monitor(self):
        if self.monitor is not None:
            try:
                self.monitor.stop()
                self.flush_monitor()
            finally:
                self.monitor = None

    def close(self):
        try:
            self.stop_monitor()
        finally:
            self.task.use_liberation = self.original_lib
            if self.task._in_combat:
                self.task.esc_count = self.original_esc
            self.clear_switch()
