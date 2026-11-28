"""Monthly driver recognition: who is eligible, how drivers are ranked, ties, "most improved", certificate numbers.

This module imports only the standard library, so it is tested without the web framework or a database
(test_recognition_logic.py). features/recognition.py feeds it the figures of the monthly fleet report (the same
numbers a manager already sees there) and stores the result.

The rules, and why
- The score is the company's own official score. Nothing here re-computes safety; it only orders what the report says.
- Fairness first: a driver needs enough driving to be compared (distance and active days). Drivers that are not
  active, have no score, or that a manager removed (with a reason) are listed with the reason, never silently dropped.
- Direction: with the 100-point score higher is better; with Flexible RAG a *lower* score is better. The direction comes
  from the score model, never from the number.
- Ties: the 100-point score is rounded to a whole number, so two drivers can show the same score. They are separated by
  the exact amount that was deducted (the unrounded penalty). Drivers that are still equal share the rank (1, 1, 3), they
  are not ordered by who drove more, because more kilometres is not a better record.
- Most improved compares a driver with their own previous month, only when both months were eligible and scored with the
  same model, and only when the improvement is large enough to mean something.
"""
from __future__ import annotations

import hashlib
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone

HIGHER_IS_BETTER = 'legacy_100'
LOWER_IS_BETTER = 'flexible_rag'
MODELS = (HIGHER_IS_BETTER, LOWER_IS_BETTER)

REASONS = ('excluded', 'inactive', 'no_score', 'distance', 'active_days')


@dataclass(frozen=True)
class Rules:
    min_distance_km: float = 300.0
    min_active_days: int = 8
    top_n: int = 10                 # the honour roll
    certificate_ranks: int = 3      # ranks 1..3 receive a certificate
    grace_days: int = 2             # late-synced trips: a month can be published from the 3rd of the next month
    min_improvement: float = 0.10   # "most improved" needs at least 10 % less penalty than the month before

    def as_dict(self) -> dict:
        return {'min_distance_km': self.min_distance_km, 'min_active_days': self.min_active_days, 'top_n': self.top_n,
                'certificate_ranks': self.certificate_ranks, 'grace_days': self.grace_days,
                'min_improvement': self.min_improvement}


DEFAULT_RULES = Rules()


def effective_rules(score_minimum_distance_km: float | None, rules: Rules = DEFAULT_RULES) -> Rules:
    """The company's own scoring may demand more distance than the recognition minimum; never less than what it needs."""
    if score_minimum_distance_km and score_minimum_distance_km > rules.min_distance_km:
        return Rules(score_minimum_distance_km, rules.min_active_days, rules.top_n, rules.certificate_ranks,
                     rules.grace_days, rules.min_improvement)
    return rules


@dataclass(frozen=True)
class Candidate:
    driver_id: int
    name: str
    model: str                      # 'legacy_100' or 'flexible_rag'
    score: float | None             # what the report shows; None = insufficient data
    penalty: float | None           # how much was lost: legacy = exact sum of the deductions, flexible = the score itself
    distance_km: float
    active_days: int
    trip_count: int
    active: bool = True


@dataclass(frozen=True)
class Entry:
    driver_id: int
    name: str
    model: str
    score: float | None
    penalty: float | None
    distance_km: float
    active_days: int
    trip_count: int
    eligible: bool
    reason: str | None              # why not eligible (one of REASONS), None when eligible
    rank: int | None                # joint ranks: 1, 1, 3. None when not eligible


def _key(c: Candidate):
    """Smaller sorts first = better."""
    if c.model == LOWER_IS_BETTER:
        return (round(float(c.score), 3), 0.0)
    return (-round(float(c.score), 0), round(float(c.penalty if c.penalty is not None else 0.0), 2))


def reason_for(c: Candidate, rules: Rules, excluded: dict[int, str] | set[int]) -> str | None:
    if c.driver_id in excluded:
        return 'excluded'
    if not c.active:
        return 'inactive'
    if c.score is None:
        return 'no_score'
    if c.distance_km < rules.min_distance_km:
        return 'distance'
    if c.active_days < rules.min_active_days:
        return 'active_days'
    return None


