import { afterEach, expect, test, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { WeeklyDemandForecast } from "./WeeklyDemandForecast";

const response = (data) => Promise.resolve({
  ok: true,
  status: 200,
  json: () => Promise.resolve(data),
});

const makeHistory = (multiplier) => Array.from({ length: 12 }, (_, index) => {
  const week = new Date(Date.UTC(2026, 0, 5 + index * 7)).toISOString().slice(0, 10);
  return { week_start: week, quantity: (index + 1) * multiplier };
});

const readyForecast = {
  week_start: "2026-03-30",
  week_end: "2026-04-05",
  history_weeks_used: 12,
  minimum_history_weeks: 4,
  history_status: "ready",
  predictions: [
    { blood_type: "A+", component: "RBC", history: makeHistory(1), predicted_demand: 13 },
    { blood_type: "O+", component: "RBC", history: makeHistory(2), predicted_demand: 26 },
    { blood_type: "A+", component: "PLASMA", history: makeHistory(0.5), predicted_demand: 5 },
    { blood_type: "O-", component: "PLASMA", history: makeHistory(0.85), predicted_demand: 8.5 },
  ],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("filters the forecast by blood type and component, including All aggregation", async () => {
  const fetch = vi.fn(() => response(readyForecast));
  vi.stubGlobal("fetch", fetch);

  render(<WeeklyDemandForecast />);

  expect(await screen.findByText(/Forecast for Mar 30, 2026–Apr 5, 2026/)).toBeInTheDocument();
  expect(screen.getByText("13 units")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: /A\+ · Red blood cells weekly demand history and forecast/ })).toBeInTheDocument();
  expect(fetch).toHaveBeenCalledWith(
    "http://localhost:8000/api/forecast/weekly/",
    expect.objectContaining({ method: "GET" }),
  );

  const bloodType = screen.getByRole("combobox", { name: "Blood type" });
  const component = screen.getByRole("combobox", { name: "Component" });
  expect(screen.getByRole("option", { name: "All blood types" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "All components" })).toBeInTheDocument();

  fireEvent.change(bloodType, { target: { value: "all" } });
  expect(screen.getByText("39 units")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: /All blood types · Red blood cells weekly demand history and forecast/ })).toBeInTheDocument();

  fireEvent.change(component, { target: { value: "all" } });
  expect(screen.getByText("52.5 units")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: /All blood types · All components weekly demand history and forecast/ })).toBeInTheDocument();

  fireEvent.change(bloodType, { target: { value: "O-" } });
  fireEvent.change(component, { target: { value: "PLASMA" } });
  expect(screen.getByText("8.5 units")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: /O- · Plasma weekly demand history and forecast/ })).toBeInTheDocument();
  expect(document.querySelector(".demand-forecast-point")).toBeInTheDocument();
  expect(document.querySelector(".legend-prediction")).toBeInTheDocument();
});

test("shows an insufficient-history message instead of drawing a forecast", async () => {
  vi.stubGlobal("fetch", vi.fn(() => response({
    ...readyForecast,
    history_weeks_used: 3,
    history_status: "insufficient_history",
    predictions: readyForecast.predictions.map((row) => ({ ...row, predicted_demand: null })),
  })));

  render(<WeeklyDemandForecast />);

  expect(await screen.findByText(
    "Not enough completed history to forecast. 3 of 4 required weeks available.",
  )).toHaveAttribute("role", "status");
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
});
