"""Pure, conservative Tower result parsing and retry decisions.

The live result layout and crest artwork need independent screenshot calibration.
Accept only explicit OCR evidence; never convert an unreadable crest into zero.
"""
import re
import unicodedata
from dataclasses import dataclass
from enum import Enum


class ToAOutcome(str, Enum):
    UNKNOWN = 'unknown'
    SUCCESS = 'success'
    DEFEAT = 'defeat/failure'
    TIMEOUT = 'timeout'


@dataclass(frozen=True)
class ToAResult:
    outcome: ToAOutcome = ToAOutcome.UNKNOWN
    stars: int | None = None
    retry_available: bool = False
    confirm_available: bool = False


@dataclass(frozen=True)
class RetryDecision:
    retry: bool
    reason: str


def normalize(text):
    return ' '.join(unicodedata.normalize('NFKC', text).split())


SUCCESS_TEXT = re.compile(
    r'(?:Challenge\s*(?:Complete(?:d)?|Success(?:ful)?)|挑战成功|挑戰成功|挑战完成|挑戰完成)', re.I)
FAILURE_TEXT = re.compile(
    r'(?:Challenge\s*(?:Failed|Failure)|(?:Party\s+)?Defeated|挑战失败|挑戰失敗|全队阵亡|全隊陣亡)', re.I)
TIMEOUT_TEXT = re.compile(
    r"(?:Time(?:\s+Limit)?\s*(?:Out|Exceeded|Up)|Time['’]s\s+Up|Challenge\s*Timed?\s*Out|"
    r'挑战超时|挑戰超時|时间耗尽|時間耗盡|挑战时间结束|挑戰時間結束)', re.I)
RECHALLENGE_TEXT = re.compile(
    r'(?:Rechallenge|Retry\s*Challenge|重新挑战|重新挑戰|再次挑战|再次挑戰)', re.I)
CONFIRM_SCORE_TEXT = re.compile(r'(?:Confirm\s*(?:Score|Results?)|确认成绩|確認成績)', re.I)
RETURN_TEXT = re.compile(r'(?:Return|Exit|Close|返回|退出|关闭|關閉)', re.I)
CONFIRM_TEXT = re.compile(r'(?:Confirm|确认|確認|确定|確定)', re.I)
# A generic confirmation is not proof of same-team reuse. Require explicit
# text in the dialog and never accept an overwrite prompt.
SAME_TEAM_TEXT = re.compile(
    r'(?:(?:(?:do\s+you\s+want\s+to|would\s+you\s+like\s+to|are\s+you\s+sure\s+you\s+want\s+to)\s+)?'
    r'(?:use|reuse|keep|rechallenge\s+with|challenge\s+again\s+with)\s+(?:the\s+|your\s+)?'
    r'(?:same|previous|current)\s+(?:team|party)(?:\s+again)?'
    r'|(?:是否|确认|確認)?(?:使用|沿用|保留)(?:上次|原|当前|當前|相同)(?:的)?(?:队伍|隊伍|编队|編隊)(?:重新挑战|重新挑戰|再次挑战|再次挑戰)?)\s*[?？。.!！]?', re.I)
OVERWRITE_TEXT = re.compile(r'overwrite|replace\s+(?:the\s+)?(?:previous|existing)\s+(?:score|record|result)|覆盖|覆蓋', re.I)

_COUNT_PREFIX = re.compile(
    r'(?:(?:earned|obtained|awarded)\s+)?(?:stars?|crests?)(?:\s+(?:earned|obtained|awarded))?'
    r'\s*[:：]?\s*([0-3])(?:\s*/\s*3)?', re.I)
_COUNT_SUFFIX = re.compile(
    r'([0-3])(?:\s*/\s*3)?\s*(?:stars?|crests?)(?:\s+(?:earned|obtained|awarded))?', re.I)
_COUNT_CHINESE = re.compile(
    r'(?:(?:获得|獲得|取得)(?:星数|星數|星级|星級|印记|印記|徽记|徽記)|'
    r'(?:星数|星數|星级|星級|印记|印記|徽记|徽記))\s*[:：]?\s*([0-3])(?:\s*/\s*3)?')
