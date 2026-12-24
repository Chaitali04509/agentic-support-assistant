import { useCallback, useEffect, useState } from "react";
import { api, type Ticket } from "./api/client";
import { TicketView } from "./components/TicketView";

const STATUS_LABEL: Record<Ticket["status"], string> = {
  open: "Open",
  awaiting_approval: "Needs approval",
  resolved: "Resolved",
};

export default function App() {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [reviewer, setReviewer] = useState(() => localStorage.getItem("reviewer") ?? "");
  const [error, setError] = useState<string | null>(null);

  const loadTickets = useCallback(() => {
    api
      .tickets()
      .then((t) => {
        setTickets(t);
        setSelected((s) => s ?? t[0]?.id ?? null);
      })
      .catch((e) => setError(e.message));
  }, []);

  useEffect(loadTickets, [loadTickets]);
  useEffect(() => localStorage.setItem("reviewer", reviewer), [reviewer]);

  return (
    <div className="app">
      <nav className="sidebar">
        <div className="brand">Support Assistant</div>
        <label className="reviewer">
          Reviewer
          <input value={reviewer} placeholder="Your name" onChange={(e) => setReviewer(e.target.value)} />
        </label>
        {error && <p className="error">{error}</p>}
        <ul>
          {tickets.map((t) => (
            <li key={t.id} className={t.id === selected ? "active" : ""} onClick={() => setSelected(t.id)}>
              <div className="subject">{t.subject}</div>
              <div className="muted small">
                {t.customer.name} · <span className={`badge ${t.status}`}>{STATUS_LABEL[t.status]}</span>
              </div>
            </li>
          ))}
        </ul>
      </nav>
      <main>
        {selected ? (
          <TicketView key={selected} ticketId={selected} reviewer={reviewer} onChanged={loadTickets} />
        ) : (
          <p className="muted">No tickets yet.</p>
        )}
      </main>
    </div>
  );
}
