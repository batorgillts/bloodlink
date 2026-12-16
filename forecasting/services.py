"""Weekly request-demand forecast per blood type and component (Poisson regression)."""
# the chart still shows 12 weeks, but the model learns from 52 weeks.

from datetime import timedelta

from django.utils import timezone

from config.choices import BloodType, Component
from inventory.models import BloodUnit
from request.models import BloodRequest

from . import model

HISTORY_WEEKS = 12  # weeks shown in the chart
TRAINING_WEEKS = 52  # weeks the model learns from
MIN_HISTORY_WEEKS = 4


def _week_start(value):
    return value - timedelta(days=value.weekday())


def weekly_demand_forecast():
    """Forecast the current week from completed weekly history by blood type/component."""
    today = timezone.localdate()
    current_week = _week_start(today)
    # The current week is still in progress. Forecast it from the completed
    # weeks before it, so the training horizon and returned dates stay aligned.
    last_completed_week = current_week - timedelta(weeks=1)
    first_week = current_week - timedelta(weeks=HISTORY_WEEKS)
    train_start = current_week - timedelta(weeks=TRAINING_WEEKS)

    # Every status except cancelled is demand, including pending, partial and fulfilled.
    weekly_totals = {}
    requests = BloodRequest.objects.exclude(status=BloodRequest.Status.CANCELLED)
    records = requests.filter(
        logged_at__date__gte=train_start,
        logged_at__date__lt=current_week,
    ).values_list("blood_type", "component", "quantity", "logged_at")
    for blood_type, component, quantity, logged_at in records.iterator():
        week = _week_start(timezone.localtime(logged_at).date())
        key = (blood_type, component, week)
        weekly_totals[key] = weekly_totals.get(key, 0) + quantity

    earliest_request = requests.order_by("logged_at").values_list("logged_at", flat=True).first()
    if earliest_request is None:
        coverage_start_week = None
    else:
        coverage_start_week = max(
            train_start, _week_start(timezone.localtime(earliest_request).date())
        )
    # Completed weeks with data, capped at the training window.
    covered_weeks = (
        0
        if coverage_start_week is None
        else max(0, (last_completed_week - coverage_start_week).days // 7 + 1)
    )
    available_history_weeks = min(HISTORY_WEEKS, covered_weeks)

    # One series per blood type and component, oldest week first, covered weeks only.
    covered = [last_completed_week - timedelta(weeks=w) for w in range(covered_weeks)][::-1]
    series = {
        (blood_type, component): [weekly_totals.get((blood_type, component, w), 0) for w in covered]
        for component in Component.values
        for blood_type in BloodType.values
    }

    enough_history = available_history_weeks >= MIN_HISTORY_WEEKS
    expected, method, scores = model.forecast(series) if enough_history else ({}, None, {})
    on_hand = dict.fromkeys(series, 0)
    for blood_type, component in BloodUnit.objects.usable().values_list("blood_type", "component"):
        on_hand[(blood_type, component)] += 1

    predictions = []
    for blood_type, component in series:
        history = []
        for offset in range(HISTORY_WEEKS):
            week = first_week + timedelta(weeks=offset)
            covered = coverage_start_week is not None and week >= coverage_start_week
            quantity = weekly_totals.get((blood_type, component, week), 0) if covered else None
            history.append({"week_start": week.isoformat(), "quantity": quantity})

        predicted = expected.get((blood_type, component))
        upper = model.upper_bound(predicted) if predicted is not None else None
        predictions.append(
            {
                "blood_type": blood_type,
                "component": component,
                "history": history,
                "predicted_demand": round(predicted, 2) if predicted is not None else None,
                # Units to keep on hand so demand is covered 9 weeks out of 10.
                "recommended_stock": upper,
                "available_units": on_hand[(blood_type, component)],
                "shortage_risk": upper is not None and on_hand[(blood_type, component)] < upper,
            }
        )

    if available_history_weeks < MIN_HISTORY_WEEKS:
        history_status = "insufficient_history"
    elif available_history_weeks < HISTORY_WEEKS:
        history_status = "limited_history"
    else:
        history_status = "ready"

    return {
        "week_start": current_week.isoformat(),
        "week_end": (current_week + timedelta(days=6)).isoformat(),
        "history_weeks_used": available_history_weeks,
        "training_weeks_used": covered_weeks if enough_history else 0,
        "minimum_history_weeks": MIN_HISTORY_WEEKS,
        "history_status": history_status,
        "method": method,
        # Mean absolute error (units per week) of each method on recent weeks.
        "backtest_mae": {name: round(error, 2) for name, error in scores.items()},
        "predictions": predictions,
    }