_STAR_ROW = re.compile(r'(?:(?:Stars?|Crests?)\s*[:：]?\s*)?([★☆]\s*[★☆]\s*[★☆])', re.I)
_CLEAR_OBJECTIVE = re.compile(
    r'(?:(?:clear|complete)\s+(?:the\s+)?challenge|(?:完成|通关|通關)(?:本次)?(?:挑战|挑戰))', re.I)
_TIME_OBJECTIVE = re.compile(
    r'(?:(?:clear|complete)\s+(?:the\s+)?challenge\s+with\s+(?:at\s+least|no\s+less\s+than)\s*'
    r'(\d{1,3})\s*(?:s|seconds?)\s*(?:left|remaining)|'
    r'(?:time\s+(?:left|remaining)|remaining\s+time)\s*(?:≥|>=|at\s+least)\s*(\d{1,3})\s*(?:s|seconds?)|'
    r'(?:通关|通關|完成)?(?:挑战|挑戰)?(?:时|時)?(?:剩余|剩餘)时间\s*(?:不少于|不少於|至少|≥|>=|大于等于|大於等於)\s*(\d{1,3})\s*秒|'
    r'(?:通關|完成)?(?:挑戰)?(?:時)?(?:剩餘|剩余)時間\s*(?:不少於|至少|≥|>=|大於等於)\s*(\d{1,3})\s*秒)', re.I)
_STATUS = r'(?:not\s+completed|incomplete|failed|completed|complete|achieved|met|[✓✔☑✗✘☒×]|未完成|未达成|未達成|已完成|已达成|已達成)'
_STATUS_PREFIX = re.compile(rf'({_STATUS})\s*[:：\-]?\s*(.+)', re.I)
_STATUS_SUFFIX = re.compile(rf'(.+?)\s*[:：\-]?\s*({_STATUS})', re.I)
_NEGATIVE_STATUS = re.compile(r'not\s+completed|incomplete|failed|[✗✘☒×]|未完成|未达成|未達成', re.I)
_RESULT_TIME = re.compile(
    r'(?:Remaining\s+Time|Time\s+Remaining|Time\s+Left|剩余时间|剩餘時間)\s*[:：]\s*'
    r'(?:(\d{1,2}):([0-5]\d)(?:[.:](\d{1,2}))?|(\d{1,3}(?:\.\d{1,2})?)\s*(?:s|seconds?|秒))', re.I)


def _objective_key(text):
    if _CLEAR_OBJECTIVE.fullmatch(text):
        return 0
    match = _TIME_OBJECTIVE.fullmatch(text)
    if match:
        seconds = int(next(value for value in match.groups() if value is not None))
        if 0 < seconds <= 600:
            return seconds
    return None



def result_text_candidates(items):
    """Keep OCR lines and join nearby same-row fragments without guessing icons.

    OCR may return "Crests Earned" and "2/3" as separate boxes. Do not join
    unrelated rows or gaps spanning the result panel.
    """
    texts = [item.name for item in items]
    positioned = []
    for item in items:
        geometry = [getattr(item, field, None) for field in ('x', 'y', 'width', 'height')]
        if all(isinstance(value, (int, float)) for value in geometry) and min(geometry[2:]) > 0:
            positioned.append(item)
    rows = []
    for item in sorted(positioned, key=lambda box: (box.y + box.height / 2, box.x)):
        center_y = item.y + item.height / 2
        for row in rows:
            anchor = row[0]
            if abs(center_y - (anchor.y + anchor.height / 2)) <= 0.45 * min(item.height, anchor.height):
                row.append(item)
                break
        else:
            rows.append([item])
    for row in rows:
        group = []
        for item in sorted(row, key=lambda box: box.x):
            if group:
                previous = group[-1]
                gap = item.x - (previous.x + previous.width)
                if gap < -0.15 * min(item.width, previous.width) or gap > 4 * max(item.height, previous.height):
                    if len(group) > 1:
                        texts.append(' '.join(box.name for box in group))
                    group = []
            group.append(item)
        if len(group) > 1:
            texts.append(' '.join(box.name for box in group))
    return texts


