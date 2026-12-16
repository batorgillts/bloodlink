import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { birthDateToISO } from "./registration";
import { BloodFields, Field, Form, Header, Notice, ResourceState, Table } from "./ui";
import { COMPONENTS, title, time, useResource } from "./viewHelpers";

const STATUS_MARK = {
  pending: "◌",
  partially_fulfilled: "◑",
  fulfilled: "●",
  cancelled: "✕",
};

function StatusLabel({ value }) {
  return (
    <span className={`status-label ${value}`}>
      <span aria-hidden="true">{STATUS_MARK[value] || "•"}</span>
      {title(value)}
    </span>
  );
}

function MatchedUnits({ event }) {
  const [expanded, setExpanded] = useState(false);
  const codes = event.matched_unit_codes ?? [];
  if (!codes.length) return "No compatible units";
  if (codes.length <= 5) return codes.join(", ");
  return <div className="audit-matched-units">
    <span>{codes.length} matched units</span>
    <button type="button" className="text-button" aria-expanded={expanded}
      aria-controls={`matched-units-${event.id}`} onClick={() => setExpanded(!expanded)}>
      {expanded ? "Hide unit codes" : "Show unit codes"}
    </button>
    {expanded && <p id={`matched-units-${event.id}`} className="audit-unit-codes">
      {codes.join(", ")}
    </p>}
  </div>;
}

function eventDetail(event) {
  if (event.event_type === "matched") {
    return <MatchedUnits event={event} />;
  }
  if (event.event_type === "reserved" || event.event_type === "released") {
    if (!event.unit) return "—";
    return event.unit_code ? `Unit ${event.unit} · ${event.unit_code}` : `Unit ${event.unit}`;
  }
  if (event.event_type === "status_changed") {
    return `${title(event.from_status) || "—"} → ${title(event.to_status)}`;
  }
  return "Request logged";
}

function HistoryEvents({ events, requestId }) {
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const totalPages = Math.max(1, Math.ceil(events.length / pageSize));
  return <div id={`request-events-${requestId}`} className="audit-events">
    <Table rows={events.slice((page - 1) * pageSize, page * pageSize)}
      empty="No request events recorded." columns={[
        ["Time", (event) => time(event.created_at)],
        ["Event", (event) => title(event.event_type)],
        ["Detail", eventDetail],
        ["Coordinator", (event) => event.actor_name || event.actor_email],
      ]} />
    {totalPages > 1 && <nav className="history-pagination" aria-label={`Events for REQ-${requestId}`}>
      <span role="status">Event page {page} of {totalPages} · {events.length} events</span>
      <div className="history-page-actions">
        <button type="button" className="secondary" disabled={page === 1}
          onClick={() => setPage(page - 1)}>Previous events</button>
        <button type="button" className="secondary" disabled={page === totalPages}
          onClick={() => setPage(page + 1)}>Next events</button>
      </div>
    </nav>}
  </div>;
}

