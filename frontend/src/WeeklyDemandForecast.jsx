import { useState } from "react";
import { Field, ResourceState } from "./ui";
import { BLOOD, COMPONENTS, date, useResource } from "./viewHelpers";
import "./weekly-demand-forecast.css";

const componentLabel = (component) =>
  component === "all" ? "All components" : COMPONENTS[component] ?? component;

const seriesLabel = ({ blood_type, component }) =>
  `${blood_type === "all" ? "All blood types" : blood_type} · ${componentLabel(component)}`;

function aggregateSeries(rows, bloodType, component) {
  const matching = rows.filter(
    (row) =>
      (bloodType === "all" || row.blood_type === bloodType) &&
      (component === "all" || row.component === component),
  );
  if (!matching.length) return null;

  const historyLength = Math.max(...matching.map((row) => row.history?.length ?? 0));
  const history = Array.from({ length: historyLength }, (_, index) => {
    const points = matching
      .map((row) => row.history?.[index])
      .filter((point) => point && point.quantity !== null && point.quantity !== undefined);
    return {
      week_start: points[0]?.week_start ?? matching[0].history?.[index]?.week_start,
      quantity: points.length ? points.reduce((sum, point) => sum + point.quantity, 0) : null,
    };
  });
  const forecastValues = matching
    .map((row) => row.predicted_demand)
    .filter((value) => value !== null && value !== undefined);

  return {
    blood_type: bloodType,
    component,
    history,
    predicted_demand: forecastValues.length
      ? forecastValues.reduce((sum, value) => sum + value, 0)
      : null,
  };
}

const compactDate = (value) =>
  value
    ? new Date(`${value}T12:00:00`).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
      })
    : "";

const formatUnits = (value) => Number(value.toFixed(2)).toString();

function DemandChart({ row, weekStart, weekEnd }) {
  const history = row.history ?? [];
  const historyPoints = history
    .map((point, index) => ({ ...point, index }))
    .filter((point) => point.quantity !== null && point.quantity !== undefined);
  const forecastIndex = history.length;
  const values = [
    ...historyPoints.map((point) => point.quantity),
    row.predicted_demand,
  ];
  const max = Math.max(1, ...values);
  const width = 1000;
  const height = 210;
  const left = 62;
  const right = 26;
  const top = 16;
  const bottom = 162;
  const plotWidth = width - left - right;
  const plotHeight = bottom - top;
  const x = (index) => left + (plotWidth * index) / Math.max(forecastIndex, 1);
  const y = (value) => bottom - (plotHeight * value) / max;
  const historyPath = historyPoints
    .map((point, index) => `${index ? "L" : "M"} ${x(point.index)} ${y(point.quantity)}`)
    .join(" ");
  const lastPoint = historyPoints.at(-1);
  const xLabels = new Map();
  if (historyPoints.length) {
    const first = historyPoints[0];
    const middle = historyPoints[Math.floor((historyPoints.length - 1) / 2)];
    xLabels.set(first.index, first.week_start);
    xLabels.set(middle.index, middle.week_start);
  }
  xLabels.set(forecastIndex, weekStart);

  return (
    <svg
      className="demand-chart"
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={`${seriesLabel(row)} weekly demand history and forecast`}
    >
      <title>{`${seriesLabel(row)} weekly requested units and forecast`}</title>
      <desc>
        {`Historical weekly quantities: ${historyPoints.map((point) => `${date(point.week_start)}: ${point.quantity} units`).join("; ")}. Forecast for ${date(weekStart)} through ${date(weekEnd)}: ${formatUnits(row.predicted_demand)} units.`}
      </desc>
      {[0, max / 2, max].map((tick) => (
        <g key={tick} className="demand-chart-grid">
          <line x1={left} x2={width - right} y1={y(tick)} y2={y(tick)} />
          <text x={left - 12} y={y(tick) + 4} textAnchor="end">
            {Number(tick.toFixed(1))}
          </text>
        </g>
      ))}
      <path className="demand-history-line" d={historyPath} />
      {lastPoint && (
        <line
          className="demand-forecast-connector"
          x1={x(lastPoint.index)}
          y1={y(lastPoint.quantity)}
          x2={x(forecastIndex)}
          y2={y(row.predicted_demand)}
        />
      )}
      {historyPoints.map((point) => (
        <circle
          key={point.week_start}
          className="demand-history-point"
          cx={x(point.index)}
          cy={y(point.quantity)}
          r="4"
        >
          <title>{`${date(point.week_start)}: ${formatUnits(point.quantity)} units`}</title>
        </circle>
      ))}
      <circle
        className="demand-forecast-point"
        cx={x(forecastIndex)}
        cy={y(row.predicted_demand)}
        r="6"
      >
        <title>{`${date(weekStart)}–${date(weekEnd)} forecast: ${formatUnits(row.predicted_demand)} units`}</title>
      </circle>
      {[...xLabels.entries()].map(([index, week]) => (
        <text
          key={`${index}-${week}`}
          className={index === forecastIndex ? "demand-forecast-label" : ""}
          x={x(index)}
          y={height - 8}
          textAnchor={index === 0 ? "start" : index === forecastIndex ? "end" : "middle"}
        >
          {compactDate(week)}
        </text>
      ))}
    </svg>
  );
}

