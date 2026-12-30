"use client";
import React, { useState, useEffect, useRef } from "react";
import Infrastructure from "./infrastructure";
type RecordData = Record<string, any>;
const pages = [
  "Overview",
  "Meetings",
  "Calendar",
  "Files",
  "CSV import",
  "Reports",
  "Notifications",
  "Settings",
];
const date = (s: string) =>
  new Date(s).toLocaleString("en-GB", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
const inputDate = (s: string | number) => {
  const d = new Date(s);
  return new Date(+d - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
};
const bytes = (n: number) =>
  n < 1024 ? n + " B" : (n / 1024).toFixed(1) + " KiB";
function Brand() {
  return (
    <div className="brand">
      <svg viewBox="0 0 32 32" width="29" aria-hidden>
        <rect width="32" height="32" fill="#115947" rx="7" />
        <path
          d="M7 23V10l9 10 9-10v13"
          stroke="white"
          strokeWidth="3"
          fill="none"
        />
      </svg>{" "}
      MeetTheBoss
    </div>
  );
}
export default function Client({ mode }: { mode: string }) {
  const mobile = mode === "mobile",
    admin = mode === "infra",
    register = mode === "register",
    key = mobile ? "phone" : admin ? "infra" : "web";
  const [token, setToken] = useState(""),
    [me, setMe] = useState<RecordData>(),
    [tenant, choose] = useState(""),
    [page, go] = useState(mobile ? "Meetings" : "Overview");
  const [data, set] = useState<RecordData>({}),
    [edit, open] = useState<RecordData>(),
    [notice, msg] = useState(""),
    [err, fail] = useState(""),
    [pod, trace] = useState("");
  const [filter, filterBy] = useState({
      q: "",
      from: "",
      to: "",
      when: mobile ? "upcoming" : "",
    }),
    [month, monthOf] = useState(inputDate(Date.now()).slice(0, 7));
  const [result, imported] = useState<RecordData>(),
    rev = useRef(0);
  const workspace = me?.spaces.find((s: RecordData) => s.id === tenant),
    can = ["assistant", "owner"].includes(workspace?.role);
  function signout() {
    rev.current++;
    sessionStorage.removeItem(key);
    setToken("");
    setMe(undefined);
    choose("");
    set({});
    open(undefined);
    imported(undefined);
    msg("");
  }
  function change(id: string) {
    rev.current++;
    choose(id);
    sessionStorage.setItem(key + "-tenant", id);
    set({});
    open(undefined);
    imported(undefined);
    fail("");
    msg("");
  }
  useEffect(() => {
    setToken(sessionStorage.getItem(key) || "");
  }, [key]);
  async function api(
    path: string,
    method = "GET",
    body?: any,
    filename?: string,
  ) {
    const form = body instanceof FormData;
    const res = await fetch("/api/" + path, {
      method,
      headers: {
        Authorization: "Bearer " + token,
        "X-Workspace": tenant,
        ...(form ? {} : { "Content-Type": "application/json" }),
      },
      body: form ? body : JSON.stringify(body),
    });
    trace(
      [res.headers.get("X-Instance"), res.headers.get("X-Version")].join(" / "),
    );
    if (!res.ok) {
      if (res.status === 401) signout();
      throw Error(
        (await res.json().catch(() => null))?.error || "Service unavailable",
      );
    }
    if (filename) {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      return;
    }
    return res.json();
  }
  const dates = new URLSearchParams({
    from: filter.from,
    to: filter.to,
  }).toString();
  async function refresh() {
    if (!token) return;
    const current = ++rev.current;
    try {
      if (!me) {
        const u = await api("me");
        if (current !== rev.current) return;
        if (u.admin && !admin) {
          location.assign("/infra/");
          sessionStorage.setItem("infra", token);
          sessionStorage.removeItem(key);
          return;
        }
        if (admin && !u.admin) {
          signout();
          throw Error("Use the lab administrator account");
        }
        setMe(u);
        choose(
          u.spaces.find(
            (s: RecordData) => s.id === sessionStorage.getItem(key + "-tenant"),
          )?.id ||
            u.spaces[0]?.id ||
            "",
        );
        return;
      }
      if (admin) {
        const info = await api("infra");
        if (current === rev.current) set({ info });
        return;
      }
      if (!tenant) return;
      const routes: Record<string, string> = {
        settings: "settings",
        notes: "notifications",
      };
      if (["Overview", "Calendar", "Meetings", "Files"].includes(page))
        routes.rows =
          "meetings?" +
          (page === "Meetings"
            ? new URLSearchParams(filter)
            : page === "Overview"
              ? "when=upcoming"
              : "");
      if (["Overview", "Reports"].includes(page))
        routes.report = "reports?" + (page === "Reports" ? dates : "");
      if (page === "Files") routes.files = "files";
      if (page === "CSV import") routes.imports = "imports";
      const entries = await Promise.all(
        Object.entries(routes).map(async ([k, v]) => [k, await api(v)]),
      );
      if (current === rev.current) set(Object.fromEntries(entries));
    } catch (e: any) {
      if (current === rev.current) fail(e.message);
      if (!me) fail(e.message);
    }
  }
  useEffect(() => {
    refresh();
    const id = setInterval(refresh, admin ? 5000 : 3000);
    return () => {
      clearInterval(id);
      rev.current++;
    };
  }, [token, tenant, page, me, filter]);
  async function act(fn: () => Promise<void>) {
    fail("");
    msg("");
    try {
      await fn();
    } catch (e: any) {
      fail(e.message);
    }
  }
  function submit(fn: (f: FormData) => Promise<void>) {
    return (e: React.FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const f = new FormData(e.currentTarget);
      act(() => fn(f));
    };
  }
  const alerts = (
    <>
      {err && (
        <div className="error" role="alert">
          {err}
        </div>
      )}
      {notice && (
        <div role="status" className="notice">
          {notice}
        </div>
      )}
    </>
  );
  const label = mobile
    ? "Mobile client simulation"
    : admin
      ? "Infrastructure lab"
      : "Workspace lab";
  if (!token || !me)
    return (
      <main className="login">
        <section>
          <Brand />
          <p className="eyebrow">{label}</p>
          <h1>{register ? "Register an organization" : "Sign in"}</h1>
          {alerts}
          <form
            onSubmit={submit(async (f) => {
              const res = await api(
                register ? "register" : "login",
                "POST",
                Object.fromEntries(f),
              );
              sessionStorage.setItem(key, res.token);
              if (register) {
                sessionStorage.setItem("web-tenant", res.workspace);
                msg("Workspace activated in " + res.provision_ms + " ms");
              }
              setToken(res.token);
            })}
          >
            {register && (
              <>
                <label>
                  Organization
                  <input name="organization" required />
                </label>
                <label>
                  Type
                  <select name="kind">
                    {["University", "Government", "Company", "Other"].map(
                      (k) => (
                        <option key={k}>{k}</option>
                      ),
                    )}
                  </select>
                </label>
                <label>
                  Owner name
                  <input name="name" required />
                </label>
              </>
            )}
            <label>
              Email
              <input
                name="email"
                type="email"
                required
                autoComplete="username"
              />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                required
                minLength={register ? 12 : 1}
                autoComplete={register ? "new-password" : "current-password"}
              />
            </label>
            <button className="primary">
              {register ? "Create workspace" : "Sign in"}
            </button>
          </form>
          <div className="links">
            {mode === "web" && <a href="/register/">Register organization</a>}
            {mode !== "web" && <a href="/">Web sign in</a>}
            {!mobile && (
              <a href="/mobile/" target="_blank">
                Mobile simulator ↗
              </a>
            )}
            {mode === "web" && <a href="/infra/">Infrastructure</a>}
          </div>
        </section>
      </main>
    );
  const rows: RecordData[] = data.rows || [],
    notes: RecordData[] = data.notes || [],
    settings = data.settings,
    report = data.report;
  const nav = (mobile ? ["Meetings", "Notifications", "Settings"] : pages).map(
    (p) => (
      <button
        key={p}
        aria-current={page === p ? "page" : undefined}
        onClick={() => {
          go(p);
          set({});
          open(undefined);
          msg("");
          fail("");
        }}
      >
        {p}
        {p === "Notifications" && notes.length > 0 && (
          <small>{notes.length}</small>
        )}
      </button>
    ),
  );
  const logout = (
    <button
      onClick={async () => {
        try {
          await api("logout", "POST");
        } finally {
          signout();
        }
      }}
    >
      Sign out
    </button>
  );
  const picker = (
    <select
      aria-label="Workspace"
      value={tenant}
      onChange={(e) => change(e.target.value)}
    >
      {me.spaces.map((s: RecordData) => (
        <option key={s.id} value={s.id}>
          {s.name}
        </option>
      ))}
    </select>
  );
  const dateFields = (
    <div className="row">
      {(["from", "to"] as const).map((k) => (
        <label key={k}>
          {k === "from" ? "From" : "Through"}
          <input
            type="date"
            value={filter[k]}
            onChange={(e) => filterBy({ ...filter, [k]: e.target.value })}
          />
        </label>
      ))}
    </div>
  );
  function storage(s: RecordData) {
    return (
      <section>
        <h2>Workspace storage</h2>
        <progress value={s.used} max={s.quota} />
        <p>
          {bytes(s.used)} used of {bytes(s.quota)} · {bytes(s.quota - s.used)}{" "}
          available
        </p>
      </section>
    );
  }
  function table(items: RecordData[]) {
    return (
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Meeting</th>
              <th>Starts</th>
              <th>Location</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {items.map((m) => (
              <tr key={m.id}>
                <td>
                  <button className="link" onClick={() => open(m)}>
                    {m.title}
                  </button>
                </td>
                <td>{date(m.start_time)}</td>
                <td>{m.location}</td>
                <td>{m.phase}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!items.length && <p>No matching meetings.</p>}
      </div>
    );
  }
  const canEdit = can && edit?.status !== "cancelled";
  const notifications = (n: number) => (
    <section>
      <h2>Workspace activity</h2>
      {notes.slice(0, n).map((v) => (
        <article key={v.id}>
          <small>{date(v.created)}</small>
          <div>{v.message}</div>
        </article>
      ))}
      {!notes.length && <p>No notifications yet.</p>}
    </section>
  );
  return (
    <div className={admin ? "admin" : mobile ? "phone" : "shell"}>
      {admin ? (
        <>
          <header>
            <Brand />
            {logout}
          </header>
          {alerts}
          <Infrastructure info={data.info} pod={pod} />
        </>
      ) : (
        <>
          <aside>
            <Brand />
            {mobile && <strong>Mobile client simulation</strong>}
            {picker}
            <nav>{nav}</nav>
            {!mobile && (
              <a href="/mobile/" target="_blank">
                Mobile simulator ↗
              </a>
            )}
            <footer>
              {me.name} · {workspace?.role}
              {logout}
            </footer>
          </aside>
          <main>
            <header>
              <div>
                <p className="eyebrow">{workspace?.name}</p>
                <h1>
                  {mobile && page === "Meetings" ? "Upcoming meetings" : page}
                </h1>
              </div>
              {can && ["Overview", "Meetings", "Calendar"].includes(page) && (
                <button className="primary" onClick={() => open({})}>
                  New meeting
                </button>
              )}
            </header>
            {alerts}
            {!settings ? (
              <p>Loading workspace…</p>
            ) : (
              <>
                {report && (
                  <>
                    {page === "Reports" && (
                      <div className="row">
                        {dateFields}
                        <button
                          onClick={() =>
                            act(() =>
                              api(
                                "reports?format=csv&" + dates,
                                "GET",
                                undefined,
                                "report.csv",
                              ),
                            )
                          }
                        >
                          Export CSV
                        </button>
                      </div>
                    )}
                    <section className="stats">
                      {Object.entries(report.counts).map(([k, v]) => (
                        <div key={k}>
                          <small>
                            {k === "people" ? "Unique participants" : k}
                          </small>
                          <b>{String(v)}</b>
                        </div>
                      ))}
                    </section>
                  </>
                )}
                {page === "Overview" && (
                  <>
                    <section>
                      <h2>Next meetings</h2>
                      {table(rows.slice(0, 5))}
                    </section>
                    <div className="split">
                      {notifications(3)}
                      {storage(settings.storage)}
                    </div>
                  </>
                )}
                {page === "Meetings" && (
                  <>
                    <div className="row">
                      <label>
                        Search
                        <input
                          type="search"
                          placeholder="Title or description"
                          value={filter.q}
                          onChange={(e) =>
                            filterBy({ ...filter, q: e.target.value })
                          }
                        />
                      </label>
                      {!mobile && (
                        <>
                          <label>
                            Time
                            <select
                              value={filter.when}
                              onChange={(e) =>
                                filterBy({ ...filter, when: e.target.value })
                              }
                            >
                              <option value="">All meetings</option>
                              <option value="upcoming">Upcoming</option>
                              <option value="past">Past</option>
                              <option value="cancelled">Cancelled</option>
                            </select>
                          </label>
                          {dateFields}
                        </>
                      )}
                    </div>
                    {mobile
                      ? rows.map((m) => (
                          <article key={m.id}>
                            <small>
                              {date(m.start_time)} · {m.location}
                            </small>
                            <button className="link" onClick={() => open(m)}>
                              {m.title}
                            </button>
                          </article>
                        ))
                      : table(rows)}
                    {mobile && !rows.length && <p>No upcoming meetings.</p>}
                  </>
                )}
                {page === "Calendar" && (
                  <>
                    <label>
                      Month
                      <input
                        type="month"
                        value={month}
                        onChange={(e) => monthOf(e.target.value)}
                      />
                    </label>
                    <div className="calendar">
                      {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map(
                        (d) => (
                          <small key={d}>{d}</small>
                        ),
                      )}
                      {month &&
                        Array.from(
                          {
                            length: new Date(
                              +month.slice(0, 4),
                              +month.slice(5),
                              0,
                            ).getDate(),
                          },
                          (_, i) => (
                            <div
                              key={i}
                              style={
                                i === 0
                                  ? {
                                      gridColumnStart:
                                        new Date(month + "-01T12:00").getDay() +
                                        1,
                                    }
                                  : {}
                              }
                            >
                              {i + 1}
                              {rows
                                .filter(
                                  (m) =>
                                    inputDate(m.start_time).slice(0, 10) ===
                                    month +
                                      "-" +
                                      String(i + 1).padStart(2, "0"),
                                )
                                .map((m) => (
                                  <button
                                    className="link"
                                    key={m.id}
                                    onClick={() => open(m)}
                                  >
                                    {m.title}
                                  </button>
                                ))}
                            </div>
                          ),
                        )}
                    </div>
                  </>
                )}
                {page === "Files" && data.files && (
                  <>
                    {storage(data.files.storage)}
                    {can && (
                      <form
                        className="row"
                        onSubmit={submit(async (f) => {
                          await api("files", "POST", f);
                          msg("Uploaded");
                          refresh();
                        })}
                      >
                        <label>
                          Meeting
                          <select name="meeting_id" required>
                            {rows.map((m) => (
                              <option key={m.id} value={m.id}>
                                {m.title}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label>
                          Attachment
                          <input type="file" name="file" required />
                        </label>
                        <button className="primary">Upload</button>
                      </form>
                    )}
                    {data.files.items.map((f: RecordData) => (
                      <article key={f.id} className="row">
                        <button
                          className="link"
                          onClick={() =>
                            act(() =>
                              api("files/" + f.id, "GET", undefined, f.name),
                            )
                          }
                        >
                          {f.name}
                        </button>
                        <span>
                          {f.title} · {bytes(f.size)}
                        </span>
                        {can && (
                          <button
                            onClick={() =>
                              act(async () => {
                                if (confirm("Delete this attachment?")) {
                                  await api("files/" + f.id, "DELETE");
                                  refresh();
                                }
                              })
                            }
                          >
                            Delete
                          </button>
                        )}
                      </article>
                    ))}
                  </>
                )}
                {page === "Reports" && report && (
                  <>
                    <section>
                      <h2>Meetings per month</h2>
                      {report.months.map((m: RecordData) => (
                        <div className="bar" key={m.month}>
                          <span>{m.month}</span>
                          <progress
                            value={m.meetings}
                            max={Math.max(
                              ...report.months.map(
                                (x: RecordData) => x.meetings,
                              ),
                            )}
                          />
                          {m.meetings}
                        </div>
                      ))}
                      <p>
                        Dates use UTC. Participation counts include repeat
                        participants and cancelled events.
                      </p>
                    </section>
                    {storage(report.storage)}
                  </>
                )}
                {page === "CSV import" && (
                  <section>
                    <h2>Import meetings</h2>
                    <p>
                      Use RFC 3339 timestamps. Duplicate titles at the same
                      start time are skipped.
                    </p>
                    <a href="/mixed.csv">Mixed sample</a> ·{" "}
                    <a href="/valid.csv">Valid sample</a>
                    {can ? (
                      <form
                        onSubmit={submit(async (f) => {
                          imported(await api("imports", "POST", f));
                          refresh();
                        })}
                      >
                        <input type="file" name="file" required accept=".csv" />
                        <button>Import CSV</button>
                      </form>
                    ) : (
                      <p>Only owners and assistants may import.</p>
                    )}
                    {result && (
                      <article>
                        {result.accepted} accepted · {result.rejected} rejected
                        · {result.elapsed_ms} ms
                        {result.errors.map((x: RecordData) => (
                          <div key={x.row}>
                            Row {x.row} · {x.reason}
                          </div>
                        ))}
                      </article>
                    )}
                    <h2>Import history</h2>
                    {data.imports?.map((x: RecordData) => (
                      <article key={x.created}>
                        {date(x.created)} · {x.accepted} accepted · {x.rejected}{" "}
                        rejected
                      </article>
                    ))}
                  </section>
                )}
                {page === "Notifications" && notifications(100)}
                {page === "Settings" && (
                  <>
                    <section>
                      <h2>Workspace defaults</h2>
                      <p>
                        {settings.settings.timezone} ·{" "}
                        {settings.settings.reminder_minutes} minute reminder
                        preference
                      </p>
                      <h2>Members</h2>
                      {workspace?.role === "owner" && (
                        <form
                          className="row"
                          onSubmit={submit(async (f) => {
                            await api("members", "POST", Object.fromEntries(f));
                            refresh();
                          })}
                        >
                          <label>
                            Existing account
                            <input type="email" name="email" required />
                          </label>
                          <select name="role" aria-label="Role">
                            <option>member</option>
                            <option>assistant</option>
                            <option>executive</option>
                          </select>
                          <button>Add member</button>
                        </form>
                      )}
                      {settings.members.map((m: RecordData) => (
                        <article key={m.id}>
                          {m.name} · {m.email} · {m.role}
                        </article>
                      ))}
                    </section>
                    {storage(settings.storage)}
                  </>
                )}
              </>
            )}
            <small className="trace">Last API response · {pod}</small>
          </main>
          {edit && (
            <div className="veil">
              <section role="dialog" aria-modal="true" aria-label="Meeting">
                <header>
                  <h2>{edit.id ? "Meeting details" : "New meeting"}</h2>
                  <button
                    onClick={() => {
                      open(undefined);
                      fail("");
                    }}
                  >
                    Close
                  </button>
                </header>
                {err && <div className="error">{err}</div>}
                <form
                  onSubmit={submit(async (f) => {
                    const body = {
                      ...Object.fromEntries(f),
                      participants: f.getAll("participants"),
                      start_time: new Date(
                        String(f.get("start_time")),
                      ).toISOString(),
                      end_time: new Date(
                        String(f.get("end_time")),
                      ).toISOString(),
                    };
                    await api(
                      "meetings" + (edit.id ? "/" + edit.id : ""),
                      edit.id ? "PUT" : "POST",
                      body,
                    );
                    open(undefined);
                    msg("Meeting saved");
                    refresh();
                  })}
                >
                  <fieldset disabled={!canEdit}>
                    <label>
                      Title
                      <input
                        required
                        name="title"
                        maxLength={180}
                        defaultValue={edit.title}
                      />
                    </label>
                    <div className="row">
                      {["start_time", "end_time"].map((k, i) => (
                        <label key={k}>
                          {i ? "Ends" : "Starts"}
                          <input
                            type="datetime-local"
                            required
                            name={k}
                            defaultValue={inputDate(
                              edit[k] || Date.now() + 3600000 * (i + 1),
                            )}
                          />
                        </label>
                      ))}
                    </div>
                    <label>
                      Location
                      <input name="location" defaultValue={edit.location} />
                    </label>
                    <label>
                      Description
                      <textarea
                        name="description"
                        defaultValue={edit.description}
                      />
                    </label>
                    <label>
                      Participants
                      <select
                        name="participants"
                        multiple
                        defaultValue={edit.participants || []}
                      >
                        {settings?.members.map((m: RecordData) => (
                          <option key={m.id} value={m.id}>
                            {m.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  </fieldset>
                  {edit.id && (
                    <small>
                      {edit.organizer_name} · {edit.phase}
                    </small>
                  )}
                  {canEdit && (
                    <div className="row">
                      <button className="primary">Save meeting</button>
                      {edit.id && (
                        <button
                          type="button"
                          onClick={() =>
                            act(async () => {
                              if (confirm("Cancel this meeting?")) {
                                await api("meetings/" + edit.id, "DELETE");
                                open(undefined);
                                refresh();
                              }
                            })
                          }
                        >
                          Cancel meeting
                        </button>
                      )}
                    </div>
                  )}
                </form>
              </section>
            </div>
          )}
        </>
      )}
    </div>
  );
}
