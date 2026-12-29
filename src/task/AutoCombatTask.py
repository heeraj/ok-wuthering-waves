import time

from ok import TriggerTask, Logger, TaskDisabledException
from src.char.CharFactory import char_names
from src.scene.WWScene import WWScene
from src.task.BaseCombatTask import BaseCombatTask, NotInCombatException, CharDeadException
from src.task.task_icons import task_icon
from src.task.adaptive_combat import (SCOPE_SETTING, SCOPE_OPTIONS, SCOPE_OFF, SCOPE_ENDGAME, FARM_SETTING, StageContinuity)
from src.task.toa_team_rotation import RotationIncomplete
from src.task.matrix_presets import MATRIX_SETTING, MATRIX_OFF, MATRIX_OPTIONS
from src.task.toa_echo_policy import HERON_SETTING, HERON_OFF, HERON_OPTIONS, HERON_DESCRIPTION

logger = Logger.get_logger(__name__)


class AutoCombatTask(BaseCombatTask, TriggerTask):
    owns_switch_healer_config = True
    _reset_combat_on_run = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.default_config = {'_enabled': True}
        self.trigger_interval = 0.1
        self.name = "⚔️ Auto Combat"
        self.icon = task_icon('combat')
        self.description = "Enable auto combat in Abyss, Game World, bosses and entered combat stages"
        self.last_is_click = False
        self.default_config.update({
            'Auto Target': True,
            'Use Liberation': True,
            'Check Levitator': True,
            'Switch to Healer before and after Combat': True,
            SCOPE_SETTING: SCOPE_OFF,
            MATRIX_SETTING: MATRIX_OFF,
            FARM_SETTING: False,
            HERON_SETTING: HERON_OFF,
        })
        self.config_description = {
            'Auto Target': 'Turn off to enable auto combat only when manually target enemy using middle click',
            'Use Liberation': 'Do not use Liberation in Open World to Save Time',
            'Check Levitator': 'Toggle the levitator and verify if the character is floating',
            'Switch to Healer before and after Combat': 'Better Chance to Keep Character Alive (no forced healer opener in adaptive combat)',
            SCOPE_SETTING: 'Off: original combat. Bosses and instances: full rotations for recognized bosses/non-world combat; ordinary world enemies stay fast. All combat: use the equipped team in any detected fight. Endgame challenge (manual entry): select before Tower of Adversity, Whimpering Wastes, Endstate Matrix, Tactical Hologram or Fantasies of the Thousand Gateways; adaptive keeps planned full-Concerto handoffs with same-field recovery and a bounded read-only wait between waves/rooms even without a timer. Return to Bosses and instances or Off afterward. Full rotations enable Liberation during that fight. Applies on next combat entry.',
            MATRIX_SETTING: 'For Endstate Matrix only: select Endgame challenge (manual entry) above. Each preset shows recommended boss | circuit | team. Equip your team and choose the circuit manually. Auto-match uses the actual recognized roster; a mismatched choice never forces a different character. Detailed hint appears in Info/Log on combat entry. Off restores normal adaptive matching for other modes. Recommendations are for Phase I (Dec 29, 2026); verify Vigor, equipment, and Resonance Mode in game.',
            HERON_SETTING: HERON_DESCRIPTION,
            FARM_SETTING: 'Also apply the selected adaptive scope to on-demand tasks using the shared combat_once engine; off by default. Manual-entry endgame scope is Auto Combat only. Does not change Tower task settings or stage navigation.',
        }
        self.config_type[SCOPE_SETTING] = {'type': 'drop_down', 'options': list(SCOPE_OPTIONS)}
        self.config_type[MATRIX_SETTING] = {'type': 'drop_down', 'options': list(MATRIX_OPTIONS)}
        self.config_type[HERON_SETTING] = {'type': 'drop_down', 'options': list(HERON_OPTIONS)}
        self._adaptive_suspended = False
        self._adaptive_stage = None
        self._adaptive_suspended_at = 0
        self.op_index = 0
        self.char_features_warmed_up = False

    def validate_config(self, key, value):
        if key == HERON_SETTING and value not in HERON_OPTIONS:
            return self.tr("Select valid Heron main Echo slots.")
        if key == SCOPE_SETTING and value not in SCOPE_OPTIONS:
            return self.tr('Select a valid Adaptive Team Rotation scope.')
        if key == MATRIX_SETTING and value not in MATRIX_OPTIONS:
            return self.tr('Select a valid Endstate Matrix preset.')
        if key == FARM_SETTING and type(value) is not bool:
            return self.tr('Select on or off for adaptive on-demand combat.')
        return super().validate_config(key, value)

    def disable(self):
        # The UI thread only invalidates state; the executor performs the reset.
        self._reset_combat_on_run = True
        super().disable()

    def reset_auto_combat(self, reason):
        self._reset_combat_on_run = False
        self._adaptive_suspended = False
        self._adaptive_stage = None
        self._finish_shared_rotation()
        self.reset_to_false(reason)
        self.chars = [None, None, None]
        self.freeze_durations = []

    def warm_up_char_features(self):
        if self.char_features_warmed_up:
            return
        try:
            for char_name in char_names:
                self.get_feature_by_name(char_name)
        except Exception as e:
            logger.warning(f'warm_up_char_features failed: {e}')
            return
        self.char_features_warmed_up = True
        logger.info(f'warm_up_char_features loaded {len(char_names)} character templates')

    def run(self):
        if self._reset_combat_on_run:
            self.reset_auto_combat('auto combat restarted')
        try:
            return self.run_auto_combat()
        except TaskDisabledException:
            self.reset_auto_combat('auto combat disabled')
            raise

    def _read_only_enemy_evidence(self):
        # has_target can perform an Esc recovery in generic mode; disable
        # that side effect during a read-only stage/suspension poll.
        previous = self.esc_count
        self.esc_count = 1
        try:
            return bool(self.has_target() or (self.config.get('Auto Target', True)
                                               and self.check_health_bar()))
        finally:
            self.esc_count = previous

    def _poll_adaptive_suspension(self):
        # Do not attack, retarget or switch during a failed safety gate.
        # Explicit Off/disable returns the next encounter to normal combat.
        self.next_frame()
        if self.config.get(SCOPE_SETTING, SCOPE_OFF) == SCOPE_OFF:
            self.reset_auto_combat('adaptive disabled during manual pause')
            return
        if self.in_team()[0] and self._read_only_enemy_evidence():
            self._adaptive_suspended_at = time.monotonic()
        elif time.monotonic() - self._adaptive_suspended_at >= StageContinuity.TIMER_GRACE:
            self.combat_end()
            self.reset_auto_combat('adaptive pause: enemy evidence cleared')

    def _wait_timed_stage(self, stage):
        if stage is None:
            return False
        stage.begin_gap()
        stage.sample(self, force=True)
        if not stage.can_wait_for_enemy():
            return False
        self.log_info('Adaptive combat: waiting read-only for the next wave/room.')
        while stage.can_wait_for_enemy():
            previous = self.skip_combat_check
            self.skip_combat_check = True
            try:
                self.sleep(.15)
            finally:
                self.skip_combat_check = previous
            self.next_frame()
            if self.find_one('revive_confirm_hcenter_vcenter', threshold=.8):
                stage.ended = True
                return False
            stage.sample(self)
            if not stage.can_wait_for_enemy():
                return False
            if self.in_team()[0] and self._read_only_enemy_evidence():
                self.log_info('Adaptive combat: next enemy detected; rechecking equipped team.')
                return True
        return False

    def run_auto_combat(self):
        self.warm_up_char_features()
        ret = False
        if self._adaptive_suspended:
            self._poll_adaptive_suspension()
            return False
        if not self.scene.in_team(self.in_team_and_world):
            self.reset_auto_combat('not in team and world')
            return ret
        self.use_liberation = self.config.get('Use Liberation')
        if not self.use_liberation and not self.in_world():  # 仅大世界生效
            self.use_liberation = True
        scope = self.config.get(SCOPE_SETTING, SCOPE_OFF)
        stage = StageContinuity(manual_entry=scope == SCOPE_ENDGAME) if scope in SCOPE_OPTIONS[1:] else None
        self._adaptive_stage = stage
        combat_start = time.time()
        first_field = True
        interrupted_session = None
        interrupted_at = None
        try:
            while True:
                if stage is not None and stage.ended:
                    self.reset_to_false('adaptive combat: stage timer expired')
                    break
                if not self.in_combat():
                    self._finish_shared_rotation()
                    if ret and self._wait_timed_stage(stage):
                        first_field = True
                        continue
                    break
                ret = True
                if stage is not None:
                    stage.clear_gap()
                try:
                    if first_field:
                        if stage is not None:
                            stage.sample(self, force=True)
                            if stage.ended:
                                self.reset_to_false('adaptive combat: stage timer expired')
                                break
                        armed = self._begin_shared_rotation(self.config)
                        if scope != SCOPE_OFF and not self._in_combat:
                            break
                        if not armed:
                            self.log_info(f'Original Auto Combat selected (adaptive scope={scope}).')
                            self.switch_healer()
                        if interrupted_session is not None:
                            session = self._shared_rotation_session
                            if armed and session is not None and time.monotonic() - interrupted_at <= 5:
                                session.resume_interrupted_field(interrupted_session)
                            interrupted_session = None
                            interrupted_at = None
                        first_field = False
                    self._perform_combat_field()
                except CharDeadException:
                    self.log_error(self.tr('Characters dead'), notify=True)
                    break
                except NotInCombatException as e:
                    logger.info(f'auto_combat_task_out_of_combat {int(time.time() - combat_start)} {e}')
                    if scope == SCOPE_ENDGAME and not self.in_team()[0]:
                        interrupted_session = self._shared_rotation_session
                        interrupted_at = time.monotonic()
                    self._finish_shared_rotation()
                    if self._wait_timed_stage(stage):
                        first_field = True
                        continue
                    break
                except RotationIncomplete as e:
                    if stage is not None and stage.ended:
                        self.reset_to_false('adaptive combat: stage timer expired')
                        break
                    visible, index, _ = self.in_team()
                    if not self._in_combat or (stage is not None and stage.can_bridge_active_field() and not visible):
                        # Wave transitions may temporarily hide controls and
                        # reset target state. Do not mark the stage finished
                        # or act until its next enemy is established.
                        # A short loss of the party HUD during a burst is
                        # not necessarily a different room. Preserve the
                        # checkpoint only if the next verified actor matches.
                        if scope == SCOPE_ENDGAME:
                            interrupted_session = self._shared_rotation_session
                            interrupted_at = time.monotonic()
                        self._finish_shared_rotation()
                        self.reset_to_false('adaptive combat: checking for next wave')
                        if self._wait_timed_stage(stage):
                            first_field = True
                            continue
                        break
                    current = self.get_current_char()
                    session = self._shared_rotation_session
                    if (stage is not None and stage.can_bridge_active_field() and visible and current is not None
                            and current.index != index and session is not None and session.same_party()):
                        # Phrolova's Maestro effects can corrupt one portrait;
                        # keep the known trio when a manual slot change is
                        # verified inside the same ongoing stage.
                        if session.adopt_maestro_manual_slot(current, index):
                            continue
                        # Other manual switches retain existing re-identification.
                        self._finish_shared_rotation()
                        if self.load_chars():
                            first_field = True
                            continue
                    self._adaptive_suspended = True
                    self._adaptive_suspended_at = time.monotonic()
                    self.log_info(f'Adaptive combat paused for manual control: {e}', notify=True)
                    break
        finally:
            self._finish_shared_rotation()
            self._adaptive_stage = None
        if ret and not self._adaptive_suspended:
            self.combat_end()
            # A confirmed timed stage may be showing its results/reward UI;
            # do not issue the normal post-fight party swap there.
            if stage is None or (stage.first_seen is None and not stage.manual_entry):
                self.switch_healer()
        return ret

    def realm_perform(self):
        if not self.last_is_click:
            if self.op_index % 10 == 0:
                self.send_key_and_wait_animation('4', self.in_illusive_realm, enter_animation_wait=0.2)
            else:
                self.click()
        else:
            if self.available('liberation'):
                self.send_key_and_wait_animation(self.get_liberation_key(), self.in_illusive_realm)
            elif self.available('echo'):
                self.send_key(self.get_echo_key())
            elif self.available('resonance'):
                self.send_key(self.get_resonance_key())
            elif self.is_con_full() and self.in_team()[0]:
                self.send_key_and_wait_animation('2', self.in_illusive_realm)
        self.last_is_click = not self.last_is_click
        self.op_index += 1
        self.sleep(0.02)


from ok import run_task
from config import config

if __name__ == "__main__":
    run_task(config, task=AutoCombatTask, debug=True)
