"""Data-driven Tower party planning over the existing character factory.

The catalog records factory defaults and a small, guide-backed affinity set.
It does not prescribe weapon/Sequence ownership, damage numbers or exact
buff uptime. A character's live configured role takes precedence.
"""
from dataclasses import dataclass
from itertools import permutations
from math import isfinite

UNIVERSAL_PROFILE = 'Universal character rotation'
PHROLOVA_TRIO = ('Phrolova', 'Roccia', 'Cantarella')


def phrolova_maestro_active(char):
    """Conservative phase evidence from a completed R and no subsequent entry."""
    if char is None or char.name != 'Phrolova':
        return False
    combat_start = getattr(getattr(char, 'task', None), 'combat_start', 0)
    if not isinstance(combat_start, (int, float)):
        combat_start = 0
    return (char.last_liberation > 0
            and char.last_liberation >= max(char.last_switch_in_time, combat_start)
            and char.time_elapsed_accounting_for_freeze(char.last_liberation) < 24)


HEALER = 'Healer'
SUB = 'SubDps'
MAIN = 'MainDps'
ROLES = (HEALER, SUB, MAIN)
ROLE_RANK = {name: i for i, name in enumerate(ROLES)}

# Mirrors CharFactory's registered classes, not UI aliases. The integration
# test compares the keys to the real factory, so new releases can be added
# with one catalog row; an unknown/base portrait never passes this gate.
# name: (default configured role, factory element, factory buff seconds)
FACTORY_DEFAULTS = {
    'Anna': (SUB, 'fire', 16),
    'Aalto': (SUB, 'wind', 14),
    'Yangyang': (SUB, 'wind', 14),
    'YangYangSp': (MAIN, 'havoc', 14),
    'Yinlin': (SUB, 'electric', 14),
    'Verina': (HEALER, 'spectro', 28),
    'ShoreKeeper': (HEALER, 'spectro', 28),
    'Suisui': (HEALER, None, 28),
    'Taoqi': (HEALER, 'havoc', 28),
    'Rover': (MAIN, None, 14),
    'Encore': (MAIN, 'fire', 14),
    'Jianxin': (HEALER, 'wind', 28),
    'Sanhua': (SUB, 'ice', 14),
    'Jinhsi': (MAIN, 'spectro', 14),
    'Yuanwu': (SUB, 'electric', 14),
    'Changli': (MAIN, 'fire', 14),
    'Chixia': (MAIN, 'fire', 14),
    'Danjin': (SUB, 'havoc', 14),
    'Baizhi': (HEALER, 'ice', 28),
    'Calcharo': (MAIN, 'electric', 14),
    'Jiyan': (MAIN, 'wind', 14),
    'Lingyang': (MAIN, 'ice', 14),
    'Mortefi': (SUB, 'fire', 14),
    'Zhezhi': (SUB, 'ice', 14),
    'Xiangliyao': (MAIN, 'electric', 14),
    'Camellya': (MAIN, 'havoc', 14),
    'Youhu': (HEALER, 'ice', 28),
    'Carlotta': (MAIN, 'ice', 14),
    'Roccia': (SUB, 'havoc', 14),
    'Phoebe': (SUB, 'spectro', 14),
    'Brant': (HEALER, 'fire', 28),
    'Cantarella': (HEALER, 'havoc', 28),
    'Zani': (MAIN, 'spectro', 14),
    'Ciaccona': (SUB, 'wind', 14),
    'Cartethyia': (MAIN, 'wind', 14),
    'Lupa': (SUB, 'fire', 14),
    'Phrolova': (MAIN, 'havoc', 14),
    'Augusta': (MAIN, 'electric', 14),
    'Iuno': (SUB, 'wind', 14),
    'Galbrena': (MAIN, 'fire', 14),
    'Qiuyuan': (SUB, 'wind', 14),
    'Chisa': (HEALER, 'havoc', 20),
    'Denia': (SUB, 'fire', 14),
    'Douling': (HEALER, 'electric', 28),
    'Linnai': (SUB, 'spectro', 14),
    'Mornye': (HEALER, 'fire', 28),
    'Aemeath': (MAIN, 'fire', 14),
    'Xigelika': (MAIN, 'wind', 14),
    'Luhesi': (MAIN, 'spectro', 14),
    'Hiyuki': (MAIN, 'ice', 14),
    'Lucilla': (SUB, 'ice', 14),
    'Lucy': (MAIN, 'spectro', 14),
    'Lumi': (SUB, 'electric', 14),
    'Rebecca': (SUB, 'electric', 14),
    'Qingxiao': (MAIN, 'wind', 14),
    'JingRan': (MAIN, 'fire', 14),
    'Hsin': (MAIN, 'electric', 14),
    'Suoming': (SUB, 'electric', 8),
    'Lily': (HEALER, 'spectro', 30),
}

