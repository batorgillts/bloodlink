import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "./App";

const response = (data, status = 200) =>
  Promise.resolve({
    ok: status < 400,
    status,
    json: () => Promise.resolve(data),
  });

const audit = {
  message: "",
  requests: [
    {
      id: 3,
      blood_type: "O-",
      component: "RBC",
      quantity: 2,
      status: "fulfilled",
      logged_at: "2026-11-02T15:04:00Z",
      logged_by: 1,
      coordinator: "Ava Chen",
      events: [
        {
          id: 1,
          event_type: "logged",
          from_status: "",
          to_status: "pending",
          unit: null,
          unit_code: "",
          matched_unit_codes: [],
          created_at: "2026-11-02T15:04:00Z",
          actor: 1,
          actor_email: "coord@example.com",
          actor_name: "Ava Chen",
        },
        {
          id: 2,
          event_type: "matched",
          from_status: "",
          to_status: "",
          unit: null,
          unit_code: "",
          matched_unit_codes: ["US20-A", "US20-O"],
          created_at: "2026-11-02T15:10:00Z",
          actor: 1,
          actor_email: "coord@example.com",
          actor_name: "Ava Chen",
        },
        {
          id: 3,
          event_type: "reserved",
          from_status: "",
          to_status: "",
          unit: 9,
          unit_code: "US20-A",
          matched_unit_codes: [],
          created_at: "2026-11-02T15:12:00Z",
          actor: 1,
          actor_email: "coord@example.com",
          actor_name: "Ava Chen",
        },
        {
          id: 4,
          event_type: "status_changed",
          from_status: "pending",
          to_status: "fulfilled",
          unit: null,
          unit_code: "",
          matched_unit_codes: [],
          created_at: "2026-11-02T15:12:00Z",
          actor: 1,
          actor_email: "coord@example.com",
          actor_name: "Ava Chen",
        },
      ],
    },
  ],
};

function login(role = "coordinator") {
  localStorage.setItem("access", "test-access");
  localStorage.setItem(
    "bloodlink-user",
    JSON.stringify({ email: "test@example.com", role }),
  );
}

beforeEach(() => {
  localStorage.clear();
  window.history.replaceState({}, "", "/login");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("request history shows the audit trail and filters by logged date", async () => {
  login();
  window.history.replaceState({}, "", "/request-history");
  const fetch = vi.fn((url) =>
    response(String(url).includes("logged_from")
      ? { message: "No requests found for this period", requests: [] }
      : audit),
  );
  vi.stubGlobal("fetch", fetch);
  render(<App />);

  expect(await screen.findByRole("heading", { name: "Request history" })).toBeInTheDocument();
  expect(screen.getByText("History entries are kept for traceability and cannot be edited or deleted.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "REQ-3" })).toHaveAttribute("href", "/requests/3");
  expect(screen.getByText("Ava Chen", { selector: "dd" })).toBeInTheDocument();
  expect(screen.getByText("Red blood cells", { selector: "dd" })).toBeInTheDocument();
  expect(screen.getByText("Fulfilled", { exact: false, selector: ".status-label" })).toBeInTheDocument();
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "View history for REQ-3" }));
  expect(screen.getByText("US20-A, US20-O")).toBeInTheDocument();
  expect(screen.getByText("Unit 9 · US20-A")).toBeInTheDocument();
  expect(screen.getByText("Pending → Fulfilled")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /edit|delete/i })).not.toBeInTheDocument();

  fireEvent.change(screen.getByLabelText("Logged from"), { target: { value: "11/01/2026" } });
  fireEvent.change(screen.getByLabelText("Logged to"), { target: { value: "11/30/2026" } });
  fireEvent.submit(screen.getByRole("button", { name: "Apply filters" }).closest("form"));

  expect(await screen.findByText("No requests found for this period")).toBeInTheDocument();
  const filtered = fetch.mock.calls.map(([url]) => String(url)).find((url) => url.includes("logged_from"));
  expect(filtered).toContain("logged_from=2026-11-01");
  expect(filtered).toContain("logged_to=2026-11-30");
});

