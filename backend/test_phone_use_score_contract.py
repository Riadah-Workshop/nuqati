"""Phone use while driving is part of the 100-point safety score: 2 points each (the owner, 2026-12-08)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCORING = (ROOT / 'backend/app/features/scoring.py').read_text(encoding='utf-8')
AUDIT = (ROOT / 'backend/app/features/mobile_audit.py').read_text(encoding='utf-8')


def test_two_flat_points_for_each_phone_use():
    assert "PHONE_USE_POINTS = 2" in SCORING
    assert "deductions['phone_use']=float(PHONE_USE_POINTS*counts['phone_use'])" in SCORING
    # the driving events stay weighted for each 100 km, as before
    assert "for k in SCORE_CATEGORIES}" in SCORING and "'phone_use'" not in SCORING[SCORING.index("SCORE_CATEGORIES ="):SCORING.index("DEFAULT_SCORE_WEIGHTS")]


def test_the_same_kinds_the_phones_send():
    kinds = SCORING[SCORING.index("PHONE_USE_SCORE_KINDS = ("):].split(")", 1)[0]
    for kind in ('phone_call_driving', 'phone_text_driving', 'possible_camera_use_driving', 'call_active_driving'):
        assert f"'{kind}'" in kinds and f"'{kind}'" in AUDIT


def test_counted_from_the_database_for_every_caller_and_not_in_the_flexible_model():
    body = SCORING[SCORING.index("def calculate_safety_score("):SCORING.index("@app.get('/api/v1/mobile/trips/recent-scores')")]
    assert body.index("return flexible_rag_score(") < body.index("count_phone_use(db,trips)"), "the flexible model returns first"
    assert "counts['phone_use']=count_phone_use(db,trips) if phone_uses is None else" in body
    # the query is a fixed text; only values are bound
    query = SCORING[SCORING.index("_PHONE_USE_ROWS = text("):SCORING.index("def _aware(")]
    assert "driver_id IN :drivers" in query and "event_type IN :kinds" in query and "f\"" not in query and "%" not in query


def test_the_dashboard_says_so():
    words = (ROOT / 'web/src/phoneUseUi.ts').read_text(encoding='utf-8')
    assert "takes 2 points off the 100-point safety score" in words and "do not change the score" not in words
    assert "phone_use:['Phone use'" in (ROOT / 'web/src/overviewInsightsUi.ts').read_text(encoding='utf-8')
