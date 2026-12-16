from datetime import datetime, time, timedelta

from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from config.choices import BloodType, Component
from forecasting import model
from inventory.models import BloodUnit
from request.models import BloodRequest


def flat_series(weeks, value=0):
    return {(b, c): [value] * weeks for c in Component.values for b in BloodType.values}


class ForecastModelTests(SimpleTestCase):
    def test_features_only_use_weeks_before_the_predicted_week(self):
        series = [1, 2, 3, 4, 5, 6]
        before = model.features(series, 5, "A+", "RBC")
        series[5] = 999  # the week being predicted
        self.assertEqual(model.features(series, 5, "A+", "RBC"), before)

    def test_short_history_uses_the_average(self):
        predictions, method, scores = model.forecast(flat_series(model.MIN_TRAIN_WEEKS - 1, 3))
        self.assertEqual(method, "recent_average")
        self.assertEqual(scores, {})
        self.assertEqual(predictions[("A+", "RBC")], 3)

    def test_regression_is_chosen_when_it_beats_the_average(self):
        # Demand that grows by 10 units a week: a 12-week average lags behind.
        series = flat_series(16, 1)
        series[("O+", "RBC")] = [10 * w for w in range(16)]
        predictions, method, scores = model.forecast(series)
        self.assertEqual(method, "poisson_regression")
        self.assertLess(scores["poisson_regression"], scores["recent_average"])
        self.assertAlmostEqual(predictions[("O+", "RBC")], 160, delta=10)

    def test_average_is_kept_when_the_regression_does_not_help(self):
        predictions, method, _ = model.forecast(flat_series(16, 5))
        self.assertEqual(method, "recent_average")
        self.assertEqual(predictions[("A+", "RBC")], 5)

    def test_recommended_stock_covers_more_than_the_expected_demand(self):
        self.assertEqual(model.upper_bound(0), 0)
        self.assertGreater(model.upper_bound(10), 10)


class ShortageRiskTests(TestCase):
    def setUp(self):
        self.coordinator = User.objects.create_user(
            email="shortage@example.com", password="Shortage2026!", role=User.Role.COORDINATOR
        )
        self.client = APIClient()
        self.client.force_authenticate(self.coordinator)
        monday = timezone.localdate() - timedelta(days=timezone.localdate().weekday())
        for weeks_ago in range(1, 11):
            request = BloodRequest.objects.create(
                blood_type="A+", component="RBC", quantity=4, logged_by=self.coordinator
            )
            tuesday = monday - timedelta(weeks=weeks_ago) + timedelta(days=1)
            logged = timezone.make_aware(datetime.combine(tuesday, time(12)))
            BloodRequest.objects.filter(pk=request.pk).update(logged_at=logged)

    def a_positive_rbc(self):
        response = self.client.get("/api/forecast/weekly/")
        self.assertEqual(response.status_code, 200)
        return next(
            row
            for row in response.data["predictions"]
            if row["blood_type"] == "A+" and row["component"] == "RBC"
        )

    def test_flags_a_shortage_when_stock_is_below_the_recommendation(self):
        row = self.a_positive_rbc()
        self.assertEqual(row["available_units"], 0)
        self.assertGreater(row["recommended_stock"], 4)
        self.assertTrue(row["shortage_risk"])

    def test_no_shortage_when_enough_usable_units_are_in_stock(self):
        for i in range(20):
            BloodUnit.objects.create(
                unit_code=f"S-{i}",
                blood_type="A+",
                component="RBC",
                collected_at=timezone.now() - timedelta(days=1),
                created_by=self.coordinator,
            )
        row = self.a_positive_rbc()
        self.assertEqual(row["available_units"], 20)
        self.assertFalse(row["shortage_risk"])