test.each([
  ["Blood type", "A+", "blood_type"],
  ["Component", "PLASMA", "component"],
  ["Quantity", "2", "quantity"],
])("request history filters by %s without requiring dates", async (label, value, parameter) => {
  login();
  window.history.replaceState({}, "", "/request-history");
  const fetch = vi.fn(() => response(audit));
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  await screen.findByRole("link", { name: "REQ-3" });

  expect(screen.getByRole("combobox", { name: "Blood type" })).toHaveValue("");
  expect(screen.getByRole("combobox", { name: "Component" })).toHaveValue("");
  expect(screen.getByLabelText("Quantity")).toHaveAttribute("inputmode", "numeric");
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.submit(screen.getByRole("button", { name: "Apply filters" }).closest("form"));

  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
  const params = new URL(String(fetch.mock.calls[1][0]), "http://localhost").searchParams;
  expect(Object.fromEntries(params)).toEqual({ [parameter]: value });
});

test("request history combines all filters and clearing them restores the full history", async () => {
  login();
  window.history.replaceState({}, "", "/request-history");
  const fetch = vi.fn((url) => response(String(url).includes("?")
    ? { message: "No requests match these filters.", requests: [] }
    : audit));
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  await screen.findByRole("link", { name: "REQ-3" });

  const values = {
    "Blood type": "AB+",
    Component: "PLATELETS",
    Quantity: "4",
    "Logged from": "11/01/2026",
    "Logged to": "11/30/2026",
  };
  for (const [label, value] of Object.entries(values)) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
  fireEvent.submit(screen.getByRole("button", { name: "Apply filters" }).closest("form"));

  expect(await screen.findByText("No requests match these filters.")).toBeInTheDocument();
  expect(screen.queryByText("No requests have been logged.")).not.toBeInTheDocument();
  const params = new URL(String(fetch.mock.calls.at(-1)[0]), "http://localhost").searchParams;
  expect(Object.fromEntries(params)).toEqual({
    blood_type: "AB+", component: "PLATELETS", quantity: "4",
    logged_from: "2026-11-01", logged_to: "2026-11-30",
  });

  for (const label of Object.keys(values)) {
    fireEvent.change(screen.getByLabelText(label), { target: { value: "" } });
  }
  fireEvent.submit(screen.getByRole("button", { name: "Apply filters" }).closest("form"));
  expect(await screen.findByRole("link", { name: "REQ-3" })).toBeInTheDocument();
  expect(String(fetch.mock.calls.at(-1)[0])).toMatch(/\/api\/requests\/history\/$/);
});

test.each([
  ["0", "Enter a value of 1 or greater."],
  ["-2", "Enter a value of 1 or greater."],
  ["1.5", "Enter a whole number."],
  ["abc", "Enter a valid number."],
])("request history rejects invalid quantity %s before fetching", async (value, message) => {
  login();
  window.history.replaceState({}, "", "/request-history");
  const fetch = vi.fn(() => response(audit));
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  await screen.findByRole("link", { name: "REQ-3" });

  fireEvent.change(screen.getByLabelText("Quantity"), { target: { value } });
  fireEvent.submit(screen.getByRole("button", { name: "Apply filters" }).closest("form"));
  expect(screen.getByText(message)).toBeInTheDocument();
  expect(screen.getByLabelText("Quantity")).toHaveAttribute("aria-invalid", "true");
  expect(fetch).toHaveBeenCalledTimes(1);
});

test("a donor cannot open request history", () => {
  login("donor");
  window.history.replaceState({}, "", "/request-history");
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  expect(screen.getByRole("heading", { name: "You do not have access" })).toBeInTheDocument();
  expect(fetch).not.toHaveBeenCalled();
});

