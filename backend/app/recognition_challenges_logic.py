"""Driver challenges, the live leaderboard, badges and the cleanest-vehicle award (December 2026).

Rules only: no database and no web framework, so they are tested directly (backend/test_recognition_challenges_logic.py).

- A **challenge** is a contest a manager sets: a name, a rule, a first and a last day (Riyadh days, at most 92), a reward in
  words (the product does not handle prizes) and a least distance. Rules:
    safest_score      the company's own safety score over the days (the direction follows the score model)
    fewest_speeding   speeding events for each 100 km, fewer is better
    fewest_harsh      harsh braking, acceleration and cornering for each 100 km, fewer is better
    cleanest_vehicle  days with a cleaning photo, more is better (no least distance)
- The **leaderboard** is live while the challenge runs. Equal drivers share the rank (1, 1, 3); more kilometres never wins a
  tie. A driver under the least distance is listed with that reason, not ranked.
- After the last day a manager **closes** the challenge: the result is frozen as it stands then.
- **What a driver sees**: the top three, his own place, and how many take part. Never the rest of the list. A driver who hid his
  name is not named to the others.
- **Badges** are read from what is already recorded: monthly medals, most improved, challenges won, kilometres driven since
  the last driving event, and a vehicle cleaned on 20 of the last 30 days.
- **Cleanest vehicle of the month**: the most days with a cleaning photo in the month, at least 8. Cleaning is not in the score.
"""
from __future__ import annotations

from datetime import date, timedelta

RULES = ('safest_score', 'fewest_speeding', 'fewest_harsh', 'cleanest_vehicle')
HARSH_KINDS = ('harsh_braking', 'excessive_harsh_braking', 'harsh_acceleration', 'excessive_harsh_acceleration', 'harsh_cornering')
SPEEDING_KINDS = ('speeding', 'excessive_speeding')
BEHAVIOUR_KINDS = SPEEDING_KINDS + HARSH_KINDS
MAX_DAYS = 92
MAX_START_BACK_DAYS = 31
MAX_OPEN = 10
SAFE_KM_LEVELS = (1000, 5000, 10000, 25000)
CLEAN_BADGE_DAYS = (20, 30)        # 20 days cleaned of the last 30
CLEAN_AWARD_MIN_DAYS = 8
LOWER_IS_BETTER_MODEL = 'flexible_rag'


def problem(name: str, rule: str, starts_on: date, ends_on: date, reward: str, min_distance_km: float, today: date):
    """What is wrong with a new challenge, or None."""
    if not name.strip() or len(name.strip()) > 120:
        return 'Give the challenge a name of at most 120 characters'
    if rule not in RULES:
        return 'Choose one of the rules'
    if ends_on < starts_on:
        return 'The last day cannot be before the first day'
    if (ends_on - starts_on).days + 1 > MAX_DAYS:
        return f'A challenge lasts at most {MAX_DAYS} days'
    if starts_on < today - timedelta(days=MAX_START_BACK_DAYS):
        return f'The first day can be at most {MAX_START_BACK_DAYS} days back'
    if ends_on < today:
        return 'The last day has already passed'
    if len(reward) > 300:
        return 'The reward is at most 300 characters'
    if not 0 <= min_distance_km <= 5000:
        return 'The least distance is from 0 to 5000 km'
    return None


def state(starts_on: date, ends_on: date, cancelled: bool, closed: bool, today: date) -> str:
    if cancelled:
        return 'cancelled'
    if closed:
        return 'closed'
    if today < starts_on:
        return 'upcoming'
    return 'active' if today <= ends_on else 'ended'


def lower_is_better(rule: str, score_model: str) -> bool:
    if rule == 'safest_score':
        return score_model == LOWER_IS_BETTER_MODEL
    return rule in ('fewest_speeding', 'fewest_harsh')


def per_100_km(events: int, distance_km: float):
    return round(events / distance_km * 100, 3) if distance_km > 0 else None


def value_for(rule: str, *, score, speeding: int, harsh: int, clean_days: int, distance_km: float):
    """The figure a driver is ranked by, or None when there is nothing to rank."""
    if rule == 'safest_score':
        return None if score is None else float(score)
    if rule == 'fewest_speeding':
        return per_100_km(speeding, distance_km)
    if rule == 'fewest_harsh':
        return per_100_km(harsh, distance_km)
    return float(clean_days) if clean_days > 0 else None


