"""Opt-in Tower-only team profiles. Guides define action order; HUD evidence
and bounded recovery govern the actual handoff. Not frame-perfect macros.
"""
import time

from src.task.toa_team_rotation import RotationIncomplete

ROTATION_SETTING = 'Rotation Profile'
LEGACY_PROFILE = 'Existing settings'
GENERIC_PROFILE = 'Generic Auto Combat'
AUGUSTA_PROFILE = 'Augusta / Iuno / Shorekeeper'
LINGYANG_PROFILE = 'Lingyang / Sanhua'
CARLOTTA_PROFILE = 'Carlotta / Zhezhi / Mornye'
CARLOTTA_CORE_PROFILE = 'Carlotta / Zhezhi'
CARTETHYIA_PROFILE = 'Cartethyia / Aero Rover'
XUANLING_PROFILE = 'Yangyang: Xuanling / Chisa'
RECOVERY_SETTING = 'Recover Interrupted Rotations'
PROFILE_OPTIONS = (LEGACY_PROFILE, GENERIC_PROFILE, AUGUSTA_PROFILE, LINGYANG_PROFILE,
                   CARLOTTA_PROFILE, CARLOTTA_CORE_PROFILE, CARTETHYIA_PROFILE, XUANLING_PROFILE)
GUIDED_ORDERS = {
    LINGYANG_PROFILE: ('Sanhua', 'Lingyang'),
    CARLOTTA_PROFILE: ('Mornye', 'Zhezhi', 'Carlotta'),
    CARLOTTA_CORE_PROFILE: ('Zhezhi', 'Carlotta'),
    CARTETHYIA_PROFILE: ('Rover', 'Cartethyia'),
    XUANLING_PROFILE: ('Chisa', 'YangYangSp'),
}
GUIDED_OPENERS = {LINGYANG_PROFILE: 'Sanhua', CARLOTTA_PROFILE: 'Carlotta'}
UNIVERSAL_SUPPORTS = frozenset(('Baizhi', 'Verina', 'ShoreKeeper', 'Douling'))
# Additional two-resonator cores can opt into the same support policies.
OPTIONAL_SUPPORT_CORES = frozenset((LINGYANG_PROFILE, CARLOTTA_CORE_PROFILE,
                                    CARTETHYIA_PROFILE, XUANLING_PROFILE))



def selected_profile(config, legacy_setting):
    choice = config.get(ROTATION_SETTING, LEGACY_PROFILE)
    if choice == LEGACY_PROFILE:
        return AUGUSTA_PROFILE if config.get(legacy_setting, False) else GENERIC_PROFILE
    return choice


def guided_order(profile, chars):
    """Return the fixed handoff order for the observed roster, or None.

    Exactly one supported healer may precede an optional two-character
    core. Never reinterpret an unknown third character as a healer.
    """
    core = GUIDED_ORDERS.get(profile)
    if not core or len(chars) not in (2, 3):
        return None
    names = {getattr(c, 'name', None) for c in chars}
    indices = {getattr(c, 'index', None) for c in chars}
    if len(names) != len(chars) or indices != set(range(len(chars))):
        return None
    # Rover identity is shared between elements; disallow a known wrong form.
    # An off-field unknown form is verified on its first active field entry.
    if profile == CARTETHYIA_PROFILE:
        rover = next((c for c in chars if c.name == 'Rover'), None)
        form = getattr(rover, 'display_name', None)
        if isinstance(form, str) and form not in ('Rover', 'Rover: Aero'):
            return None
    if names == set(core):
        return core
    if profile in OPTIONAL_SUPPORT_CORES and len(chars) == len(core) + 1 and set(core) <= names:
        support = names - set(core)
        if len(support) == 1 and support <= UNIVERSAL_SUPPORTS:
            return (next(iter(support)), *core)
    return None


def guided_team_matches(profile, chars):
    return guided_order(profile, chars) is not None


def guided_opener(profile, chars):
    order = guided_order(profile, chars)
    if order is None:
        return None
    if profile in OPTIONAL_SUPPORT_CORES:
        return order[0]
    return GUIDED_OPENERS[profile]