# These tags represent damage classes, not weapon types or total damage.
# Only curated matches are scored. Unlisted means unknown, not incompatible.
# References: Prydwen's individual skill/rotation/synergy pages for Sanhua,
# Mortefi, Iuno, Zhezhi, Yinlin, Roccia, Carlotta, Xiangli Yao and Cantarella.
DAMAGE_TAGS = {
    'Lingyang': ('basic',),
    'Encore': ('basic',),
    'Camellya': ('basic',),
    'Luhesi': ('basic',),
    'Suoming': ('basic',),
    'Jiyan': ('heavy',),
    'Augusta': ('heavy',),
    'Galbrena': ('heavy',),
    'Carlotta': ('skill',),
    'Jinhsi': ('skill',),
    'Xiangliyao': ('liberation',),
    'Iuno': ('liberation',),
    'Phrolova': ('skill',),
    'Changli': ('skill',),
}

# Direct, next-character-only Outro affinities. Element keys match factory
# Elements names; do not guess Rover's off-field element or a new kit.
OUTRO_TAGS = {
    'Sanhua': ('basic',),
    'Mortefi': ('heavy',),
    'Iuno': ('heavy',),
    'Zhezhi': ('ice', 'skill'),
    'Yinlin': ('electric', 'liberation'),
    'Roccia': ('havoc', 'basic'),
    'Cantarella': ('havoc', 'skill'),
    'Brant': ('fire', 'skill'),
    'Changli': ('fire', 'liberation'),
    'Lupa': ('fire',),
}
# Guide-backed or direct damage-category matches outrank a partial tag match.
PREFERRED_TARGETS = {
    'Sanhua': ('Lingyang', 'Encore', 'Camellya', 'Luhesi', 'Suoming'),
    'Mortefi': ('Jiyan', 'Augusta', 'Galbrena'),
    'Iuno': ('Augusta', 'Jiyan', 'Galbrena'),
    'Zhezhi': ('Carlotta', 'Jinhsi'),
    'Yinlin': ('Xiangliyao',),
    'Roccia': ('Camellya',),
    'Cantarella': ('Phrolova',),
    'Brant': ('Changli',),
    'Lupa': ('Brant', 'Changli', 'Aemeath', 'Galbrena'),
    'Ciaccona': ('Cartethyia',),
    'Phoebe': ('Zani',),
    'Linnai': ('Aemeath',),
    'Denia': ('Aemeath',),
    'Anna': ('Aemeath',),
}
# Known team-wide buffs deserve an early turn. This is deliberately not
# inferred for every factory healer (e.g. Cantarella has a targeted Outro).
TEAM_BUFFERS = frozenset(('ShoreKeeper', 'Verina', 'Baizhi', 'Douling'))
GUIDED_ACTORS = frozenset(('ShoreKeeper', 'Verina', 'Baizhi', 'Mornye', 'Lingyang', 'Douling'))
HYBRID_ACTORS = frozenset(('Sanhua', 'Zhezhi', 'Carlotta', 'Cartethyia', 'Chisa', 'YangYangSp'))


@dataclass(frozen=True)
class CharacterProfile:
    name: str
    role: str
    slot: int
    element: str | None
    buff_seconds: float
    routine: str
    damage_tags: tuple[str, ...] = ()
    outro_tags: tuple[str, ...] = ()
    preferred_targets: tuple[str, ...] = ()
    team_buff: bool = False