def rank(rows: list, rule: str, score_model: str, min_distance_km: float) -> list:
    """`rows`: driver_id, name, value, distance_km. Returns them ranked first (joint ranks), then the others by name with the
    reason: 'distance' (under the least distance) or 'no_value' (nothing to rank)."""
    ranked, others = [], []
    for row in rows:
        if row['value'] is None:
            others.append({**row, 'rank': None, 'reason': 'no_value'})
        elif rule != 'cleanest_vehicle' and row['distance_km'] < min_distance_km:
            others.append({**row, 'rank': None, 'reason': 'distance'})
        else:
            ranked.append(row)
    sign = 1 if lower_is_better(rule, score_model) else -1
    ranked.sort(key=lambda row: (sign * round(row['value'], 3), row['name'].casefold(), row['driver_id']))
    out, previous, previous_rank = [], None, 0
    for position, row in enumerate(ranked, start=1):
        value = round(row['value'], 3)
        place = previous_rank if value == previous else position
        previous, previous_rank = value, place
        out.append({**row, 'rank': place, 'reason': None})
    others.sort(key=lambda row: (row['name'].casefold(), row['driver_id']))
    return out + others


def driver_view(entries: list, me: int, hidden: set, top: int = 3) -> dict:
    """What one driver may see of a leaderboard: the first `top` ranks, his own line, and how many are ranked."""
    ranked = [entry for entry in entries if entry['rank'] is not None]
    mine = next((entry for entry in entries if entry['driver_id'] == me), None)
    shown = []
    for entry in ranked:
        if entry['rank'] > top:
            break
        own = entry['driver_id'] == me
        shown.append({'rank': entry['rank'], 'value': entry['value'], 'is_me': own,
                      'name': None if entry['driver_id'] in hidden and not own else entry['name']})
    return {'top': shown, 'ranked': len(ranked),
            'me': None if mine is None else {'rank': mine['rank'], 'value': mine['value'], 'reason': mine['reason'],
                                             'distance_km': round(mine['distance_km'], 1)}}


def safe_km_level(safe_km: float):
    """(the highest level reached or None, the next level or None)."""
    reached = [level for level in SAFE_KM_LEVELS if safe_km >= level]
    ahead = [level for level in SAFE_KM_LEVELS if safe_km < level]
    return (reached[-1] if reached else None, ahead[0] if ahead else None)


def badges(*, gold: int, silver: int, bronze: int, most_improved: int, challenges_won: int, safe_km: float, clean_days_30: int) -> list:
    """The badges a driver holds, the most notable first. Each: key, count (times earned, or the level for safe_km)."""
    out = []
    for key, count in (('gold', gold), ('silver', silver), ('bronze', bronze), ('challenge_winner', challenges_won), ('most_improved', most_improved)):
        if count > 0:
            out.append({'key': key, 'count': int(count)})
    level, _next = safe_km_level(safe_km)
    if level:
        out.append({'key': 'safe_km', 'count': level})
    if clean_days_30 >= CLEAN_BADGE_DAYS[0]:
        out.append({'key': 'clean_vehicle', 'count': int(clean_days_30)})
    return out


def clean_award(rows: list) -> list:
    """`rows`: driver_id, name, days. The three best ranks by days cleaned in the month (at least CLEAN_AWARD_MIN_DAYS), joint ranks."""
    eligible = sorted((row for row in rows if row['days'] >= CLEAN_AWARD_MIN_DAYS), key=lambda row: (-row['days'], row['name'].casefold(), row['driver_id']))
    out, previous, previous_rank = [], None, 0
    for position, row in enumerate(eligible, start=1):
        place = previous_rank if row['days'] == previous else position
        previous, previous_rank = row['days'], place
        if place > 3:
            break
        out.append({**row, 'rank': place})
    return out


def closing_message(name: str, reward: str, winners: list) -> tuple:
    """A message to all drivers when a challenge is closed. `winners`: names of rank 1, or [] when a winner hid his name or
    nobody was ranked (the text then names no one)."""
    title = f'Challenge result: {name} | نتيجة التحدي: {name}'[:160]
    prize_en = f' Reward: {reward}.' if reward else ''
    prize_ar = f' المكافأة: {reward}.' if reward else ''
    if winners:
        who = ', '.join(winners)
        body = (f'Congratulations to {who}, first in the challenge "{name}".{prize_en} Thank you to every driver who took part.\n\n'
                f'مبروك {who} على المركز الأول في تحدي «{name}».{prize_ar} شكراً لكل سائق شارك.')
    else:
        body = (f'The challenge "{name}" has ended and the result is in the app.{prize_en} Thank you to every driver who took part.\n\n'
                f'انتهى تحدي «{name}» والنتيجة في التطبيق.{prize_ar} شكراً لكل سائق شارك.')
    return title, body