export function WeeklyDemandForecast() {
  const resource = useResource("/api/forecast/weekly/");
  const [bloodType, setBloodType] = useState("A+");
  const [component, setComponent] = useState("RBC");
  const data = resource.data;
  const rows = data?.predictions ?? [];
  const selected = aggregateSeries(rows, bloodType, component);

  return (
    <section className="panel weekly-demand-forecast" aria-labelledby="weekly-demand-heading">
      <div className="panel-title forecast-panel-heading">
        <div>
          <h2 id="weekly-demand-heading">Weekly demand forecast</h2>
          <p className="muted">Completed weekly requests and forecast demand by blood type and component.</p>
        </div>
        <div className="forecast-filters" aria-label="Forecast filters">
          <Field
            label="Blood type"
            name="forecast_blood_type"
            defaultValue={bloodType}
            options={[["all", "All blood types"], ...BLOOD.map((value) => [value, value])]}
            onChange={(event) => setBloodType(event.target.value)}
          />
          <Field
            label="Component"
            name="forecast_component"
            defaultValue={component}
            options={[["all", "All components"], ...Object.entries(COMPONENTS)]}
            onChange={(event) => setComponent(event.target.value)}
          />
        </div>
      </div>

      <div className="forecast-content">
        <ResourceState resource={resource} />
        {data?.history_status === "insufficient_history" ? (
          <p className="forecast-status insufficient" role="status">
            Not enough completed history to forecast. {data.history_weeks_used} of {data.minimum_history_weeks} required weeks available.
          </p>
        ) : data && !selected ? (
          <p className="forecast-status insufficient" role="status">
            No forecast series is available for this selection.
          </p>
        ) : data && selected?.predicted_demand == null ? (
          <p className="forecast-status insufficient" role="status">
            No forecast is available for this selection yet.
          </p>
        ) : data ? (
          <>
            <div className="forecast-meta">
              <p className="forecast-status" role="status">
                Using {data.history_weeks_used} completed {data.history_weeks_used === 1 ? "week" : "weeks"}
                {data.history_status === "limited_history" ? "; fewer than 12 weeks are available." : " of history."}
              </p>
              <div className="forecast-legend" aria-label="Chart legend">
                <span><i className="legend-history" />Historical demand</span>
                <span><i className="legend-prediction" />Forecast</span>
              </div>
            </div>
            <p className="forecast-result">
              Forecast for {date(data.week_start)}–{date(data.week_end)}: <strong>{formatUnits(selected.predicted_demand)} units</strong>
              <span className="forecast-series-label">{seriesLabel(selected)}</span>
            </p>
            <DemandChart row={selected} weekStart={data.week_start} weekEnd={data.week_end} />
          </>
        ) : null}
      </div>
    </section>
  );
}
