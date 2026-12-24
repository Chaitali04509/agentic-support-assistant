import { useState } from "react";
import { api, type Action } from "../api/client";

const LABELS: Record<Action["type"], string> = {
  send_reply: "Send reply",
  refund: "Refund",
  cancel_order: "Cancel order",
};

function describe(a: Action): string {
  if (a.type === "refund") return `$${Number(a.payload.amount).toFixed(2)} on order #${a.payload.order_id}`;
  if (a.type === "cancel_order") return `Order #${a.payload.order_id}`;
  return "";
}

interface Props {
  action: Action;
  reviewer: string;
  onDecided: () => void;
}

export function ActionCard({ action, reviewer, onDecided }: Props) {
  const [message, setMessage] = useState(String(action.payload.message ?? ""));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pending = action.status === "pending";

  async function decide(approve: boolean) {
    if (!reviewer.trim()) {
      setError("Enter your name as reviewer first.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (approve) {
        const edited = action.type === "send_reply" && message !== action.payload.message ? message : undefined;
        await api.approve(action.id, reviewer, edited);
      } else {
        await api.reject(action.id, reviewer);
      }
      onDecided();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`card action ${action.status}`}>
      <div className="action-head">
        <strong>{LABELS[action.type]}</strong> <span className="muted">{describe(action)}</span>
        <span className={`badge ${action.status}`}>{action.status}</span>
      </div>
      <p className="rationale">{action.rationale}</p>

      {action.type === "send_reply" &&
        (pending ? (
          <textarea value={message} onChange={(e) => setMessage(e.target.value)} rows={8} />
        ) : (
          <pre className="reply">{String(action.payload.message)}</pre>
        ))}

      {pending ? (
        <div className="buttons">
          <button className="primary" disabled={busy} onClick={() => decide(true)}>
            Approve{action.type === "send_reply" ? " & send" : ""}
          </button>
          <button disabled={busy} onClick={() => decide(false)}>
            Reject
          </button>
        </div>
      ) : (
        <p className="muted small">
          {action.result} — {action.decided_by}
        </p>
      )}
      {error && <p className="error">{error}</p>}
    </div>
  );
}
