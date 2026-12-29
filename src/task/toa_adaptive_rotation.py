"""Tower-only hybrid of existing character routines and guided handoffs.

Native switch requests are advisory, not permission to change characters.
HUD returns and input milestones are not proof of hits or buff application.
"""
import time

from src.task.toa_team_rotation import RotationIncomplete, matching_team
from src.task.toa_character_profiles import UNIVERSAL_PROFILE, plan_party
from src.task.toa_guided_rotation import (
    GuidedTeamRotation, GUIDED_ORDERS, AUGUSTA_PROFILE, GENERIC_PROFILE,
    LEGACY_PROFILE, ROTATION_SETTING, guided_order, selected_profile,
)

MODE_SETTING = 'Combat Mode'
GENERIC_MODE = GENERIC_PROFILE
GUIDED_MODE = 'Guided Team Rotation'
ADAPTIVE_MODE = 'Adaptive Team Rotation'
MODE_OPTIONS = (GENERIC_MODE, GUIDED_MODE, ADAPTIVE_MODE)


def resolve_profile(config, legacy_setting, chars):
    mode = config.get(MODE_SETTING, GUIDED_MODE)
    if mode == GENERIC_MODE:
        return GENERIC_PROFILE
    if mode == GUIDED_MODE:
        return selected_profile(config, legacy_setting)
    if mode != ADAPTIVE_MODE:
        return None
    requested = config.get(ROTATION_SETTING, LEGACY_PROFILE)
    matches = ([AUGUSTA_PROFILE] if matching_team(chars) else []) + [
        profile for profile in GUIDED_ORDERS if guided_order(profile, chars)]
    if requested in (LEGACY_PROFILE, GENERIC_PROFILE):
        if len(matches) == 1:
            return matches[0]
        return UNIVERSAL_PROFILE if not matches and plan_party(chars) else None
    return requested if requested in matches else None


class NativePassExpired(RotationIncomplete):
    """Cooperative timeout at a native combat checkpoint."""


