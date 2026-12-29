"""Opt-in composable Tower rotation for registered two/three-character teams.

Reuses native per-character combat, calibrated guided steps, active HUD gates
and the existing switch transaction. The planner is role/affinity-aware, not
a claim that every native rotation is optimized or fully verified.
"""
import time
from dataclasses import replace

from src.task.toa_adaptive_rotation import AdaptiveTeamRotation, NativePassExpired
from src.task.toa_character_profiles import (PHROLOVA_TRIO, UNIVERSAL_PROFILE,
                                            phrolova_maestro_active, plan_party)
from src.task.toa_team_rotation import RotationIncomplete
from src.task.toa_echo_policy import configured_heron_policy


class UniversalTeamRotation(AdaptiveTeamRotation):
    MAX_NATIVE_PASSES = 4
    RECOVERY_NATIVE_PASSES = 2
    INITIAL_FIELD_SECONDS = 38
    TOTAL_FIELD_SECONDS = 58
    CHECKPOINT_ATTRS = ('last_res', 'last_liberation', 'last_echo', 'last_forte_clear',
                        'last_majesty_hud_return', 'last_heavy', 'perform_anchor', 'last_perception_drain')

    def __init__(self, task, order=None):
        self.plan = plan_party(task.chars)
        if self.plan is None:
            raise RotationIncomplete('universal rotation: unknown roster or role')
        if order is not None:
            order = tuple(order)
            if len(order) != len(self.plan.order) or set(order) != set(self.plan.order):
                raise RotationIncomplete('universal rotation: preset order does not match party')
            self.plan = replace(self.plan, order=order)
        self._target = None
        self._general_actor = None
        self._field_end = 0
        self._attempted_full_lib = False
        self._general_passes = 0
        self._general_last_con = 0
        self._general_markers = {}
        self._yinlin_forte_spent = False
        self._maestro_partial_target = None
        self._support_echo_attempted = False
        super().__init__(task, UNIVERSAL_PROFILE)
        if self.order == PHROLOVA_TRIO:
            self.strict_order = True

    def current_order(self):
        fresh = plan_party(self.task.chars)
        # Identity, slot and configured roles must stay stable. The initial
        # cycle is fixed; changing timing estimates do not reorder mid-fight.
        return self.plan.order if fresh and fresh.signature == self.plan.signature else None

    def _start_field(self, char, *, wait_intro=True):
        self._target = None
        return super()._start_field(char, wait_intro=wait_intro)

    def _profile_for(self, char):
        return next(p for p in self.plan.profiles if p.name == char.name)

    def _pick_target(self, current):
        """Retain planned buff flow, except for existing native NO/lockouts."""
        if self.current_order() != self.order or current.name not in self.order:
            return current
        i = self.order.index(current.name)
        names = self.order[i+1:] + self.order[:i]
        if self.strict_order:
            candidate = next(c for c in self.task.chars if c.name == names[0])
            if (candidate.get_switch_priority(current_char=current, has_intro=True,
                                              target_low_con=False) <= 0
                    or candidate.healer_full_con_switch_locked()):
                return current
            return candidate
        candidates = []
        locked = []
        for name in names:
            candidate = next(c for c in self.task.chars if c.name == name)
            # Explicit native NO handles Lily's Slumberland, Phrolova's
            # off-field duration, and other kit-specific switch locks.
            priority = candidate.get_switch_priority(current_char=current, has_intro=True,
                                                     target_low_con=False)
            if priority <= 0:
                continue
            if candidate.healer_full_con_switch_locked():
                locked.append(candidate)
            else:
                candidates.append(candidate)
        # If only a healer with the shared cooldown is available (e.g. a duo),
        # mirror the native engine's deadlock fallback, but never ignore NO.
        target = next(iter(candidates or locked), current)
        return target

    def next_target(self, current, has_intro):
        if self.current_order() != self.order or current is not self.actor:
            return current
        if self._maestro_partial_target is not None and self.maestro_control(current):
            return self._maestro_partial_target
        if not has_intro:
            return current
        if self._target is not None:
            # Freeze the selected recipient for the entire switch transaction.
            return self._target if any(c is self._target for c in self.task.chars) else current
        return self._pick_target(current)

    def prepare_handoff(self, char):
        self._guard(char)
        if self.actor is not char or not self.ready or self._con(char) != 1:
            raise RotationIncomplete('universal rotation: full Concerto/field not verified')
        if self._protected_burst(char):
            raise RotationIncomplete('universal rotation: protected phase still active')
        self._target = self._pick_target(char)
        if self._target is char:
            self._target = None
            raise RotationIncomplete('universal rotation: no eligible recipient')
        planned = self.order[(self.order.index(char.name) + 1) % len(self.order)]
        if self._target.name != planned:
            self.task.log_info(f'Tower universal: {planned} currently locked; reroute to {self._target.name}')
        super().prepare_handoff(char)
        self.task.log_info(f'Tower universal: {char.name} -> {self._target.name}; '
                           f'configured buff window {self._profile_for(char).buff_seconds:g}s '
                           '(actual buff uptime unverified)')

    def _protected_burst(self, char):
        # Reuse all existing adaptive kit-specific guards.
        if super()._protected_burst(char):
            return True
        # Additional existing character state/markers, not new visual models.
        name = char.name
        if name == 'Zani':
            return bool(char.check_liber())
        if name == 'Jinhsi':
            return bool(char.incarnation)
        if name == 'Camellya':
            return bool(self.task.find_one('camellya_budding', threshold=.7))
        if name in ('Encore', 'Xiangliyao'):
            return bool(char.still_in_liberation())
        if name == 'Jiyan' and self._general_actor is char:
            # Jiyan's native Liberation routine has a roughly 12-second
            # attack window. This is a conservative timing guard, not an
            # observed hit or guaranteed stance.
            return (char.last_liberation > self._general_markers.get('last_liberation', -1)
                    and char.time_elapsed_accounting_for_freeze(char.last_liberation) < 12)
        if name == 'Augusta':
            return bool(char.check_majesty())
        if name == 'Iuno':
            return bool(self.task.find_feature('iuno_heavy', box='box_extra_action', threshold=.6))
        if name == 'Brant':
            return bool(char.is_forte_full() and char.resonance_available()
                        and getattr(char, 'perform_anchor', 0) <= self._general_markers.get('perform_anchor', 0))
        return False

    def _snapshot(self, char):
        return {name: getattr(char, name, -1) for name in self.CHECKPOINT_ATTRS}

    def _yinlin_for_jinhsi(self, char):
        return char.name == 'Yinlin' and 'Jinhsi' in self.order

    def _yinlin_stack_pass(self, char):
        """Build and observe enhanced Heavy spend before Jinhsi handoff."""
        if self._yinlin_forte_spent:
            # Preserve the 18s mark window instead of rebuilding another Forte.
            if self._con(char) != 1:
                self._basic(char, .8)
            self.native_requested = True
            return
        if not self.lib_count:
            self._lib(char)
        if not char.is_mouse_forte_full():
            self._skill(char)
            self._basic(char, 1.3)
        if char.is_mouse_forte_full():
            # A basic hit also attempts to establish the prerequisite Sinner's Mark.
            self._basic(char, .35)
            self._yinlin_forte_spent = self._forte(char, char.is_mouse_forte_full)
            if self._yinlin_forte_spent:
                self.task.log_info('Tower universal: Yinlin full Forte consumed; Punishment Mark hit unverified')
        self.native_requested = self._yinlin_forte_spent

    def maestro_control(self, char):
        # Timing evidence from the existing R animation return, not a new
        # visual Maestro detector. A real return to Phrolova ends Maestro.
        return tuple(self.order) == PHROLOVA_TRIO and phrolova_maestro_active(char)

    def _maestro_handoff(self, char):
        # A fresh R is the end of Phrolova's active turn. Never use attacks,
        # auxiliary Echo/Forte, or repeat R while waiting for the recipient.
        self.native_requested = True
        if self._general_handoff(char):
            return True
        session = getattr(self.task, '_shared_rotation_session', None)
        if self.maestro_control(char):
            if session is not None and session.active_profile is self:
                session.phrolova_maestro_handoff(char)
                return True
            # Assisted Tower has its own guarded switch transaction.
            if getattr(self.task, '_toa_team_rotation', None) is self:
                target = next(c for c in self.task.chars if c.name == 'Roccia')
                if target.get_switch_priority(current_char=char, has_intro=False,
                                              target_low_con=False) > 0:
                    self._maestro_partial_target = target
                    try:
                        self.task.phrolova_maestro_handoff(char, target)
                        return True
                    finally:
                        self._maestro_partial_target = None
        return False

    def _native_pass(self, char, deadline):
        """One native pass; all switch requests remain advisory."""
        self._guard(char)
        self.native_actor = char
        self.native_requested = False
        self.native_deadline = min(time.monotonic() + self.NATIVE_SECONDS, deadline)
        self.native_running = True
        self._general_passes += 1
        self.task.log_info(f'Tower universal: {char.name} native pass #{self._general_passes}')
        try:
            if self._yinlin_for_jinhsi(char):
                self._yinlin_stack_pass(char)
            else:
                char.perform()
        except NativePassExpired:
            self.task.log_info(f'Tower universal: {char.name} native checkpoint timeout; rechecking HUD')
        finally:
            self.native_running = False
            self.task._release_adaptive_native_inputs(self)
        self._guard(char)
        if (tuple(self.order) == PHROLOVA_TRIO and char.name == 'Roccia'
                and not self._support_echo_attempted
                and char.last_echo <= self._general_markers['last_echo']
                and not char.air_forte_ready()):
            heron = configured_heron_policy(self)
            phro = next(c for c in self.task.chars if c.name == 'Phrolova')
            if (self.maestro_control(phro) and (heron is None or not heron.is_wearer(char))
                    and char.echo_available()):
                self._support_echo_attempted = True
                self.echo_requested |= bool(char.click_echo(time_out=.5))
                self.task.log_info(f'Tower universal: Roccia early teammate Echo requested={self.echo_requested}; hit unverified')
                self._guard(char)

    def _general_handoff(self, char, *, degraded=False):
        self._guard(char)
        if self._con(char) != 1 or self._protected_burst(char):
            return False
        if self._pick_target(char) is char:
            return False
        if tuple(self.order) == PHROLOVA_TRIO and char.name == 'Phrolova' and not self.maestro_control(char):
            if not degraded:
                # Full Concerto alone is not an opener completion signal.
                return False
            self.task.log_info('Tower universal: Phrolova degraded handoff; Maestro return not observed')
        if self._yinlin_for_jinhsi(char) and not self._yinlin_forte_spent:
            if not degraded:
                return False
            self.task.log_info('Tower universal: Yinlin degraded handoff; enhanced Heavy spend not verified')
        if tuple(self.order) == PHROLOVA_TRIO and char.name == 'Cantarella':
            if char.last_perception_drain <= self._general_markers.get('last_perception_drain', -1):
                if not degraded:
                    return False
                self.task.log_info('Tower universal: Cantarella degraded handoff; Perception Drain spend not verified')
        # Unique teammate Echo casts are important for Hecate. Native Roccia
        # can request an early swap without casting Q; give each teammate
        # one opportunity through the normal equipped-Echo helper. Manually
        # configured Heron timing is still owned by the handoff policy.
        if (tuple(self.order) == PHROLOVA_TRIO and char.name in ('Roccia', 'Cantarella')
                and not self._support_echo_attempted and not self.echo_requested):
            self._support_echo_attempted = True
            phro = next(c for c in self.task.chars if c.name == 'Phrolova')
            if self.maestro_control(phro) and char.echo_available():
                self.echo_requested |= bool(char.click_echo(time_out=.5))
                self.task.log_info(f'Tower universal: {char.name} teammate Echo requested={self.echo_requested}; Hecate hit unverified')
                self._guard(char)
                if self._con(char) != 1 or self._pick_target(char) is char:
                    return False
        self.ready = True
        self.recovery_handoff = degraded
        label = 'degraded full-Concerto handoff' if degraded else 'native request + full Concerto'
        self.task.log_info(f'Tower universal: {char.name} {label}; exact combo and buffs unverified')
        char.switch_next_char()
        return True

    def _run_general(self, char, passes, deadline, recovery=False):
        for _ in range(passes):
            self._guard(char)
            if self.maestro_control(char):
                return self._maestro_handoff(char)
            con = self._con(char)
            if time.monotonic() >= deadline:
                break
            protected = self._protected_burst(char)
            # A second native pass can complete quickswap-style characters
            # without switching away. An already observed R is never
            # deliberately replayed by a generic injected R command.
            fresh_r = char.last_liberation > self._general_markers['last_liberation']
            if con == 1 and not protected and self.native_requested:
                # Prefer to let a main DPS native routine handle a ready R
                # once more rather than handing off an unused burst. Do not
                # force it if R is unavailable or the routine declines it.
                if (self._profile_for(char).role == 'MainDps' and not fresh_r
                        and char.liberation_available() and not self._attempted_full_lib):
                    self._attempted_full_lib = True
                elif self._general_handoff(char):
                    return True
            # Sleeping Lily cannot build resources with normal attacks.
            # Let the existing verified generic fallback handle this case.
            if char.name == 'Lily' and char.in_slumberland():
                if con == 1 and self._general_handoff(char, degraded=True):
                    return True
                return False
            # Jinhsi's opener may request a switch after only Echo. When
            # lacking Intro, a short native basic attack can build resources;
            # do not invent an Intro or set a character's internal flags.
            if (self._general_passes and con < 1 and not protected
                    and con <= self._general_last_con + .01):
                self._basic(char, .9)
                self._guard(char)
            self._general_last_con = con
            self._native_pass(char, deadline)
            if self.maestro_control(char):
                self.task.log_info('Tower universal: Phrolova R return; immediate switch-only handoff')
                return self._maestro_handoff(char)
            after = self._con(char)
            self.echo_requested |= char.last_echo > self._general_markers['last_echo']
            self.skill_requested |= char.last_res > self._general_markers['last_res']
            self.lib_count = int(char.last_liberation > self._general_markers['last_liberation'])
            self.task.log_info(f'Tower universal: {char.name} concerto={con:.0%}->{after:.0%}, '
                               f'R return={bool(self.lib_count)}, E request={self.skill_requested}, '
                               f'native switch request={self.native_requested}')
        self._guard(char)
        if self.maestro_control(char):
            return self._maestro_handoff(char)
        con = self._con(char)
        if con == 1 and not self._protected_burst(char):
            if self.native_requested:
                # At the limit, skip no longer: the native field is complete
                # only in the sense that it requested a handoff.
                return self._general_handoff(char, degraded=True)
            if recovery:
                return self._general_handoff(char, degraded=True)
        return False

    def perform(self, char):
        self._general_actor = None
        self._target = None
        self._guard(char)
        profile = self._profile_for(char)
        if profile.routine != 'native':
            self.task.log_info(f'Tower universal: {char.name} {profile.routine} character routine')
            return super().perform(char)
        self._start_field(char, wait_intro=False)
        self._general_actor = char
        self.native_actor = char
        self.native_requested = False
        self._general_passes = 0
        self._attempted_full_lib = False
        self._yinlin_forte_spent = False
        self._maestro_partial_target = None
        self._support_echo_attempted = False
        self._general_last_con = self._con(char)
        self._general_markers = self._snapshot(char)
        self._field_end = time.monotonic() + self.TOTAL_FIELD_SECONDS
        self.task.log_info(f'Tower universal: {char.name} role={profile.role}; native build-agnostic routine')
        if char.name == 'Rover' and getattr(char, 'display_name', None) not in (
                'Rover: Spectro', 'Rover: Havoc', 'Rover: Aero', 'Rover: Electro'):
            raise RotationIncomplete('universal rotation: Rover element not verified')
        if not self._run_general(char, self.MAX_NATIVE_PASSES,
                                 min(self._field_end, time.monotonic() + self.INITIAL_FIELD_SECONDS)):
            raise RotationIncomplete(f'{char.name}: universal native continuation exhausted')

    def recover(self, char):
        if self._general_actor is not char or self.actor is not char:
            return super().recover(char)
        self._guard(char)
        if char.name == 'Rover' and getattr(char, 'display_name', None) not in (
                'Rover: Spectro', 'Rover: Havoc', 'Rover: Aero', 'Rover: Electro'):
            return False
        if self.maestro_control(char):
            return self._maestro_handoff(char)
        if self.task.config.get('Auto Target', True):
            self.task.target_enemy(time_out=1)
            self._guard(char)
        deadline = self._field_end
        if self.strict_order:
            deadline = max(deadline, time.monotonic() + 8)
        return self._run_general(char, self.RECOVERY_NATIVE_PASSES, deadline, recovery=True)

    def guarded_recovery_step(self, char):
        if self._general_actor is not char:
            return super().guarded_recovery_step(char)
        self._guard(char)
        if (char.name == 'Rover' and getattr(char, 'display_name', None) not in
                ('Rover: Spectro', 'Rover: Havoc', 'Rover: Aero', 'Rover: Electro')):
            char.sleep(.25, check_combat=False)
            return
        if self.maestro_control(char):
            if not self._maestro_handoff(char):
                char.sleep(.15, check_combat=False)
            return
        if self._protected_burst(char) or (char.name == 'Lily' and char.in_slumberland()):
            # Continue with the kit's own native checkpoints on the next
            # recovery slice rather than sending unrelated raw attacks.
            char.sleep(.25, check_combat=False)
            return
        if self._general_handoff(char, degraded=True):
            return
        self._basic(char, .8)

    def protected_for_fallback(self, char):
        self._guard(char)
        # Never degrade an unidentified Rover into an arbitrary routine, or
        # switch away from a recognized active finisher/burst.
        if char.name == 'Rover' and getattr(char, 'display_name', None) not in (
                'Rover: Spectro', 'Rover: Havoc', 'Rover: Aero', 'Rover: Electro'):
            return True
        return self.maestro_control(char) or super().protected_for_fallback(char)