def parse_crest_count(texts):
    """Return 0..3 only if independent, explicit evidence agrees.

    Supports labelled counts, a complete three-symbol star row, or all three
    uniquely identified objective rows with explicit pass/fail statuses.
    If the result gives a labelled remaining time and all three objectives,
    compare that value with the displayed thresholds, not a fixed floor timer.
    A live countdown, bare fraction, or partial row is never a score.
    """
    counts = set()
    objectives = {}
    result_times = set()
    for raw_text in texts:
        text = normalize(raw_text)
        for pattern in (_COUNT_PREFIX, _COUNT_SUFFIX, _COUNT_CHINESE):
            if match := pattern.fullmatch(text):
                counts.add(int(match[1]))
        if match := _STAR_ROW.fullmatch(text):
            counts.add(match[1].count('★'))

        objective = _objective_key(text)
        if objective is not None:
            objectives.setdefault(objective, set())
        else:
            prefix = _STATUS_PREFIX.fullmatch(text)
            suffix = _STATUS_SUFFIX.fullmatch(text)
            if prefix:
                status, description = prefix.groups()
                objective = _objective_key(description)
            if objective is None and suffix:
                description, status = suffix.groups()
                objective = _objective_key(description)
            if objective is not None:
                objectives.setdefault(objective, set()).add(not bool(_NEGATIVE_STATUS.fullmatch(status)))

        if match := _RESULT_TIME.fullmatch(text):
            if match[4] is not None:
                result_times.add(float(match[4]))
            else:
                fraction = int(match[3]) / 10 ** len(match[3]) if match[3] else 0
                result_times.add(int(match[1]) * 60 + int(match[2]) + fraction)

    if any(len(statuses) > 1 for statuses in objectives.values()) or len(result_times) > 1:
        return None
    if len(objectives) == 3:
        keys = sorted(objectives)
        if all(objectives[key] for key in keys):
            passes = [next(iter(objectives[key])) for key in keys]
            # The basic clear objective, if present, must be satisfied.
            # Hazard may instead show three timed thresholds, in which case
            # even a successful clear can earn zero stars. In either layout
            # a harder threshold cannot pass while an easier one fails.
            if (0 in objectives and not passes[0]) or any(passes[i] and not passes[i - 1] for i in (1, 2)):
                return None
            counts.add(sum(passes))
        if result_times:
            remaining = next(iter(result_times))
            if not 0 <= remaining <= 600:
                return None
            predicted = [remaining >= key for key in keys]
            if any(objectives[key] and predicted[i] not in objectives[key] for i, key in enumerate(keys)):
                return None
            counts.add(sum(predicted))
    return next(iter(counts)) if len(counts) == 1 else None


def decide_retry(result, *, retries_used, max_retries, target_stars, retry_failed,
                 stop_on_target, retry_below_target):
    """Fail closed; the retry budget counts additional attempts, not the first."""
    if result.outcome == ToAOutcome.UNKNOWN:
        return RetryDecision(False, 'result unverified')
    if result.outcome == ToAOutcome.SUCCESS:
        if target_stars != 0 and (type(result.stars) is not int or not 0 <= result.stars <= 3):
            return RetryDecision(False, 'crest count unverified')
        reached = target_stars == 0 or result.stars >= target_stars
        if reached and stop_on_target:
            return RetryDecision(False, 'target achieved')
        if not reached and not retry_below_target:
            return RetryDecision(False, 'successful clear below target; retries disabled')
        reason = 'target stopping disabled' if reached else 'successful clear below target'
    elif result.outcome in (ToAOutcome.DEFEAT, ToAOutcome.TIMEOUT):
        if not retry_failed:
            return RetryDecision(False, 'failure retries disabled')
        reason = result.outcome.value
    else:
        return RetryDecision(False, 'result unverified')
    if retries_used >= max_retries:
        return RetryDecision(False, 'retry limit reached')
    if not result.retry_available:
        return RetryDecision(False, 'no verified Rechallenge button; leave result for user')
    return RetryDecision(True, reason)
