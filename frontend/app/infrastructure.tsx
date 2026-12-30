"use client";
type Row = Record<string, any>;
const display = (n: any, unit = "") =>
  typeof n === "number" ? Number(n.toFixed(2)) + unit : "Pending";
const age = (s: string) =>
  Math.max(0, Math.round((Date.now() - Date.parse(s)) / 1000)) + " s";
function Stats({ fields }: { fields: Row }) {
  return (
    <section className="stats">
      {Object.entries(fields).map(([label, value]) => (
        <div key={label}>
          <small>{label}</small>
          <b>{value}</b>
        </div>
      ))}
    </section>
  );
}
export default function Infrastructure({
  info,
  pod,
}: {
  info?: Row;
  pod: string;
}) {
  const s = info?.state,
    t = info?.totals;
  const pods: Row[] = s?.pods || [],
    nodes: Row[] = s?.nodes || [];
  return (
    <>
      <header>
        <div>
          <p className="eyebrow">
            Local simulation · {s?.cluster || "Waiting for observer"}
          </p>
          <h1>Infrastructure</h1>
        </div>
        <a href="/grafana/" target="_blank">
          Grafana ↗
        </a>
      </header>
      <p>
        Latest response from <strong>{pod || "pending"}</strong> ·{" "}
        {s?.at
          ? "Observed " + new Date(s.at).toLocaleTimeString()
          : "Metrics unavailable"}
      </p>
      <section className="flow">
        <div>Client</div>
        <span>→</span>
        <div>Traefik ingress</div>
        <span>→</span>
        <div>Backend Service</div>
        <span>→</span>
        <div className="podlist">
          {pods.map((p) => (
            <strong
              className={pod.split(" / ")[0] === p.name ? "hit" : ""}
              key={p.name}
            >
              {p.name} · {p.ready ? "ready" : "pending"}
            </strong>
          ))}
          {!pods.length && "Pending"}
        </div>
        <span>→</span>
        <div>
          PostgreSQL
          <br />
          Private S3
        </div>
      </section>
      <p>
        A pod runs one API copy. Traefik uses the Service’s ready endpoints to
        distribute calls. The highlighted pod answered the last request. Each
        copy reads the same records.
      </p>
      <Stats
        fields={{
          Nodes: display(s?.nodes?.length),
          Running: s?.pods
            ? pods.filter((p) => p.phase === "Running").length
            : "Pending",
          Replicas: display(s?.current),
          Desired: display(s?.desired),
          "HPA limits": s?.min ? s.min + " – " + s.max : "Unavailable",
          "CPU / target":
            display(s?.utilization, "%") + " / " + display(s?.target, "%"),
        }}
      />
      <section>
        <h2>Backend pods</h2>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Name",
                  "Node",
                  "Ready",
                  "Restarts",
                  "Age",
                  "CPU",
                  "Memory",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {pods.map((p) => (
                <tr key={p.name}>
                  <td>{p.name}</td>
                  <td>{p.node}</td>
                  <td>{p.ready ? "Yes" : p.phase || "Pending"}</td>
                  <td>{display(p.restarts)}</td>
                  <td>{age(p.created)}</td>
                  <td>{display(p.cpu, "m")}</td>
                  <td>{display(p.memory, " MiB")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          When a pod disappears, the Deployment’s ReplicaSet starts another
          copy. Readiness checks keep new pods out of rotation until the
          database responds.
        </p>
      </section>
      <h2>API traffic · last minute</h2>
      <Stats
        fields={{
          "Requests / s": display(s?.rps),
          Mean: display(s?.avg, " ms"),
          "P95 estimate": display(s?.p95, " ms"),
          "HTTP errors": display(s?.errors, "%"),
          "Active tenants": display(t?.tenants),
          Meetings: display(t?.meetings),
          "Stored bytes": display(t?.bytes),
        }}
      />
      <div className="split">
        <section>
          <h2>Scaling events</h2>
          <p>
            The autoscaler compares average CPU to each pod’s request. Sustained
            demand can add copies. Downscaling waits for a quiet window.
          </p>
          {s?.events?.map((e: Row, i: number) => (
            <article key={i}>
              <small>{dateText(e.time)}</small>
              <div>{e.message}</div>
            </article>
          )) || "Pending"}
        </section>
        <section>
          <h2>Nodes</h2>
          {nodes.map((n) => (
            <article key={n.name}>
              <b>{n.name}</b>
              <div>
                {n.ready
                  ? "Ready"
                  : n.status === "Unknown"
                    ? "Unknown"
                    : "Not ready"}{" "}
                · {display(n.cpu, "m")} · {display(n.memory, " MiB")}
              </div>
            </article>
          ))}
          <p>
            These nodes share one physical computer. Node measurements can
            overlap.
          </p>
        </section>
      </div>
    </>
  );
}
function dateText(s: string) {
  return new Date(s).toLocaleString();
}