def rank_candidates(candidates, rules: Rules = DEFAULT_RULES, excluded=()) -> list[Entry]:
    """All drivers, eligible ones first in rank order, then the others with their reason (by name)."""
    model = {c.model for c in candidates}
    if len(model) > 1:
        raise ValueError('One company, one score model per month')
    for c in candidates:
        if c.model not in MODELS:
            raise ValueError(f'Unknown score model {c.model!r}')
    eligible, others = [], []
    for c in candidates:
        reason = reason_for(c, rules, excluded)
        (others if reason else eligible).append((c, reason))
    eligible.sort(key=lambda item: (_key(item[0]), -item[0].distance_km, item[0].name.casefold(), item[0].driver_id))
    entries: list[Entry] = []
    previous_key, previous_rank = None, 0
    for position, (c, _) in enumerate(eligible, start=1):
        key = _key(c)
        rank = previous_rank if key == previous_key else position
        previous_key, previous_rank = key, rank
        entries.append(Entry(c.driver_id, c.name, c.model, c.score, c.penalty, c.distance_km, c.active_days, c.trip_count,
                             True, None, rank))
    for c, reason in sorted(others, key=lambda item: (item[0].name.casefold(), item[0].driver_id)):
        entries.append(Entry(c.driver_id, c.name, c.model, c.score, c.penalty, c.distance_km, c.active_days, c.trip_count,
                             False, reason, None))
    return entries


def honour_roll(entries, rules: Rules = DEFAULT_RULES) -> list[Entry]:
    """Everyone with rank 1..top_n (more than top_n people when the last rank is shared)."""
    return [e for e in entries if e.eligible and e.rank is not None and e.rank <= rules.top_n]


def has_certificate(rank: int | None, rules: Rules = DEFAULT_RULES) -> bool:
    return rank is not None and rank <= rules.certificate_ranks


def medal(rank: int | None) -> str | None:
    return {1: 'gold', 2: 'silver', 3: 'bronze'}.get(rank)


def most_improved(current, previous, rules: Rules = DEFAULT_RULES) -> list[Entry]:
    """Drivers (several only when exactly equal) with the largest drop in penalty compared with their own last month.

    Needs the driver eligible in both months and the same score model in both. Improvement is the penalty lost, and must
    be at least `min_improvement` of last month's penalty, so a driver who was already almost perfect is not asked to do
    the impossible and a rounding wobble is never called an improvement."""
    before = {e.driver_id: e for e in previous if e.eligible and e.penalty is not None}
    found = []
    for e in current:
        old = before.get(e.driver_id)
        if not (e.eligible and e.penalty is not None and old is not None and old.model == e.model):
            continue
        gain = round(old.penalty - e.penalty, 3 if e.model == LOWER_IS_BETTER else 2)
        if old.penalty > 0 and gain > 0 and gain / old.penalty >= rules.min_improvement:
            found.append((gain, e))
    if not found:
        return []
    best = max(gain for gain, _ in found)
    return sorted((e for gain, e in found if gain == best), key=lambda e: (e.name.casefold(), e.driver_id))


def fingerprint(entries, month_label: str) -> str:
    """Identifies exactly what the reviewer saw; publishing is refused if the figures moved in between."""
    parts = [month_label]
    for e in entries:
        parts.append(f'{e.driver_id}|{e.rank}|{e.reason}|{e.score}|{e.penalty if e.penalty is None else round(e.penalty, 3)}'
                     f'|{round(e.distance_km, 2)}|{e.active_days}')
    return hashlib.sha256('\n'.join(parts).encode('utf-8')).hexdigest()[:32]


# ---- months and publishing time -------------------------------------------------------------------------------------------------