class AdaptiveTeamRotation(GuidedTeamRotation):
    # Preserve the calibrated healer, Mornye and Lingyang paths. In particular,
    # do not replace Lingyang's anti-spam logic with the generic routine.
    NATIVE_ACTORS = frozenset(('Sanhua', 'Zhezhi', 'Carlotta', 'Cartethyia',
                               'Rover', 'Chisa', 'YangYangSp'))
    NATIVE_SECONDS = 24
    CONTINUE_STEPS = 18
    CONTINUE_SECONDS = 24

    def __init__(self, task, profile):
        super().__init__(task, profile)
        self.strict_order = False
        self.native_running = False
        self.native_actor = None
        self.native_deadline = 0
        self.native_requested = False
        self.native_before = {}
        self.native_observed = False
        self.native_lib_seen = False
        self.native_mouse = None
        self.native_keys = set()

    def check_native_deadline(self):
        if self.native_running and time.monotonic() >= self.native_deadline:
            raise NativePassExpired('native field checkpoint exceeded time limit')

    def capture_native_switch(self, char):
        # Do not invoke callbacks or honor free_intro/target_low_con from the
        # original handler; the profile owns the actual switch transaction.
        if char is not self.actor:
            raise RotationIncomplete('native switch requested for unexpected actor')
        self.native_requested = True
        self.task.log_info(f'Tower adaptive: {char.name} native switch deferred')

    def _new(self, char, attribute):
        return getattr(char, attribute, -1) > self.native_before.get(attribute, -1)

    def _native_observe(self, char):
        """Merge native observations, never replay a known completed phase."""
        self._guard(char)
        if self.native_observed:
            if char.name == 'Carlotta' and self.native_lib_seen:
                self._observe_carlotta_cooldown(char)
            return
        self.native_observed = True
        self.skill_requested |= self._new(char, 'last_res')
        self.echo_requested |= self._new(char, 'last_echo')
        self.native_lib_seen = self._new(char, 'last_liberation')
        if self.native_lib_seen and not self.lib_count:
            self.lib_count = 1
            self.task.log_info(f'Tower adaptive: {char.name} native Liberation HUD return')
        name = char.name
        if name == 'Sanhua':
            # Native routine releases its timed heavy before asking to swap.
            self.heavy_requested |= self.native_requested
            self.ready |= bool(self.skill_requested and self.lib_count and self.heavy_requested)
        elif name == 'Zhezhi':
            if char.resonance_blue():
                self.blue_seen = self.heavy_requested = True
                self.ready = self.followup = False
            elif self._new(char, 'last_blue_chain_return'):
                self.blue_seen = self.followup = True
            self.ready |= bool(self.followup and self.lib_count and not char.resonance_blue())
        elif name == 'Carlotta':
            self.forte_seen |= bool(char.liberation_ready or self._new(char, 'last_forte_clear'))
            if self.lib_count and self.carlotta_burst_started is None:
                self.carlotta_burst_started = time.monotonic()
            if self.lib_count:
                # Native R return is enough to resume its burst, but does
                # not establish that the enhanced heavy actually hit.
                self.forte_seen = True
                self._observe_carlotta_cooldown(char)
        elif name == 'Cartethyia':
            self.cart_final_requested |= self._new(char, 'last_final_liberation')
            if not char.is_small():
                self.cart_transformed = True
                self.ready = False
            elif self.cart_final_requested:
                self.cart_final_requested = self.cart_final_seen = self.ready = True
        elif name == 'Rover':
            self.rover_forte_seen |= bool(self.native_before.get('forte_full') and not char.is_forte_full())
            self.ready |= bool(self.rover_forte_seen and self.lib_count)
        elif name == 'Chisa':
            self.forte_seen |= self._new(char, 'last_forte_finish')
            self.followup |= self.forte_seen
            self.ready |= bool(self.forte_seen and self.lib_count)
        # Xuanling's native stance/Plume state is not recognizable yet.
        # Retain native R/E but require guided stance/Heavy continuation.

    def _observe_carlotta_cooldown(self, char):
        if not self.carlotta_burst_finished:
            if self.task.get_cd('liberation') >= 3 and not char.liberation_available():
                self.task.next_frame()
                self._guard(char)
                if self.task.get_cd('liberation') >= 3 and not char.liberation_available():
                    self.carlotta_burst_finished = True
                    self.task.log_info('Tower adaptive: Carlotta burst cooldown observed (shots/hits unverified)')
        if self.carlotta_burst_finished and char.get_forte() >= 1 and char.has_cd('resonance'):
            self.followup = True
        self.ready |= bool(self.forte_seen and self.carlotta_burst_finished and self.followup)

    def _protected_burst(self, char):
        if char.name == 'Carlotta':
            return bool(self.lib_count and not self.carlotta_burst_finished)
        if char.name == 'Cartethyia':
            return not char.is_small()
        if char.name == 'Zhezhi':
            return bool(char.resonance_blue())
        return super()._protected_burst(char)

    def protected_for_fallback(self, char):
        self._guard(char)
        return self.actor is char and self._protected_burst(char)

    def _continue(self, char, steps, recovery=False):
        start = time.monotonic()
        action = self._actions()[char.name]
        for step in range(steps):
            con = self._con(char)
            self._native_observe(char)
            protected = self._protected_burst(char)
            if self.ready and con == 1 and not protected:
                self.task.log_info(f'Tower adaptive: {char.name} planned handoff; native/guided milestones, hits unverified')
                char.switch_next_char()
                return True
            if recovery and step >= 4 and con == 1 and not protected:
                self.ready = self.recovery_handoff = True
                self.task.log_info(f'Tower adaptive: {char.name} degraded full-Concerto handoff; combo unverified')
                char.switch_next_char()
                return True
            if time.monotonic() - start >= self.CONTINUE_SECONDS:
                break
            self.task.log_info(f'Tower adaptive: {char.name} continuation {step+1}, concerto={con:.0%}, '
                               f'protected={protected}, progress={self._progress_marker()}')
            if self.ready and not protected:
                # Weapon/ER differences and missed hits are handled by the
                # actual resource ring, not an assumed fixed number of hits.
                self._basic(char, .9)
                if not self.skill_requested:
                    self.skill_requested = self._skill(char)
            else:
                try:
                    action(char)
                except RotationIncomplete:
                    self._guard(char)
                    if self._protected_burst(char):
                        raise
                    self._basic(char, .7)
        return False

    def perform(self, char):
        self.native_actor = None
        if (self.opener_pending or char.name not in self.NATIVE_ACTORS
                or (self.strict_order and char.name in ('Carlotta', 'Zhezhi'))
                or (char.name == 'Chisa' and char.is_dps_config())):
            self.task.log_info(f'Tower adaptive: {char.name} calibrated guided routine')
            return super().perform(char)
        self._start_field(char, wait_intro=False)
        self.native_actor = char
        self.native_requested = False
        self.native_observed = self.native_lib_seen = False
        self._con(char)  # verify Aero identity and reset cached Concerto
        attrs = ('last_res', 'last_liberation', 'last_echo', 'last_blue_chain_return',
                 'last_forte_clear', 'last_final_liberation', 'last_forte_finish')
        self.native_before = {a: getattr(char, a, -1) for a in attrs}
        self.native_before['forte_full'] = bool(char.is_forte_full())
        self.native_deadline = time.monotonic() + self.NATIVE_SECONDS
        self.native_running = True
        self.task.log_info(f'Tower adaptive: {char.name} native combat pass')
        try:
            char.perform()
        except NativePassExpired as exc:
            self.task.log_info(f'Tower adaptive: {char.name} {exc}; recheck current field')
        finally:
            self.native_running = False
            self.task._release_adaptive_native_inputs(self)
        self._guard(char)
        if not self._continue(char, self.CONTINUE_STEPS):
            raise RotationIncomplete(f'{char.name}: adaptive continuation exhausted')

    def recover(self, char):
        if self.native_actor is not char or self.actor is not char:
            return super().recover(char)
        self._guard(char)
        if self.task.config.get('Auto Target', True):
            self.task.target_enemy(time_out=1)
            self._guard(char)
        return self._continue(char, self.RECOVERY_STEPS, recovery=True)

    def guarded_recovery_step(self, char):
        """Last-resort paced same-field action, never native free switching."""
        self._guard(char)
        if self.actor is not char:
            raise RotationIncomplete('guarded recovery: field not initialized')
        protected = self._protected_burst(char)
        if not protected and self._con(char) == 1:
            self.ready = self.recovery_handoff = True
            target = self.next_target(char, True)
            if (target is not char and
                    target.get_switch_priority(current_char=char, has_intro=True, target_low_con=False) > 0):
                self.task.log_info(f'Adaptive combat: {char.name} guarded full-Concerto handoff; combo unverified')
                char.switch_next_char()
                return
        action = self._actions().get(char.name)
        if action is not None:
            before = self._progress_marker()
            try:
                action(char)
            except RotationIncomplete:
                self._guard(char)
                if self._protected_burst(char):
                    # A genuine cooldown may return only after a cinematic.
                    # Keep checking it instead of replaying the entire burst.
                    char.sleep(.25, check_combat=False)
                    return
            if before != self._progress_marker():
                return
        if self._protected_burst(char):
            char.sleep(.25, check_combat=False)
        else:
            self._basic(char, .8)
            self.skill_requested |= self._skill(char)

    def prepare_handoff(self, char):
        self._guard(char)
        if self._protected_burst(char):
            raise RotationIncomplete(f'{char.name}: active burst/chain cannot be interrupted')
        # For a native completed phase, preserve the existing full-Concerto
        # double-read and exact next-target check.
        return super().prepare_handoff(char)