class GuidedTeamRotation:
    MAX_STEPS = 36
    MAX_FIELD_SECONDS = 38
    MAX_STALLED_STEPS = 10
    RECOVERY_STEPS = 12

    def __init__(self, task, profile):
        self.task = task
        self.profile = profile
        order = self.current_order()
        if not order:
            raise RotationIncomplete('selected rotation does not match detected party')
        self.order = order
        self.opener_pending = profile == CARLOTTA_PROFILE
        # This flag is for the legacy Augusta opener only. A distinct flag
        # prevents accidental use of Augusta-specific handoff conditions.
        self.opener_in_progress = False
        self.setup_in_progress = False
        self.actor = None
        self.sk_liberation_at = None

    def current_order(self):
        return guided_order(self.profile, self.task.chars)

    def next_target(self, current, has_intro):
        if self.current_order() != self.order:
            return current
        if self.setup_in_progress and current.name == 'Carlotta':
            name = 'Mornye'
        elif has_intro and current.name in self.order:
            name = self.order[(self.order.index(current.name) + 1) % len(self.order)]
        else:
            return current
        return next(c for c in self.task.chars if c.name == name)

    def _guard(self, char):
        if self.current_order() != self.order:
            raise RotationIncomplete('guided rotation: team changed')
        if not self.task._rotation_ready(guided_wait=True):
            raise RotationIncomplete('guided rotation: challenge HUD unavailable')
        in_team, index, count = self.task.in_team()
        if (not in_team or index != char.index or count != len(self.order)
                or self.task.get_current_char() is not char):
            raise RotationIncomplete('guided rotation: active party slot uncertain')

    def _con(self, char):
        self._guard(char)
        con = self.task.get_current_con()
        if con == 1:
            self.task.next_frame()
            self._guard(char)
            con = self.task.get_current_con()
        if char.name == 'Rover' and self.profile == CARTETHYIA_PROFILE:
            if getattr(char, 'display_name', None) != 'Rover: Aero':
                raise RotationIncomplete('Aero Rover elemental form not verified')
        char.current_con = con
        return con

    def _basic(self, char, seconds=.7):
        self._guard(char)
        char.continues_normal_attack(seconds, until_con_full=False)

    def _skill(self, char, timeout=.9):
        self._guard(char)
        if not char.resonance_available():
            return False
        requested = bool(char.click_resonance(time_out=timeout, send_click=False)[0])
        self._guard(char)
        return requested

    def _lib(self, char):
        self._guard(char)
        if char.liberation_available() and char.click_liberation(click_f=False):
            # The native helper already observed the animation's HUD return.
            # Retain this marker if the next guard sees a transient HUD loss.
            self.lib_count += 1
            if char.name == 'Carlotta':
                self.carlotta_burst_started = time.monotonic()
            self._guard(char)
            self.task.log_info(f'Tower guided: {char.name} Liberation HUD return #{self.lib_count}')
            return True
        return False

    def _hold(self, char, duration):
        self._guard(char)
        self.task.mouse_down()
        try:
            char.sleep(duration)
        finally:
            self.task.mouse_up()
        char.sleep(.15)
        self._guard(char)

    def _forte(self, char, marker):
        # Check the marker before and after; never interpret a sent input
        # alone as a successful Forte cast.
        self._guard(char)
        if not marker():
            return False
        self.task.mouse_down()
        try:
            cleared = bool(self.task.wait_until(lambda: not marker(), time_out=2))
        finally:
            self.task.mouse_up()
        char.sleep(.15)
        self._guard(char)
        return cleared and not marker()

    def _start_field(self, char, *, wait_intro=True):
        self.actor = char
        self.started = time.monotonic()
        self.lib_count = 0
        self.carlotta_burst_started = None
        self.carlotta_burst_requests = 0
        self.carlotta_burst_finished = False
        self.skill_requested = False
        self.heavy_requested = False
        self.forte_seen = False
        self.followup = False
        self.blue_seen = False
        self.blue_casts = 0
        self.lion_started = None
        self.lion_steps = 0
        self.lion_duration = 9.0
        self.lingyang_ground_steps = 0
        self.lingyang_target_locked = True
        self.lingyang_r_attempts = 0
        self.lingyang_last_r = None
        self.lingyang_recovery_handoff = False
        self.ready = False
        self.recovery_handoff = False
        self.cart_transformed = False
        self.cart_final_requested = False
        self.cart_final_seen = False
        self.xuanling_stance_steps = 0
        self.xuanling_heavy_steps = 0
        self.rover_forte_seen = False
        self.echo_requested = False
        self.support_built = False
        self.buling_pairs = set()
        self.buling_build_rounds = 0
        self.support_basic_time = 0.0
        self.support_forte_attempted = False
        char.last_perform = time.time()
        self._guard(char)
        self.task.log_info(f'Tower guided: {char.name} entry intro={char.has_intro}')
        if wait_intro:
            char.wait_intro(click=False)
        self._guard(char)
        if char.name == 'ShoreKeeper' and self.sk_liberation_at is not None:
            age = time.monotonic() - self.sk_liberation_at
            self.task.log_info(f'Tower guided: Shorekeeper return intro={char.has_intro}, '
                               f'{age:.1f}s since realm cast (Discernment not visually verified)')
            self.sk_liberation_at = None

    def _support_basic(self, char, seconds):
        self._basic(char, seconds)
        self.support_basic_time += seconds

    def _support_plunge(self, char, duration=.55):
        # Jump and short attack window, not a claimed Frost/Photosynthesis hit.
        self._guard(char)
        self.task.jump(after_sleep=.2)
        self._basic(char, duration)
        self._guard(char)
        self.support_forte_attempted = True
        self.support_basic_time = 0.0

    def _shorekeeper_support_step(self, char):
        # Follow the Augusta profile's conservative late-realm policy.
        # The realm must be cast before the healer's full-Concerto handoff;
        # only the observed return from R is treated as a cast marker.
        if not self.support_built:
            self._support_basic(char, 1.2 if char.has_intro else 1.8)
            self.skill_requested = self._skill(char)
            self._support_basic(char, .9)
            self.support_built = True
        if self.lib_count and self._con(char) == 1:
            self.ready = True
            return
        self.skill_requested = self._skill(char) or self.skill_requested
        self._guard(char)
        if char.is_mouse_forte_full() or char.is_forte_full():
            self._hold(char, .45)
            self.support_forte_attempted = True
            self.support_basic_time = 0
        elif self.support_basic_time >= 2:
            self._support_plunge(char, .35)
            self.support_basic_time = 0
        con = self._con(char)
        if (not self.lib_count and self.support_forte_attempted and con >= .80
                and self._lib(char)):
            self.sk_liberation_at = time.monotonic()
            self.task.log_info(f'Tower guided: Shorekeeper late realm cast near handoff, concerto before R={con:.0%}')
        self.ready = bool(self.lib_count and self.support_forte_attempted)
        if not self.ready or self._con(char) != 1:
            self._support_basic(char, .85)

    def _verina_support_step(self, char):
        # Intro and E can supply Photosynthesis without a long ground chain.
        # With no Intro, charge first; do not assume Sequence 2 / Variation.
        if not self.support_built:
            if not char.has_intro:
                self._support_basic(char, 1.2)
            self.support_built = True
        if not self.skill_requested:
            self.skill_requested = self._skill(char)
            if not self.skill_requested:
                self._support_basic(char, .65)
                return
        if not self.lib_count:
            self._lib(char)
        # Even if the ring filled via Variation, try healing through the
        # Forte air attacks when R is missing. More attacks only if needed.
        con = self._con(char)
        if not self.support_forte_attempted and (con != 1 or not self.lib_count):
            self._support_plunge(char, .8)
        self.ready = bool(self.skill_requested and
                          (self.lib_count or self.support_forte_attempted))
        if self._con(char) != 1:
            if self.support_forte_attempted and self.support_basic_time >= 1.2:
                self._support_plunge(char, .65)
                self.support_basic_time = 0
            else:
                self._support_basic(char, .65)
                self._skill(char)

    def _baizhi_support_step(self, char):
        # Basics generate Concentration. E and the heavy attack consume it;
        # prioritize a charged E rather than casting it into an empty gauge.
        if not self.support_built:
            self._support_basic(char, 1.0)
            self.support_built = True
        if not self.lib_count:
            self._lib(char)
        if not self.skill_requested:
            if self.support_basic_time < 1.8 and not char.is_forte_full():
                self._support_basic(char, .85)
            self.skill_requested = self._skill(char)
            if self.skill_requested:
                self.support_basic_time = 0
            else:
                self._support_basic(char, .65)
                return
        # The charged skill already consumes Forte. A heavy is needed only
        # if live Concerto still falls short (not a presumed weapon rank).
        self.ready = self.skill_requested
        if self._con(char) != 1:
            self._support_basic(char, .95)
            if self._con(char) != 1 and (char.is_forte_full() or self.support_basic_time >= 1.8):
                self._hold(char, .6)
                self.support_forte_attempted = True
                self.support_basic_time = 0

    def _carlotta_setup(self, char):
        if char.name != 'Carlotta':
            raise RotationIncomplete('Carlotta opener requires Carlotta active')
        # E and follow-up E before refreshing the team's support buffs.
        for _ in range(6):
            self._skill(char, timeout=1.2)
            self._guard(char)
            # A quarter of the gauge plus skill cooldown is the setup
            # evidence, rather than counting individual key presses.
            if char.get_forte() >= 1 and char.has_cd('resonance'):
                self.setup_in_progress = True
                try:
                    self.task.log_info('Tower guided: Carlotta initial Substance and skill cooldown observed')
                    self._con(char)
                    self.task.switch_next_char(char)
                    self.opener_pending = False
                finally:
                    self.setup_in_progress = False
                return
            char.sleep(.2)
        raise RotationIncomplete('Carlotta opener: Substance/cooldown not observed; no early swap')

    def _buling_support_step(self, char):
        """Build both trigram pair types before Harmony; no blind charged attacks."""
        con = self._con(char)
        if self.lib_count and len(self.buling_pairs) == 2 and con == 1:
            self.ready = True
            return
        if (getattr(self, 'strict_order', False) and not self.lib_count and con == 1
                and self.buling_build_rounds >= 2 and char.liberation_available()):
            if self._lib(char):
                self.task.log_info('Buling: available Liberation used at full Concerto; pair types unverified')
                self.ready = self.recovery_handoff = True
                return
        if len(self.buling_pairs) == 2 and not self.lib_count:
            if self._lib(char):
                return
            # Missing Resonance Energy is distinct from Concerto; build
            # energy using safe normals and available skill rather than swap.
            self._basic(char, .8)
            self.skill_requested |= self._skill(char)
            return
        if self.lib_count:
            self._basic(char, .65)
            self.skill_requested |= self._skill(char)
            return

        gua = char.gua()
        if getattr(self, 'strict_order', False):
            self.task.log_info(f'Buling: trigram HUD={gua or "unreadable"}, pair types={sorted(self.buling_pairs)}, '
                               f'build rounds={self.buling_build_rounds}, concerto={con:.0%}')
        if (isinstance(gua, str) and 2 <= len(gua) <= 4
                and set(gua) <= {'G', 'Z'}
                and (len(gua) == 4 or self.buling_pairs or self.buling_build_rounds >= 2)):
            self.task.next_frame()
            self._guard(char)
            if char.gua() == gua:
                possible = {'same' if pair[0] == pair[1] else 'mixed'
                            for pair in (gua[:2], gua[-2:])}
                if possible - self.buling_pairs or len(gua) == 4:
                    self.task.mouse_down()
                    after = gua
                    try:
                        deadline = time.monotonic() + 1.15
                        for _ in range(30):
                            char.sleep(.045)
                            self.task.next_frame()
                            self._guard(char)
                            after = char.gua()
                            # Immediately release on consumption, unknown HUD,
                            # or fewer than two trigrams, even on misread.
                            if after != gua or time.monotonic() >= deadline:
                                break
                    finally:
                        self.task.mouse_up()
                    self.task.next_frame()
                    self._guard(char)
                    # Do not assume the gauge grows in a specific direction.
                    # Infer the removed pair only from the stable residual row.
                    removed = set()
                    if after == gua[2:]:
                        removed.add('same' if gua[0] == gua[1] else 'mixed')
                    if after == gua[:-2]:
                        removed.add('same' if gua[-2] == gua[-1] else 'mixed')
                    if len(removed) == 1 and char.gua() == after:
                        pair_type = removed.pop()
                        self.buling_pairs.add(pair_type)
                        self.support_forte_attempted = True
                        self.task.log_info(f'Buling: {pair_type} pair consumed (HUD inference); '
                                           f'pair types={sorted(self.buling_pairs)}')
                    return
        # Existing normal/skill chain produces four trigrams when all hits
        # connect. Always re-read the row; interruption can change its order.
        self._basic(char, 1.2)
        self.skill_requested |= self._skill(char)
        self._basic(char, 1.0)
        self.buling_build_rounds += 1

    def _sanhua_step(self, char):
        # Ice creation before release; use the existing timing calibration
        # as a request, never as proof of a detonation hitting the target.
        if not self.skill_requested:
            self.skill_requested = self._skill(char)
            if not self.skill_requested:
                self._basic(char)
                return
        if not self.lib_count:
            self._lib(char)
        before = self._con(char)
        if not self.heavy_requested or before != 1:
            self._hold(char, .85)
            self.heavy_requested = True
            char.sleep(.65)
            after = self._con(char)
            self.task.log_info(f'Tower guided: Sanhua timed heavy requested, Concerto {before:.0%} -> {after:.0%}')
            self.ready = bool(self.skill_requested and self.lib_count and self.heavy_requested)
            if after != 1:
                self._basic(char, .55)
        else:
            self.ready = bool(self.skill_requested and self.lib_count and self.heavy_requested)
            if not self.ready:
                self._basic(char, .55)

    def _lingyang_retarget(self, char):
        # Reuse the existing lock detector, which does not toggle a visible
        # lock off. Respect manual targeting, and never move blindly.
        if not self.task.config.get('Auto Target', True):
            return True
        self._guard(char)
        found = self.task.target_enemy(time_out=.8)
        self._guard(char)
        if not found:
            self.task.log_info('Tower guided: Lingyang target not confirmed; basic recovery only')
        return bool(found)

    def _lingyang_single_skill(self, char):
        # Ancient Arts/Furious Punches and Mountain Roamer can stay lit after
        # a cast. A looping click_resonance therefore repeats E instead of
        # alternating with the basics that enable/enhance the next skill.
        self._guard(char)
        if not char.resonance_available():
            return False
        char.send_resonance_key()
        char.sleep(.22, check_combat=False)
        self._guard(char)
        return True

    def _lingyang_observe_r_cooldown(self, char):
        # Only check after an input in this field turn. A cooldown from the
        # preceding rotation is not evidence of a fresh Liberation.
        if not self.lingyang_r_attempts:
            return False
        self._guard(char)
        if self.task.get_cd('liberation') >= 3 and not char.liberation_available():
            self.task.next_frame()
            self._guard(char)
            if self.task.get_cd('liberation') >= 3 and not char.liberation_available():
                self.lib_count = 1
                self.task.log_info('Tower guided: Lingyang Liberation cooldown observed after R request (animation unverified)')
                return True
        return False

    def _lingyang_try_liberation(self, char):
        if self.lib_count or self._lingyang_observe_r_cooldown(char) or self.lingyang_r_attempts >= 3:
            return
        now = time.monotonic()
        if self.lingyang_last_r is not None and now - self.lingyang_last_r < 2.0:
            return
        self._guard(char)
        if not char.liberation_available():
            return
        self.lingyang_r_attempts += 1
        self.lingyang_last_r = now
        if not self._lib(char) and not self._lingyang_observe_r_cooldown(char):
            self.task.log_info('Tower guided: Lingyang R unconfirmed; rebuild with basics before retry')

    def _lingyang_step(self, char):
        if not self.forte_seen:
            # The prior policy called E repeatedly whenever R could not be
            # confirmed. Give ground basics time to reach the enhanced skill,
            # then issue at most one E per basic chain.
            if self.lingyang_ground_steps % 2 == 0 or not self.lingyang_target_locked:
                self.lingyang_target_locked = self._lingyang_retarget(char)
            if self.lingyang_target_locked:
                self._lingyang_try_liberation(char)
            marker = char.is_mouse_forte_full
            if not marker() and char.is_forte_full():
                marker = char.is_forte_full
            if self.lingyang_target_locked and self._forte(char, marker):
                self.forte_seen = True
                self.lion_started = time.monotonic()
                self.lion_duration = 9.0 if self.lib_count else 4.5
                self.task.log_info(f'Tower guided: Lingyang Forte marker cleared; starting Lion window ({self.lion_duration:.1f}s, R confirmed={bool(self.lib_count)})')
            else:
                self._basic(char, 1.25)
                if self.lingyang_target_locked:
                    self._lingyang_single_skill(char)
                self.lingyang_ground_steps += 1
                # A complete buffed burst remains preferred. If R/Forte cannot
                # be found after real recovery inputs and the ring is full,
                # deliberately cycle to the support rather than stall forever.
                if (self.lingyang_ground_steps >= 6 and self._con(char) == 1
                        and not char.is_mouse_forte_full() and not char.is_forte_full()):
                    self.lingyang_recovery_handoff = True
                    self.ready = True
                    self.task.log_info('Tower guided: Lingyang recovery handoff at full Concerto; burst not observed (not an optimized rotation)')
                return
        if not self.followup:
            # Sanhua boosts basic damage; alternate basic -> one E in the
            # timed Lion window. An E request is not proof of Mountain Roamer.
            if self.lion_steps % 2 == 0 or not self.lingyang_target_locked:
                self.lingyang_target_locked = self._lingyang_retarget(char)
            self._basic(char, .6)
            self.lion_steps += 1
            if time.monotonic() - self.lion_started >= self.lion_duration:
                self._basic(char, .65)
                self.followup = True
                self.task.log_info('Tower guided: Lingyang Lion window completed; finisher requested')
            elif self.lingyang_target_locked:
                self._lingyang_single_skill(char)
        elif self._con(char) != 1:
            self._basic(char, .85)
        self.ready = self.forte_seen and self.followup

    def _mornye_step(self, char):
        if not self.forte_seen:
            if not char.on_air():
                if char.is_mouse_forte_full():
                    self._hold(char, .5)
                else:
                    self._basic(char, .9)
                    self._skill(char)
                return
            # Use actual airborne marker and full Forte, not a fixed combo.
            self._basic(char, .9)
            self._skill(char)
            if char.on_air() and self._forte(char, char.is_mouse_forte_full):
                self.forte_seen = True
                self.task.log_info('Tower guided: Mornye airborne Forte marker cleared')
        if self.forte_seen and not self.lib_count:
            self._lib(char)
        self.ready = self.forte_seen and self.lib_count > 0
        if not self.ready or self._con(char) != 1:
            self._basic(char, .55)
            self._skill(char)

    def _zhezhi_step(self, char):
        # Build Forte before creating phantasms; use the existing blue
        # marker to supervise the teleport chain rather than assuming S/weapon.
        if not self.lib_count and not self.blue_seen:
            self._lib(char)
        if not self.followup:
            if char.resonance_blue():
                if not self.heavy_requested:
                    self._hold(char, .55)
                    self.heavy_requested = True
                    self.blue_seen = True
                if char.resonance_blue() and char.resonance_available():
                    self._guard(char)
                    char.send_resonance_key()
                    char.sleep(.38)
                    self._guard(char)
                    self.blue_casts += 1
                else:
                    # A highlighted chain may temporarily be unable to cast.
                    # Give the animation time to finish instead of spinning.
                    char.sleep(.20, check_combat=False)
                    self._guard(char)
                if self.blue_seen and self.blue_casts >= 3 and not char.resonance_blue():
                    self.followup = True
                    self.task.log_info(f'Tower guided: Zhezhi blue chain marker cleared; requests={self.blue_casts}')
                return
            if self.blue_seen and self.blue_casts >= 3:
                self.followup = True
            elif self.blue_seen:
                self.task.log_info(f'Tower guided: Zhezhi blue chain disappeared before three requests; restart, requests={self.blue_casts}')
                self.blue_seen = False
                self.blue_casts = 0
                self.heavy_requested = False
                self._basic(char, .7)
                return
            elif char.is_forte_full() or char.judge_forte() >= 3:
                if char.resonance_available():
                    # A single E requests the phantasms without accidentally
                    # repeating E through a newly available teleport stage.
                    self._guard(char)
                    char.send_resonance_key()
                    char.sleep(.35)
                    self._guard(char)
                    self.skill_requested = True
                    self._hold(char, .55)
                    self.heavy_requested = True
                    self.blue_seen = bool(char.resonance_blue())
                else:
                    # Full Forte with E on cooldown is not a reason to stop.
                    self._basic(char, .75)
                return
            else:
                self._basic(char, .9)
                return
        if not self.lib_count:
            self._lib(char)
        # Coordinated attacks are a core part of this profile; don't silently
        # claim an optimized Carlotta turn when Zhezhi's R was unavailable.
        self.ready = self.followup and self.lib_count > 0
        if not self.ready or self._con(char) != 1:
            self._basic(char, .65)
            self._skill(char)

    def _carlotta_step(self, char):
        if not self.forte_seen:
            if self._forte(char, char.is_mouse_forte_full):
                self.forte_seen = True
                self.task.log_info('Tower guided: Carlotta full Forte marker cleared')
            else:
                if not self._skill(char, 1.1):
                    self._basic(char, .75)
                return
        # Only the opening R needs the normal cinematic confirmation. Death
        # Knell and Fatal Finale accept R/basic attack without necessarily
        # hiding the party HUD. Do not require five more cinematic returns.
        if not self.lib_count:
            if self._lib(char):
                self.carlotta_burst_started = time.monotonic()
                self.task.log_info('Tower guided: Carlotta Twilight Tango entry observed')
            else:
                self._basic(char, .4)
            return
        if not self.carlotta_burst_finished:
            self._guard(char)
            if self.task.get_cd('liberation') >= 3 and not char.liberation_available():
                # Two fresh frames of multi-second R cooldown (not just a dark
                # icon during animation). This is end-of-mode evidence, not
                # verification that every shot hit or the Finisher landed.
                self.task.next_frame()
                self._guard(char)
                if self.task.get_cd('liberation') >= 3 and not char.liberation_available():
                    if not self.carlotta_burst_requests:
                        if not getattr(self, 'strict_order', False):
                            raise RotationIncomplete('Carlotta: Liberation ended before follow-up input')
                        self.recovery_handoff = True
                        self.task.log_info('Carlotta: cooldown confirmed, finishing inputs unverified; recover without replay')
                    self.carlotta_burst_finished = True
                    self.task.log_info(f'Tower guided: Carlotta Liberation cooldown confirmed; '
                                       f'follow-up requests={self.carlotta_burst_requests} (hits unverified)')
                    return
            if (self.carlotta_burst_requests >= 30 or
                    time.monotonic() - self.carlotta_burst_started >= 16):
                if getattr(self, 'strict_order', False):
                    self._basic(char, .55)
                    return
                raise RotationIncomplete('Carlotta: Liberation finishing cooldown not observed')
            # Avoid the generic click_liberation helper here: it can report
            # false even when a shot fires. The kit also accepts normal attack
            # while in Twilight Tango; use R whenever its icon is available.
            if char.liberation_available():
                self._guard(char)
                char.send_liberation_key()
                self.carlotta_burst_requests += 1
                char.sleep(.35, check_combat=False)
                self._guard(char)
                self.task.log_info(f'Tower guided: Carlotta burst R requested #{self.carlotta_burst_requests}')
            else:
                # An unavailable R without a confirmed cooldown is ambiguous.
                # Read more frames instead of sending an unrelated basic attack.
                char.sleep(.25, check_combat=False)
                self._guard(char)
            return
        if not self.followup:
            self._skill(char, 1.2)
            self.followup = bool(char.get_forte() >= 1 and char.has_cd('resonance'))
        self.ready = self.forte_seen and self.carlotta_burst_finished and self.followup
        if not self.ready or self._con(char) != 1:
            self._basic(char, .65)

    def _chisa_step(self, char):
        # Build the chainsaw/scissors sequence, then use the actual Forte
        # indicator before requesting the native enhanced-skill finisher.
        if not self.skill_requested:
            self._basic(char, 1.2)
            self.skill_requested = self._skill(char)
            return
        if not self.followup:
            self._basic(char, 1.4)
            self.followup = True
        if not self.lib_count:
            self._lib(char)
        if char.is_forte_full():
            self._guard(char)
            requested = char.perform_forte()
            self._guard(char)
            self.forte_seen = bool(requested and not char.is_forte_full()) or self.forte_seen
            self.task.log_info(f'Tower guided: Chisa enhanced Forte marker cleared={self.forte_seen}')
        if not self.forte_seen:
            if not self._skill(char):
                self._basic(char, 1.0)
        self.ready = bool(self.forte_seen and self.lib_count)
        if self._con(char) != 1:
            self._basic(char, .7)

    def _xuanling_step(self, char):
        # Guide's non-quickswap loop: Azure chain -> stance switch ->
        # Feather heavy/follow-up chain -> R -> return stance -> heavy.
        # Current recognizer lacks a stance/Plume template: each marker is
        # an input milestone only, and full Concerto still gates handoff.
        if not self.echo_requested:
            self.echo_requested = bool(char.click_echo(time_out=0))
        if self.xuanling_stance_steps == 0:
            self._basic(char, 1.65)
            if self._skill(char, .8):
                self.xuanling_stance_steps = 1
            return
        if self.xuanling_heavy_steps == 0:
            self._hold(char, 1.1)
            self._basic(char, 1.8)
            self.xuanling_heavy_steps = 1
            return
        if not self.lib_count:
            if not self._lib(char):
                self._basic(char, .9)
            return
        if self.xuanling_stance_steps == 1:
            if self._skill(char, .8):
                self.xuanling_stance_steps = 2
            else:
                self._basic(char, .9)
            return
        if self.xuanling_heavy_steps == 1:
            self._hold(char, 1.25)
            self.xuanling_heavy_steps = 2
            self.task.log_info('Tower guided: Xuanling two stance/Heavy sequences requested (Plumes unverified)')
        self.ready = True
        if self._con(char) != 1:
            self._basic(char, .7)

    def _rover_step(self, char):
        # First active Concerto read identifies the elemental ring.
        self._con(char)
        if getattr(char, 'display_name', None) != 'Rover: Aero':
            raise RotationIncomplete('Aero Rover elemental form not verified')
        if not self.lib_count:
            self._lib(char)
        if char.is_forte_full():
            self._guard(char)
            char.send_resonance_key()
            char.sleep(.7)
            self._guard(char)
            self.rover_forte_seen = self.rover_forte_seen or not char.is_forte_full()
            self.task.log_info(f'Tower guided: Aero Rover Forte consumed={self.rover_forte_seen}')
            self._basic(char, .9)
        elif not self._skill(char):
            self._basic(char, 1.0)
        else:
            self.skill_requested = True
            self._basic(char, 1.3)
        self.ready = bool(self.rover_forte_seen and self.lib_count)

    def _cartethyia_step(self, char):
        self._guard(char)
        small = bool(char.is_small())
        if self.cart_final_requested and small:
            self.cart_final_seen = True
            self.ready = True
            if self._con(char) != 1:
                self._skill(char)
                self._basic(char, .8)
            return
        if small:
            buffs = char.get_sword_buffs()
            if not buffs.get('sword2'):
                self._basic(char, 1.2)
            elif not buffs.get('sword3'):
                if not self._skill(char):
                    self._basic(char, .7)
            elif not buffs.get('sword1'):
                self._hold(char, .9)
            else:
                # Collect all three sword shadows before entering Fleurdelys.
                char.try_mid_air_attack()
                self._guard(char)
                self._lib(char)
            return
        self.cart_transformed = True
        if char.is_lib_big_available():
            if self._lib(char):
                self.cart_final_requested = True
            return
        # Alternate short attack chains with single skill requests; do not
        # switch away during the transformed damage phase.
        self._basic(char, 1.2)
        self._guard(char)
        if char.resonance_available():
            char.send_resonance_key()
            char.sleep(.55)
            self._guard(char)

    def _actions(self):
        return {'Sanhua': self._sanhua_step, 'Lingyang': self._lingyang_step,
                'Mornye': self._mornye_step, 'Zhezhi': self._zhezhi_step,
                'Carlotta': self._carlotta_step, 'ShoreKeeper': self._shorekeeper_support_step,
                'Verina': self._verina_support_step, 'Baizhi': self._baizhi_support_step,
                'Douling': self._buling_support_step,
                'Chisa': self._chisa_step, 'YangYangSp': self._xuanling_step,
                'Rover': self._rover_step, 'Cartethyia': self._cartethyia_step}

    def _progress_marker(self):
        return (self.lib_count, self.skill_requested, self.heavy_requested,
                self.forte_seen, self.followup, self.blue_seen,
                self.lion_steps, self.support_built, self.support_forte_attempted,
                self.carlotta_burst_requests, self.carlotta_burst_finished,
                self.cart_transformed, self.cart_final_requested, self.cart_final_seen,
                self.xuanling_stance_steps, self.xuanling_heavy_steps, self.rover_forte_seen,
                len(self.buling_pairs))

    def _protected_burst(self, char):
        if char.name == 'Douling':
            return bool(self.buling_pairs and not self.lib_count
                        and time.monotonic() - self.started < 24)
        if char.name == 'Carlotta':
            return bool(self.lib_count and not self.carlotta_burst_finished
                        and self.carlotta_burst_started is not None
                        and time.monotonic() - self.carlotta_burst_started < 16)
        if char.name == 'Cartethyia':
            return self.cart_transformed and not self.cart_final_seen and not char.is_small()
        if char.name == 'Lingyang':
            return self.lion_started is not None and time.monotonic() - self.lion_started < self.lion_duration
        return False

    def recover(self, char):
        """Retry the current field's observed progress, never replay the opener.

        An exhausted combo can hand off in the intended order only if full
        Concerto is observed and no known active burst would be interrupted.
        This is explicitly degraded, not evidence of an optimized rotation.
        """
        self._guard(char)
        if self.actor is not char or self.opener_pending:
            return False
        action = self._actions().get(char.name)
        if action is None:
            return False
        self.task.log_info(f'Tower recovery: resume {char.name}, progress={self._progress_marker()}')
        if self.task.config.get('Auto Target', True):
            self.task.target_enemy(time_out=1)
            self._guard(char)
        for step in range(self.RECOVERY_STEPS):
            con = self._con(char)
            if self.ready and con == 1:
                char.switch_next_char()
                return True
            protected = self._protected_burst(char)
            if step >= 4 and con == 1 and not protected:
                self.recovery_handoff = self.ready = True
                self.task.log_info(f'Tower recovery: {char.name} full Concerto; '
                                   'degraded handoff, finishing move unverified')
                char.switch_next_char()
                return True
            try:
                action(char)
            except RotationIncomplete:
                # E.g. the burst deadline already elapsed. Revalidate
                # before any recovery attack, never ignore the HUD guard.
                self._guard(char)
                if self._protected_burst(char):
                    return False
                self._basic(char, .7)
            self.task.log_info(f'Tower recovery: {char.name} step={step+1}, '
                               f'concerto={con:.0%}, progress={self._progress_marker()}')
        return False

    def perform(self, char):
        if self.current_order() != self.order:
            raise RotationIncomplete('guided rotation: team changed')
        self._start_field(char)
        if self.opener_pending:
            self._carlotta_setup(char)
            return
        actions = self._actions()
        if char.name not in actions:
            raise RotationIncomplete('guided rotation: unexpected character')
        best = -1
        stalls = 0
        previous = None
        for step in range(self.MAX_STEPS):
            self._guard(char)
            con = self._con(char)
            if self.ready and con == 1:
                char.switch_next_char()
                return
            marker = self._progress_marker()
            if con >= best + .02 or marker != previous:
                best = max(best, con)
                stalls = 0
            else:
                stalls += 1
            previous = marker
            if stalls >= self.MAX_STALLED_STEPS or time.monotonic() - self.started >= self.MAX_FIELD_SECONDS:
                break
            self.task.log_info(f'Tower guided: {char.name} step={step+1}, concerto={con:.0%}, '
                               f'R={self.lib_count}, Forte={self.forte_seen}, finishing={self.followup}, ready={self.ready}')
            actions[char.name](char)
        raise RotationIncomplete(f'{char.name}: guided rotation stalled or time limit; no premature swap')

    def prepare_handoff(self, char):
        if self.actor is not char or not self.ready or self._con(char) != 1:
            raise RotationIncomplete(f'{char.name}: guided finishing/Concerto gate failed')
        if not self.echo_requested:
            self.echo_requested = bool(char.click_echo(time_out=0))
            self.task.log_info(f'Tower guided: {char.name} Echo input={self.echo_requested}')
        if self._con(char) != 1:
            raise RotationIncomplete(f'{char.name}: full Concerto lost before handoff')
        if self.next_target(char, True) is char:
            raise RotationIncomplete('guided rotation: handoff target not verified')
        if char.name in UNIVERSAL_SUPPORTS:
            self.task.log_info(f'Tower guided: {char.name} support handoff, skill_requested={self.skill_requested}, '
                               f'liberation_cast={bool(self.lib_count)}, forte_attempted={self.support_forte_attempted} '
                               '(healing/buff application not visually verified)')
        self.task.log_info(f'Tower guided: {char.name} confirmed full Concerto; next={self.next_target(char, True).name}')



