"""Small, explainable demand model: one Poisson regression shared by all 24 series.

Each row is (blood type, component, week). Features use only weeks that were already
complete at that point, so nothing from the predicted week leaks into training.
"""

from scipy.stats import poisson
from sklearn.linear_model import PoissonRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from config.choices import BloodType, Component

LAGS = 4  # weeks of direct history each row needs
WINDOW = 12  # weeks averaged for the long-run level
MIN_TRAIN_WEEKS = 8  # below this, use the plain average instead of the model
ALPHA = 0.01  # chosen by chronological backtest (see evaluate_forecast)
BACKTEST_WEEKS = 8  # recent weeks used to pick the method
SERVICE_LEVEL = 0.9  # "units to keep on hand" covers demand 9 weeks out of 10


def features(series, t, blood_type, component):
    """Inputs for predicting week t, using only weeks before t."""
    past = series[max(0, t - WINDOW) : t]
    last = series[t - LAGS : t]
    return [
        *reversed(last),  # last week, 2 weeks ago, 3 weeks ago, 4 weeks ago
        sum(last) / LAGS,
        sum(past) / len(past),
        *(1.0 if component == c else 0.0 for c in Component.values),
        *(1.0 if blood_type == b else 0.0 for b in BloodType.values),
    ]


def recent_mean(series):
    past = series[-WINDOW:]
    return sum(past) / len(past) if past else 0.0


def fit(all_series):
    """all_series: {(blood_type, component): [weekly units, oldest first]}, equal lengths."""
    rows, targets = [], []
    for (blood_type, component), series in all_series.items():
        for t in range(LAGS, len(series)):
            rows.append(features(series, t, blood_type, component))
            targets.append(series[t])
    model = make_pipeline(StandardScaler(), PoissonRegressor(alpha=ALPHA, max_iter=1000))
    return model.fit(rows, targets)


def average_forecast(all_series):
    return {key: recent_mean(series) for key, series in all_series.items()}


def regression_forecast(all_series):
    weeks = len(next(iter(all_series.values())))
    fitted = fit(all_series)
    keys = list(all_series)
    rows = [features(all_series[k], weeks, *k) for k in keys]
    return {k: float(v) for k, v in zip(keys, fitted.predict(rows), strict=True)}


METHODS = {"poisson_regression": regression_forecast, "recent_average": average_forecast}


def backtest(all_series, test_weeks=BACKTEST_WEEKS):
    """Mean absolute error of each method on the last test_weeks, trained only on earlier weeks."""
    weeks = len(next(iter(all_series.values()), []))
    start = max(MIN_TRAIN_WEEKS, weeks - test_weeks)
    errors = dict.fromkeys(METHODS, 0.0)
    cells = 0
    for t in range(start, weeks):
        history = {key: series[:t] for key, series in all_series.items()}
        for name, method in METHODS.items():
            predicted = method(history)
            errors[name] += sum(abs(predicted[k] - s[t]) for k, s in all_series.items())
        cells += len(all_series)
    return {name: total / cells for name, total in errors.items()} if cells else {}


def forecast(all_series):
    """Predict next week with whichever method had the lower recent backtest error.

    Returns (predictions, method name, backtest errors). The regression has to earn its place:
    if it does not beat the plain 12-week average on recent weeks, the average is served.
    """
    scores = backtest(all_series)
    if not scores:
        return average_forecast(all_series), "recent_average", {}
    best = min(scores, key=scores.get)
    return METHODS[best](all_series), best, scores


def upper_bound(expected):
    """Demand that is not exceeded with SERVICE_LEVEL probability (Poisson assumption)."""
    return int(poisson.ppf(SERVICE_LEVEL, max(expected, 1e-9)))


# features uses only series that were already complete at that point,
# so nothing from the predicted week leaks into training.
