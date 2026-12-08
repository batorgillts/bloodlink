"""Chronological backtest of the weekly demand forecast.

python manage.py evaluate_forecast --settings=config.demo_settings

For each test week, every method only sees the weeks before it (an expanding window),
the same way the forecast is used in practice. Lower error is better.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from config.choices import BloodType, Component
from forecasting import model
from request.models import BloodRequest


def baselines(series, t):
    past = series[:t]
    return {
        "Last week": past[-1],
        "Average of last 4 weeks": sum(past[-4:]) / 4,
        "Average of last 12 weeks": model.recent_mean(past),
    }


class Command(BaseCommand):
    help = "Compare the forecast with simple baselines on past weeks."

    def add_arguments(self, parser):
        parser.add_argument("--test-weeks", type=int, default=12)

    def handle(self, *args, **options):
        this_week = timezone.localdate() - timedelta(days=timezone.localdate().weekday())
        totals = {}
        rows = BloodRequest.objects.exclude(status=BloodRequest.Status.CANCELLED).values_list(
            "blood_type", "component", "quantity", "logged_at"
        )
        for blood_type, component, quantity, logged_at in rows.iterator():
            day = timezone.localtime(logged_at).date()
            week = day - timedelta(days=day.weekday())
            if week < this_week:  # skip the week still in progress
                key = (blood_type, component, week)
                totals[key] = totals.get(key, 0) + quantity
        if not totals:
            self.stdout.write("No completed weeks of requests yet.")
            return
        first = min(week for _, _, week in totals)
        weeks = [first + timedelta(weeks=i) for i in range((this_week - first).days // 7)]
        series = {
            (b, c): [totals.get((b, c, w), 0) for w in weeks]
            for c in Component.values
            for b in BloodType.values
        }
        start = max(model.MIN_TRAIN_WEEKS, len(weeks) - options["test_weeks"])
        if start >= len(weeks):
            self.stdout.write(f"Need more than {model.MIN_TRAIN_WEEKS} completed weeks.")
            return

        errors, actual_total = {}, 0
        for t in range(start, len(weeks)):
            history = {key: values[:t] for key, values in series.items()}
            predicted = model.regression_forecast(history)
            for key, values in series.items():
                actual = values[t]
                actual_total += actual
                guesses = {"Poisson regression": predicted[key], **baselines(values, t)}
                for name, guess in guesses.items():
                    errors[name] = errors.get(name, 0) + abs(guess - actual)

        cells = (len(weeks) - start) * len(series)
        self.stdout.write(
            f"Tested on {len(weeks) - start} weeks x {len(series)} series "
            f"(trained on up to {len(weeks) - 1} weeks)."
        )
        for name, total in sorted(errors.items(), key=lambda item: item[1]):
            self.stdout.write(
                f"  {name:26} MAE {total / cells:5.2f} units   WAPE {total / actual_total:6.1%}"
            )
