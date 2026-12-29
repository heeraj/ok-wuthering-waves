"""Account-specific Endstate Matrix recommendations, Phase I (2026-12-29).

Hints are advisory, not boss detection or automatic circuit selection. Match
live roster identities before applying a fixed rotation order. Vigor and
equipment are managed in the game's lineup screen, not inferred from HUD.
"""
from dataclasses import dataclass

from src.task.toa_character_profiles import plan_party

MATRIX_SETTING = 'Endstate Matrix preset'
MATRIX_OFF = 'Off - standard adaptive matching'
MATRIX_AUTO = 'Auto-match Matrix presets'
GENERAL = 'General Enhancement'
NEGATIVE = 'Enhancement: Negative Status'
BASIC = 'Basic DMG Enhancement'
TUNE = 'Enhancement: Tune Break'
SHORT = {GENERAL: 'General', NEGATIVE: 'Negative Status', BASIC: 'Basic DMG', TUNE: 'Tune Break'}
NAMES = {'Douling': 'Buling', 'ShoreKeeper': 'Shorekeeper', 'Linnai': 'Lynae',
         'YangYangSp': 'Xuanling', 'Rover': 'Aero Rover'}
EXTRA_VIGOR = frozenset(('Rebecca', 'Mornye', 'ShoreKeeper', 'Douling', 'Baizhi', 'Verina'))


@dataclass(frozen=True)
class MatrixPreset:
    key: str
    order: tuple[str, str, str]
    circuit: str
    boss: str
    note: str
    alternate: bool = False

    @property
    def label(self):
        # Put the boss and circuit first: visible even in a narrow dropdown.
        display_order = self.order if self.key == 'phrolova' else tuple(reversed(self.order))
        team = '/'.join(NAMES.get(n, n) for n in display_order)
        return f'{self.boss} | {SHORT[self.circuit]} | {team}' + (' (alt)' if self.alternate else '')

    def matches(self, chars):
        if len(chars) != 3 or {c.name for c in chars} != set(self.order):
            return False
        return ('Rover' not in self.order or any(c.name == 'Rover' and
                getattr(c, 'display_name', None) == 'Rover: Aero' for c in chars))


