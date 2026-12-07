import { useCallback, useEffect, useState } from "react";
import { api, Decision, LoanApplication, LoanStatus, WorkflowEvent } from "./api";

const money = (n: number) => n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

const STATUS_LABEL: Record<LoanStatus, string> = {
  SUBMITTED: "Submitted",
  UNDER_REVIEW: "Under review",
  PENDING_APPROVAL: "Pending approval",
  NEEDS_INFO: "Needs info",
  APPROVED: "Approved",
  REJECTED: "Rejected",
};

function StatusBadge({ status }: { status: LoanStatus }) {
  return <span className={`badge badge-${status.toLowerCase()}`}>{STATUS_LABEL[status]}</span>;
}

export default function App() {
  const [apps, setApps] = useState<LoanApplication[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const list = await api.list();
      setApps(list);
      setSelectedId((cur) => cur ?? list[0]?.id ?? null);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const selected = apps.find((a) => a.id === selectedId) ?? null;
  const pending = apps.filter((a) => a.status === "PENDING_APPROVAL").length;

  return (
    <div className="layout">
      <header>
        <h1>LoanFlow AI</h1>
        <p className="muted">AI-assisted loan review · human-in-the-loop approval</p>
        <div className="stats">
          <span>{apps.length} applications</span>
          <span>{pending} awaiting decision</span>
        </div>
      </header>

      {error && <div className="error">API error: {error}</div>}

      <main>
        <section className="list">
          {apps.map((a) => (
            <button
              key={a.id}
              className={`row ${a.id === selectedId ? "active" : ""}`}
              onClick={() => setSelectedId(a.id)}
            >
              <div>
                <strong>{a.applicant_name}</strong>
                <div className="muted">
                  {money(a.loan_amount)} · {a.purpose}
                </div>
              </div>
              <StatusBadge status={a.status} />
            </button>
          ))}
        </section>

        {selected ? (
          <Detail key={selected.id} app={selected} onChange={refresh} onError={setError} />
        ) : (
          <section className="detail muted">Select an application</section>
        )}
      </main>
    </div>
  );
}

function Detail({
  app,
  onChange,
  onError,
}: {
  app: LoanApplication;
  onChange: () => Promise<void>;
  onError: (msg: string) => void;
}) {
  const [events, setEvents] = useState<WorkflowEvent[]>([]);
  const [busy, setBusy] = useState(false);
  const [reviewer, setReviewer] = useState("ops-reviewer");

  useEffect(() => {
    api.events(app.id).then(setEvents).catch((e) => onError(e.message));
  }, [app.id, app.status, onError]);

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await fn();
      await onChange();
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const rec = app.recommendation;
  const canReview = app.status === "SUBMITTED" || app.status === "UNDER_REVIEW";
  const canDecide = app.status === "PENDING_APPROVAL";
  const decide = (d: Decision) => run(() => api.decide(app.id, d, reviewer));

  return (
    <section className="detail">
      <div className="detail-head">
        <h2>{app.applicant_name}</h2>
        <StatusBadge status={app.status} />
      </div>

      <dl className="facts">
        <dt>Amount</dt>
        <dd>{money(app.loan_amount)}</dd>
        <dt>Term</dt>
        <dd>{app.term_months} months</dd>
        <dt>Annual income</dt>
        <dd>{money(app.annual_income)}</dd>
        <dt>Monthly debt</dt>
        <dd>{money(app.monthly_debt)}</dd>
        <dt>Credit score</dt>
        <dd>{app.credit_score}</dd>
        <dt>Documents</dt>
        <dd>{app.documents.join(", ") || "none"}</dd>
      </dl>

      {canReview && (
        <button className="primary" disabled={busy} onClick={() => run(() => api.review(app.id))}>
          {busy ? "Reviewing…" : "Run AI review"}
        </button>
      )}

      {rec && (
        <div className={`recommendation rec-${rec.decision.toLowerCase()}`}>
          <h3>
            Agent recommends: {rec.decision.replace("_", " ")}{" "}
            <span className="muted">({Math.round(rec.confidence * 100)}% confidence)</span>
          </h3>
          <ul>
            {rec.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          {rec.requires_human && <p className="flag">Flagged for careful human review</p>}
          {app.status === "NEEDS_INFO" && rec.missing_documents.length > 0 && (
            <button
              disabled={busy}
              onClick={() => run(() => api.addDocuments(app.id, rec.missing_documents))}
            >
              Simulate upload: {rec.missing_documents.join(", ")}
            </button>
          )}
        </div>
      )}

      {canDecide && (
        <div className="decision">
          <label>
            Reviewer <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
          </label>
          <div className="buttons">
            <button className="approve" disabled={busy || !reviewer} onClick={() => decide("APPROVE")}>
              Approve
            </button>
            <button className="reject" disabled={busy || !reviewer} onClick={() => decide("REJECT")}>
              Reject
            </button>
            <button disabled={busy || !reviewer} onClick={() => decide("NEEDS_INFO")}>
              Request info
            </button>
          </div>
        </div>
      )}

      {app.decided_by && <p className="muted">Decided by {app.decided_by}</p>}

      <h3>Audit trail</h3>
      <ol className="timeline">
        {events.map((e) => (
          <li key={e.id}>
            <span className="muted">{new Date(e.timestamp).toLocaleTimeString()}</span>{" "}
            <strong>{e.type.replace(/_/g, " ")}</strong> by {e.actor}
            {"from" in e.data && (
              <span className="muted">
                {" "}
                ({String(e.data.from)} → {String(e.data.to)})
              </span>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