export function RequestHistory() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [expandedId, setExpandedId] = useState(null);
  const [rangeError, setRangeError] = useState("");
  const resultsRef = useRef(null);
  const query = new URLSearchParams(search);
  if (page > 1) query.set("page", String(page));
  const resource = useResource(`/api/requests/history/${query.size ? `?${query}` : ""}`);
  const requests = resource.data?.requests ?? [];
  const pagination = resource.data?.pagination;
  const count = pagination?.count ?? requests.length;
  const totalPages = pagination?.total_pages ?? 1;

  function changePage(next) {
    setExpandedId(null);
    setPage(next);
    resultsRef.current?.scrollIntoView?.({ block: "start" });
  }

  function apply(event) {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget));
    const params = new URLSearchParams();
    for (const name of ["blood_type", "component"]) {
      if (values[name]) params.set(name, values[name]);
    }
    if (String(values.quantity || "").trim()) {
      params.set("quantity", String(Number(values.quantity)));
    }
    const fromText = String(values.logged_from || "").trim();
    const toText = String(values.logged_to || "").trim();
    if (fromText || toText) {
      const loggedFrom = birthDateToISO(fromText);
      const loggedTo = birthDateToISO(toText);
      if (!loggedFrom || !loggedTo) {
        setRangeError("Enter both a start date and an end date in MM/DD/YYYY format.");
        return;
      }
      if (loggedFrom > loggedTo) {
        setRangeError("The start date must be on or before the end date.");
        return;
      }
      params.set("logged_from", loggedFrom);
      params.set("logged_to", loggedTo);
    }
    setRangeError("");
    const nextSearch = params.size ? `?${params}` : "";
    setExpandedId(null);
    setPage(1);
    if (nextSearch === search && page === 1) resource.reload();
    setSearch(nextSearch);
  }

  return (
    <>
      <Header title="Request history">
        Trace how each blood request was logged, matched, reserved and updated.
      </Header>
      <p className="request-history-note">
        History entries are kept for traceability and cannot be edited or deleted.
      </p>
      <Form className="filters request-history-filters" onSubmit={apply}>
        <div className="request-history-type-filters">
          <BloodFields filters />
          <Field label="Quantity" name="quantity" type="number" min={1} step="1" placeholder="Any quantity" />
        </div>
        <div className="request-history-filter-row">
          <Field label="Logged from" name="logged_from" type="date" />
          <Field label="Logged to" name="logged_to" type="date" />
          <button type="submit" className="secondary">Apply filters</button>
        </div>
      </Form>
      <Notice error>{rangeError}</Notice>
      <div ref={resultsRef} className="history-results-start">
        {resource.data && <p className="muted" role="status">
          {count ? `Showing ${(page - 1) * (pagination?.page_size ?? 10) + 1}–${(page - 1) * (pagination?.page_size ?? 10) + requests.length} of ${count} requests` : "0 requests"}
        </p>}
      </div>
      <ResourceState resource={resource} />
      {resource.error && <button type="button" className="secondary" onClick={resource.reload}>Retry history</button>}
      {resource.data && requests.length === 0 && (
        <p className="empty" role="status">{resource.data.message || "No requests have been logged."}</p>
      )}
      {requests.map((request) => (
        <section className="panel audit-request" key={request.id}>
          <div className="panel-title">
            <h2><Link to={`/requests/${request.id}`}>REQ-{request.id}</Link></h2>
            <StatusLabel value={request.status} />
          </div>
          <dl className="audit-summary">
            <div><dt>Blood type</dt><dd>{request.blood_type}</dd></div>
            <div><dt>Component</dt><dd>{COMPONENTS[request.component] || title(request.component)}</dd></div>
            <div><dt>Quantity</dt><dd>{request.quantity}</dd></div>
            <div><dt>Logged</dt><dd>{time(request.logged_at)}</dd></div>
            <div><dt>Coordinator</dt><dd>{request.coordinator}</dd></div>
          </dl>
          <div className="audit-event-controls">
            <button type="button" className="secondary"
              aria-label={`${expandedId === request.id ? "Hide" : "View"} history for REQ-${request.id}`}
              aria-expanded={expandedId === request.id} aria-controls={`request-events-${request.id}`}
              onClick={() => setExpandedId(expandedId === request.id ? null : request.id)}>
              {expandedId === request.id ? "Hide history" : "View history"} ({request.events.length})
            </button>
          </div>
          {expandedId === request.id && <HistoryEvents key={request.id} requestId={request.id} events={request.events} />}
        </section>
      ))}
      {resource.data && count > 0 && <nav className="history-pagination" aria-label="Request history pages">
        <span role="status">Page {page} of {totalPages}</span>
        <div className="history-page-actions">
          <button type="button" className="secondary" disabled={page === 1}
            onClick={() => changePage(page - 1)}>Previous page</button>
          <button type="button" className="secondary" disabled={page === totalPages}
            onClick={() => changePage(page + 1)}>Next page</button>
        </div>
      </nav>}
    </>
  );
}
