import { useCallback, useEffect, useState } from "react";
import { api, type Churn, type Order, type TicketDetail } from "../api/client";
import { ActionCard } from "./ActionCard";
import { AgentTrace } from "./AgentTrace";

interface Props {
  ticketId: number;
  reviewer: string;
  onChanged: () => void;
}

export function TicketView({ ticketId, reviewer, onChanged }: Props) {
  const [ticket, setTicket] = useState<TicketDetail | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [churn, setChurn] = useState<Churn | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const t = await api.ticket(ticketId);
    setTicket(t);
    const [o, c] = await Promise.all([api.orders(t.customer_id), api.churn(t.customer_id)]);
    setOrders(o);
    setChurn(c);
  }, [ticketId]);

  useEffect(() => {
    setError(null);
    load().catch((e) => setError(e.message));
  }, [load]);

  async function runAgent() {
    setRunning(true);
    setError(null);
    try {
      await api.runAgent(ticketId);
      await load();
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRunning(false);
    }
  }

  const refresh = () => {
    load();
    onChanged();
  };

  if (!ticket) return <div className="detail">{error ?? "Loading…"}</div>;
  const c = ticket.customer;

  return (
    <div className="detail">
      <header className="detail-head">
        <div>
          <h2>{ticket.subject}</h2>
          <p className="muted">
            {c.name} &lt;{c.email}&gt; · {new Date(ticket.created_at).toLocaleString()}
          </p>
        </div>
        <button className="primary" onClick={runAgent} disabled={running}>
          {running ? "Agent working…" : ticket.runs.length ? "Run agent again" : "Run agent"}
        </button>
      </header>
      {error && <p className="error">{error}</p>}

      <div className="columns">
        <section>
          <div className="card">
            <p className="body">{ticket.body}</p>
          </div>

          <h3>Proposed actions</h3>
          {ticket.actions.length === 0 && <p className="muted">Run the agent to get proposals.</p>}
          {[...ticket.actions].reverse().map((a) => (
            <ActionCard key={`${a.id}-${a.status}`} action={a} reviewer={reviewer} onDecided={refresh} />
          ))}

          {ticket.runs.length > 0 && <h3>Agent activity</h3>}
          {[...ticket.runs].reverse().map((r) => (
            <AgentTrace key={r.id} run={r} />
          ))}
        </section>

        <aside>
          <div className="card">
            <h4>Customer</h4>
            <dl>
              <dt>Plan</dt>
              <dd>{c.plan}</dd>
              <dt>Tenure</dt>
              <dd>{c.tenure_months} months</dd>
              <dt>Spend</dt>
              <dd>${Number(c.monthly_spend).toFixed(0)}/mo</dd>
              <dt>Tickets (90d)</dt>
              <dd>{c.tickets_last_90d}</dd>
            </dl>
            {churn && (
              <p>
                Churn risk <span className={`badge risk-${churn.risk}`}>{churn.risk}</span>{" "}
                <span className="muted small">
                  {(churn.probability * 100).toFixed(0)}% · {churn.source}
                </span>
              </p>
            )}
          </div>
          <div className="card">
            <h4>Orders</h4>
            {orders.map((o) => (
              <div key={o.id} className="order">
                <div>
                  #{o.id} {o.item}
                </div>
                <div className="muted small">
                  ${Number(o.total).toFixed(2)} · {o.status}
                  {Number(o.refunded_amount) > 0 && ` · refunded $${Number(o.refunded_amount).toFixed(2)}`}
                </div>
              </div>
            ))}
          </div>
        </aside>
      </div>
    </div>
  );
}