@dataclass(frozen=True)
class PartyPlan:
    order: tuple[str, ...]
    profiles: tuple[CharacterProfile, ...]  # slot order
    signature: tuple[tuple[int, str, str], ...]

    @property
    def opener(self):
        return self.order[0]


def character_profile(char):
    name = getattr(char, 'name', None)
    if not isinstance(name, str) or name not in FACTORY_DEFAULTS:
        return None
    slot = getattr(char, 'index', None)
    if type(slot) is not int or slot not in (0, 1, 2):
        return None
    role, element, default_buff = FACTORY_DEFAULTS[name]
    # Runtime CharType is a StrEnum and honors DPS/Sequence settings from
    # CharFactory/character classes. Rover's identity/role can change once
    # the active element ring is read. Freeze its planning role to the
    # canonical factory role, while the native handler resolves the form.
    configured = getattr(char, 'char_type', role)
    if name != 'Rover':
        if not isinstance(configured, str) or configured not in ROLES:
            return None
        role = str(configured)
    confidence = getattr(char, 'confidence', 1)
    if isinstance(confidence, (float, int)) and (not isfinite(confidence) or confidence < .6):
        return None
    duration = getattr(char, 'buff_time', default_buff)
    if not isinstance(duration, (float, int)) or not isfinite(duration) or duration < 0:
        duration = default_buff
    routine = 'guided' if name in GUIDED_ACTORS else 'hybrid' if name in HYBRID_ACTORS else 'native'
    if name == 'Chisa' and role == MAIN:
        routine = 'native'
    return CharacterProfile(name, role, slot, element, float(duration), routine,
                            DAMAGE_TAGS.get(name, ()), OUTRO_TAGS.get(name, ()),
                            PREFERRED_TARGETS.get(name, ()), name in TEAM_BUFFERS)


def _edge_score(source, target):
    """A directional heuristic, not damage simulation or complete meta."""
    # Strongly prefer documented pass-to relationships, including when a
    # nominal healer is actually a targeted damage buffer.
    affinity = 0
    if target.name in source.preferred_targets:
        affinity += 8
    recipient_tags = set(target.damage_tags)
    if target.element:
        recipient_tags.add(target.element)
    affinity += 3 * len(set(source.outro_tags) & recipient_tags)
    if source.outro_tags and target.role == MAIN:
        affinity += 1
    # Regular support -> amplifier -> DPS -> support cycle.
    if (source.role, target.role) in ((HEALER, SUB), (SUB, MAIN), (MAIN, HEALER)):
        affinity += 2
    elif source.role == HEALER and target.role == MAIN:
        affinity += 1
    return affinity


def plan_party(chars):
    """Plan a deterministic cycle for any 2/3 distinct registered characters."""
    if len(chars) not in (2, 3):
        return None
    profiles = [character_profile(c) for c in chars]
    if any(p is None for p in profiles):
        return None
    profiles = tuple(sorted(profiles, key=lambda p: p.slot))
    if tuple(p.slot for p in profiles) != tuple(range(len(profiles))):
        return None
    if len({p.name for p in profiles}) != len(profiles):
        return None

    def cycle_key(order):
        # All rotations of a cycle have equal directional score. Choose a
        # team-wide healer first when available, otherwise a support /
        # configured sub-DPS, with longer configured buff duration first.
        score = sum(_edge_score(a, b) for a, b in zip(order, order[1:] + order[:1]))
        starter = order[0]
        return (-score, not starter.team_buff, ROLE_RANK[starter.role],
                -starter.buff_seconds, tuple(p.slot for p in order))

    order = min(permutations(profiles), key=cycle_key)
    # Preserve the verified directional Outro chain even outside Matrix.
    if {p.name for p in profiles} == set(PHROLOVA_TRIO):
        order = tuple(next(p for p in profiles if p.name == name) for name in PHROLOVA_TRIO)
    signature = tuple((p.slot, p.name, p.role) for p in profiles)
    return PartyPlan(tuple(p.name for p in order), profiles, signature)
