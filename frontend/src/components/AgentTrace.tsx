import type { AgentRun } from "../api/client";

export function AgentTrace({ run }: { run: AgentRun }) {
  return (
    <details className="card trace" open={run.status === "failed"}>
      <summary>
        Agent run #{run.id} · <span className={`badge ${run.status}`}>{run.status}</span>{" "}
        <span className="muted small">
          {run.steps.filter((s) => s.type === "tool").length} tool calls · {run.input_tokens + run.output_tokens} tokens
        </span>
      </summary>
      {run.summary && <p className="summary">{run.summary}</p>}
      <ol className="steps">
        {run.steps.map((s, i) =>
          s.type === "tool" ? (
            <li key={i} className={s.is_error ? "error" : ""}>
              <code>{s.name}</code>
              <span className="muted small"> {JSON.stringify(s.input)}</span>
              <pre>{JSON.stringify(s.output, null, 2)}</pre>
            </li>
          ) : (
            <li key={i} className="thought">
              {s.text}
            </li>
          ),
        )}
      </ol>
    </details>
  );
}