PRESETS = (
    MatrixPreset('carlotta', ('Douling', 'Zhezhi', 'Carlotta'), GENERAL, 'Heron',
                 'Heal and build full Concerto on Buling; finish Zhezhi\'s teleport chain and coordinated attacks; Carlotta completes enhanced Heavy and all Liberation shots. Also Feilian/Mimic.'),
    MatrixPreset('aemeath', ('Mornye', 'Linnai', 'Aemeath'), TUNE, 'Hyvatia',
                 'Equip Tune Rupture mode manually. Mornye inversion Heavy and field; Lynae enhanced sequence and Tune Rupture setup; Aemeath complete enhanced burst. Use Tune Break when available; avoid Spectro-heavy alternatives.'),
    MatrixPreset('augusta', ('ShoreKeeper', 'Iuno', 'Augusta'), BASIC, 'Feilian',
                 'Shield gains trigger short circuit windows. Late Shorekeeper field; Iuno finish lunar sequence then pass Heavy buff directly to Augusta, complete enhanced chain and second Liberation. Also Heron/Mimic; avoid Suhsin.'),
    MatrixPreset('xuanling', ('Chisa', 'Rebecca', 'YangYangSp'), NEGATIVE, 'Suhsin',
                 'Chisa applies Havoc Bane and builds Forte; Rebecca uses Fervor finisher and Liberation, passes Heavy buff directly to Xuanling; finish both Feather and Azure attacks. No Unison bonus assumed; avoid Heron.'),
    MatrixPreset('phrolova', ('Phrolova', 'Roccia', 'Cantarella'), BASIC, 'Mimic',
                 'Phrolova: six Notes, Forte, R then immediately swap to Roccia. Complete Roccia aerial bounces and use Nightmare Heron Q during Maestro, not reserved for Outro. Cantarella: Mirage, Echo skills and Perception Drain, then Outro to Phrolova. Avoid Impermanence Heron boss (Havoc resistance).'),
    MatrixPreset('galbrena', ('Mornye', 'Rebecca', 'Galbrena'), BASIC, 'Heron',
                 'Mornye inversion, Rebecca full Outro into Galbrena; complete demon-state burst and Echo-related attacks. Use distinct Echoes. Also Suhsin/Mimic, though Rebecca faces Electro resistance at Suhsin.'),
    MatrixPreset('cartethyia', ('Baizhi', 'Rover', 'Cartethyia'), NEGATIVE, 'Hyvatia',
                 'Aero Rover only; set up Erosion and raise its limit before Cartethyia, finish transformed burst and final Liberation. Also Heron/Suhsin. Avoid Feilian.'),
    MatrixPreset('jinhsi', ('Douling', 'Yinlin', 'Jinhsi'), GENERAL, 'Feilian',
                 'Heal and build Buling Outro, establish Yinlin coordinated mark, gather Incandescence and finish Jinhsi enhanced skill. Yinlin is a stack enabler, not an ideal direct Outro buffer. Avoid Hyvatia.'),
    MatrixPreset('camellya', ('Verina', 'Sanhua', 'Camellya'), GENERAL, 'Suhsin',
                 'Verina heal and coordinated attacks; Sanhua detonate ice with timed Heavy; Camellya complete budding and enhanced Basic chain without early swap. Also Feilian/Mimic; avoid Heron.'),
    MatrixPreset('hiyuki', ('ShoreKeeper', 'Changli', 'Hiyuki'), NEGATIVE, 'Heron',
                 'Backup lineup: late Shorekeeper field, Changli finish own quick damage/Outro, Hiyuki maintain Chafe and finish enhanced burst. Less synergy without Chisa; use alternate if Hiyuki is better built.'),
    MatrixPreset('jiyan', ('Baizhi', 'Mortefi', 'Jiyan'), GENERAL, 'Suhsin',
                 'Baizhi heal, Mortefi Liberation and full Outro, Jiyan enter Qingloong mode and finish Heavy chain. Also Heron/Hyvatia/Mimic; avoid Feilian.'),
    MatrixPreset('zani', ('Verina', 'Phoebe', 'Zani'), NEGATIVE, 'Feilian',
                 'Verina heal and buff, Phoebe Confession mode builds Frazzle, Zani spends Blaze and finishes Nightfall burst. Also Heron/Suhsin; avoid Hyvatia.'),
    # Mutually exclusive substitutions, not extra Vigor allocations.
    MatrixPreset('xuanling_sk', ('ShoreKeeper', 'Rebecca', 'YangYangSp'), NEGATIVE, 'Suhsin',
                 'Alternative to Xuanling/Chisa: preserves Rebecca Heavy Outro but gives up Chisa Bane synergy; frees Chisa for Hiyuki or Fusion Burst. Avoid Heron.', True),
    MatrixPreset('hiyuki_chisa', ('Chisa', 'Changli', 'Hiyuki'), NEGATIVE, 'Heron',
                 'Replace Hiyuki/Shorekeeper and Xuanling/Chisa with this and Xuanling/Shorekeeper. Chisa supports negative status; finish Hiyuki\'s burst. Avoid overlapping Chisa teams.', True),
    MatrixPreset('aemeath_fusion', ('Chisa', 'Denia', 'Aemeath'), NEGATIVE, 'Suhsin',
                 'Alternative to Aemeath Tune Rupture: select Fusion Burst mode manually. Chisa status setup, Denia Fusion Burst application, Aemeath enhanced burst. Especially for later Suhsin/Mimic. Uses Chisa instead of another team.', True),
)
MATRIX_OPTIONS = (MATRIX_OFF, MATRIX_AUTO, *(p.label for p in PRESETS))


def resolve_matrix_preset(choice, chars):
    """Return exact match and advisory warning (never equip/switch a roster).

    A stale named selection may match a different actual team; if not, use
    the ordinary adaptive planner. Unknown or low-confidence identities
    are still rejected by the adaptive session's existing party gate.
    """
    if choice == MATRIX_OFF or choice not in MATRIX_OPTIONS:
        return None, None
    if plan_party(chars) is None:
        return None, None
    found = next((p for p in PRESETS if p.matches(chars)), None)
    if found and (choice == MATRIX_AUTO or choice == found.label):
        return found, None
    if choice == MATRIX_AUTO:
        return None, 'No Matrix preset matches equipped team; using standard adaptive matching.'
    if found:
        return found, f'Selected Matrix preset does not match equipped team; using {found.label}.'
    return None, 'Selected Matrix preset does not match equipped team; using standard adaptive matching.'