def parse_month(text: str) -> tuple[int, int]:
    """'2026-11' -> (2026, 11)."""
    if not isinstance(text, str) or len(text) != 7 or text[4] != '-' or not (text[:4] + text[5:]).isdigit():
        raise ValueError('Month must look like 2026-11')
    year, month = int(text[:4]), int(text[5:])
    if not (2020 <= year <= 2100 and 1 <= month <= 12):
        raise ValueError('Month must look like 2026-11')
    return year, month


def month_label(year: int, month: int) -> str:
    return f'{year}-{month:02d}'


def previous_month(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def publishable_from(year: int, month: int, rules: Rules = DEFAULT_RULES) -> datetime:
    """The month is over and late-synced trips have had time to arrive (the report counts UTC months)."""
    ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
    return datetime(ny, nm, 1 + rules.grace_days, tzinfo=timezone.utc)


def can_publish(year: int, month: int, now: datetime | None = None, rules: Rules = DEFAULT_RULES) -> bool:
    return (now or datetime.now(timezone.utc)) >= publishable_from(year, month, rules)


# ---- certificate numbers --------------------------------------------------------------------------------------------------------

# no 0 O 1 I L U: a number read aloud or typed from paper cannot be mistaken
_ALPHABET = '23456789ABCDEFGHJKMNPQRSTVWXYZ'


def new_certificate_number(rng=None) -> str:
    """NQ-XXXX-XXXX-XXXX: 12 random characters (about 58 bits), unguessable and not derived from anything."""
    rng = rng or secrets.SystemRandom()
    chars = ''.join(rng.choice(_ALPHABET) for _ in range(12))
    return f'NQ-{chars[:4]}-{chars[4:8]}-{chars[8:]}'


def normalise_certificate_number(text) -> str | None:
    if not isinstance(text, str):
        return None
    cleaned = unicodedata.normalize('NFKC', text).strip().upper().replace(' ', '')
    body = cleaned[3:] if cleaned.startswith('NQ-') else cleaned
    body = body.replace('-', '')
    if len(body) != 12 or any(ch not in _ALPHABET for ch in body):
        return None
    return f'NQ-{body[:4]}-{body[4:8]}-{body[8:]}'


# ---- default announcement text --------------------------------------------------------------------------------------------------

MONTHS = {
    'en': ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'),
    'ar': ('يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'),
    'ur': ('جنوری', 'فروری', 'مارچ', 'اپریل', 'مئی', 'جون', 'جولائی', 'اگست', 'ستمبر', 'اکتوبر', 'نومبر', 'دسمبر'),
}


def default_announcement(year: int, month: int, names: list[str] | None) -> tuple[str, str]:
    """A starting text in English, Arabic and Urdu for "driver of the month"; the manager can edit it before it is sent.
    `names` None means the winner asked not to be named: the text then does not name anyone."""
    en, ar, ur = (MONTHS[lang][month - 1] for lang in ('en', 'ar', 'ur'))
    title = f'Driver of the month: {en} {year} | سائق الشهر: {ar} {year} | ماہ کا بہترین ڈرائیور: {ur} {year}'
    if names:
        who = ', '.join(names)
        body = (f'Congratulations to {who} for the safest driving in {en} {year}. Thank you to every driver for driving safely.\n\n'
                f'مبروك {who} على القيادة الأكثر أمانًا في {ar} {year}. شكرًا لجميع السائقين على التزامهم بالقيادة الآمنة.\n\n'
                f'{who} کو {ur} {year} میں سب سے محفوظ ڈرائیونگ پر مبارکباد۔ تمام ڈرائیوروں کا محفوظ ڈرائیونگ پر شکریہ۔')
    else:
        body = (f'The driver of the month for {en} {year} has been chosen. Congratulations, and thank you to every driver for driving safely.\n\n'
                f'تم اختيار سائق الشهر عن {ar} {year}. مبروك، وشكرًا لجميع السائقين على التزامهم بالقيادة الآمنة.\n\n'
                f'{ur} {year} کے بہترین ڈرائیور کا انتخاب ہو گیا ہے۔ مبارکباد، اور محفوظ ڈرائیونگ پر تمام ڈرائیوروں کا شکریہ۔')
    return title, body