test("history pages preserve filters, reset to page one on apply, and discard expanded events", async () => {
  login();
  window.history.replaceState({}, "", "/request-history");
  const fetch = vi.fn((url) => {
    const params = new URL(String(url), "http://localhost").searchParams;
    const page = Number(params.get("page") || 1);
    const row = { ...audit.requests[0], id: page === 1 ? 3 : 4 };
    return response({ message: "", requests: [row], pagination: { page, page_size: 10, count: 11, total_pages: 2 } });
  });
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  await screen.findByRole("link", { name: "REQ-3" });
  expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Blood type"), { target: { value: "O-" } });
  fireEvent.submit(screen.getByRole("button", { name: "Apply filters" }).closest("form"));
  await screen.findByRole("link", { name: "REQ-3" });
  fireEvent.click(screen.getByRole("button", { name: "View history for REQ-3" }));
  expect(screen.getByRole("table")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Next page" }));
  await screen.findByRole("link", { name: "REQ-4" });
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
  expect(new URL(String(fetch.mock.calls.at(-1)[0]), "http://localhost").searchParams.get("blood_type")).toBe("O-");
  expect(new URL(String(fetch.mock.calls.at(-1)[0]), "http://localhost").searchParams.get("page")).toBe("2");

  // Reapplying unchanged filters must still leave page two.
  fireEvent.submit(screen.getByRole("button", { name: "Apply filters" }).closest("form"));
  await screen.findByRole("link", { name: "REQ-3" });
  expect(new URL(String(fetch.mock.calls.at(-1)[0]), "http://localhost").searchParams.has("page")).toBe(false);
  expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
});

test("only one history is mounted and large event lists are paged", async () => {
  login();
  window.history.replaceState({}, "", "/request-history");
  const events = Array.from({ length: 25 }, (_, i) => ({
    ...audit.requests[0].events[0], id: i + 100, actor_name: `Event actor ${i + 1}`,
  }));
  vi.stubGlobal("fetch", vi.fn(() => response({ ...audit, requests: [
    { ...audit.requests[0], events }, { ...audit.requests[0], id: 4 },
  ] })));
  render(<App />);
  await screen.findByRole("link", { name: "REQ-3" });
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "View history for REQ-3" }));
  expect(screen.getAllByRole("row")).toHaveLength(21);
  expect(screen.queryByText("Event actor 21")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Next events" }));
  expect(screen.getAllByRole("row")).toHaveLength(6);
  expect(screen.getByText("Event actor 25")).toBeInTheDocument();
  expect(screen.queryByText("Event actor 1", { exact: true })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Previous events" }));
  expect(screen.getByText("Event actor 1", { exact: true })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "View history for REQ-4" }));
  expect(screen.getAllByRole("table")).toHaveLength(1);
  expect(screen.queryByText("Event actor 1", { exact: true })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "View history for REQ-3" })).toHaveAttribute("aria-expanded", "false");
  fireEvent.click(screen.getByRole("button", { name: "Hide history for REQ-4" }));
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
});

test("large matched-unit lists are only mounted when explicitly expanded", async () => {
  login();
  window.history.replaceState({}, "", "/request-history");
  const codes = Array.from({ length: 136 }, (_, i) => `UNIT-${String(i + 1).padStart(4, "0")}`);
  vi.stubGlobal("fetch", vi.fn(() => response({ ...audit, requests: [{
    ...audit.requests[0], events: [{ ...audit.requests[0].events[1], matched_unit_codes: codes }],
  }] })));
  render(<App />);
  await screen.findByRole("link", { name: "REQ-3" });
  fireEvent.click(screen.getByRole("button", { name: "View history for REQ-3" }));
  expect(screen.getByText("136 matched units")).toBeInTheDocument();
  expect(screen.queryByText(/UNIT-0136/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Show unit codes" }));
  expect(screen.getByText(codes.join(", "))).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Hide unit codes" }));
  expect(screen.queryByText(/UNIT-0136/)).not.toBeInTheDocument();
});

test("a failed history page can be retried", async () => {
  login();
  window.history.replaceState({}, "", "/request-history");
  const fetch = vi.fn().mockImplementationOnce(() => response({ detail: "Temporarily unavailable" }, 503))
    .mockImplementation(() => response(audit));
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Retry history" }));
  expect(await screen.findByRole("link", { name: "REQ-3" })).toBeInTheDocument();
});
