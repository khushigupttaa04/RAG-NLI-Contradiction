import { useEffect, useState } from "react";

const api = async (url, opt) => {
  let r;
  try { r = await fetch(url, opt); } catch { throw Object.assign(new Error("unreachable"), { status: 0 }); }
  if (!r.ok) throw Object.assign(new Error("HTTP " + r.status), { status: r.status });
  return r.json();
};
// Dates are shown in US Eastern time, so a 31 December evening tweet does not appear as 1 January.
const day = (d) => (d ? new Date(d).toLocaleDateString("en-CA", { timeZone: "America/New_York" }) : "");
const why = (e) => (e.status === 0 ? "Cannot reach the API. Is Docker running?" : `The API returned an error (${e.message}).`);

// Sample flag in the agreed /flags format. Used only while /flags is not live. Not a real person's statement.
const MOCK_FLAGS = [{
  flag_id: 17, profile_id: "example_member",
  new: { source_id: "1600000000000000001", text: "SAMPLE: Raising the gas tax is the right move.", posted_at: "2022-06-01T14:00:00Z" },
  earlier: { source_id: "1200000000000000002", text: "SAMPLE: I will never support raising the gas tax.", posted_at: "2019-09-12T10:30:00Z" },
  days_apart: 993, similarity: 0.71, label: "contradiction",
  probs: { entailment: 0.01, neutral: 0.04, contradiction: 0.95 }, confidence: 0.95,
  status: "unreviewed", created_at: "2026-12-06T10:30:00Z", reviewed_at: null,
}];

function Profiles({ open }) {
  const [q, setQ] = useState("");
  const [party, setParty] = useState("");
  const [items, setItems] = useState([]);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    setLoading(true);
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    if (party) p.set("party", party);
    api("/profiles?" + p).then((d) => { setItems(d); setErr(""); }).catch((e) => setErr(why(e))).finally(() => setLoading(false));
  }, [q, party, tick]);
  return (
    <div>
      <div className="bar">
        <input placeholder="Search name…" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={party} onChange={(e) => setParty(e.target.value)}>
          <option value="">All parties</option><option value="R">Republican</option>
          <option value="D">Democrat</option><option value="I">Independent</option>
        </select>
        <span>{items.length} profiles</span>
      </div>
      {loading && !err && <p>Loading…</p>}
      {err && <p className="err">{err} <button className="back" onClick={() => setTick((t) => t + 1)}>Retry</button></p>}
      <div className="grid">
        {items.map((p) => (
          <button key={p.profile_id} className={"card p" + p.party} onClick={() => open(p.profile_id)}>
            <b>{p.name}</b>
            <span><i className={"pill p" + p.party}>{p.party}</i> {p.chamber}</span>
            <span>{Number(p.statements).toLocaleString()} statements</span>
            <small>{day(p.first_post)} to {day(p.last_post)}</small>
          </button>
        ))}
      </div>
    </div>
  );
}

function Profile({ id, back }) {
  const [info, setInfo] = useState(null);
  const [items, setItems] = useState([]);
  const [monthly, setMonthly] = useState([]);
  const [total, setTotal] = useState(0);
  const [err, setErr] = useState("");
  const load = (offset) =>
    api(`/profiles/${id}/timeline?limit=30&offset=${offset}`)
      .then((d) => {
        setItems((old) => (offset ? [...old, ...d.items] : d.items));
        setTotal(d.total);
        if (!offset) setMonthly(d.monthly);
      })
      .catch((e) => setErr(why(e)));
  useEffect(() => {
    setErr("");
    api(`/profiles/${id}`).then(setInfo).catch((e) => setErr(e.status === 404 ? "Profile not found." : why(e)));
    load(0);
  }, [id]);
  const max = Math.max(1, ...monthly.map((m) => m.count));
  return (
    <div>
      <button className="back" onClick={back}>← All profiles</button>
      {err && <p className="err">{err} <button className="back" onClick={() => { setErr(""); load(0); }}>Retry</button></p>}
      {info && <h2>{info.name} <small>({info.party} · {info.chamber})</small></h2>}
      <p>Statements per month</p>
      <div className="chart">
        {monthly.map((m) => <div key={m.month} title={`${m.month}: ${m.count}`} style={{ height: (m.count / max) * 100 + "%" }} />)}
      </div>
      <h3>Timeline ({total.toLocaleString()} statements, newest first)</h3>
      {items.map((s) => (
        <div className="post" key={s.source_id}><small>{day(s.posted_at)}</small><p>{s.text}</p></div>
      ))}
      {items.length < total && <button className="back" onClick={() => load(items.length)}>Load more</button>}
    </div>
  );
}

function FlagCard({ f, review }) {
  const label = f.status === "confirmed" ? "Confirmed contradiction" : f.status === "dismissed" ? "Dismissed" : "Possible contradiction";
  return (
    <div className={"flag " + f.status}>
      <div className="head"><b>{f.profile_id}</b><span className={"tag " + f.status}>{label}</span></div>
      <div className="pair">
        <div className="earlier"><small>EARLIER · {day(f.earlier.posted_at)}</small><p>{f.earlier.text}</p></div>
        <div className="newer"><small>NEW · {day(f.new.posted_at)}</small><p>{f.new.text}</p></div>
      </div>
      <div className="meta">
        {f.days_apart} days apart · similarity {Number(f.similarity).toFixed(2)} · confidence {Math.round(f.confidence * 100)}%
      </div>
      {f.status === "unreviewed" && (
        <div className="actions">
          <button onClick={() => review(f, "confirmed")}>Confirm</button>
          <button className="ghost" onClick={() => review(f, "dismissed")}>Dismiss</button>
        </div>
      )}
    </div>
  );
}

function Flags() {
  const [status, setStatus] = useState("unreviewed");
  const [minConf, setMinConf] = useState(0.9);
  const [data, setData] = useState({ total: 0, items: [] });
  const [mock, setMock] = useState(false);
  const [err, setErr] = useState("");
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const p = new URLSearchParams({ limit: "50", min_confidence: String(minConf) });
    if (status) p.set("status", status);
    setErr("");
    api("/flags?" + p).then((d) => { setData(d); setMock(false); }).catch((e) => {
      if (e.status !== 404) { setErr(why(e)); return; }
      const items = MOCK_FLAGS.filter((f) => (!status || f.status === status) && f.confidence >= minConf);
      setData({ total: items.length, items });
      setMock(true);
    });
  }, [status, minConf, tick]);
  const review = async (f, s) => {
    let upd;
    if (mock) upd = { ...f, status: s, reviewed_at: new Date().toISOString() };
    else {
      try {
        upd = await api(`/flags/${f.flag_id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: s }) });
      } catch (e) { alert("Could not save the decision. " + why(e)); return; }
    }
    setData((d) => ({ ...d, items: d.items.map((x) => (x.flag_id === f.flag_id ? upd : x)) }));
  };
  return (
    <div>
      <div className="bar">
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="unreviewed">Unreviewed</option><option value="confirmed">Confirmed</option>
          <option value="dismissed">Dismissed</option><option value="">All</option>
        </select>
        <label>Min confidence <input type="number" step="0.01" min="0" max="1" value={minConf} onChange={(e) => setMinConf(Number(e.target.value))} style={{ width: 80 }} /></label>
        <span>{data.total} flags</span>
      </div>
      {mock && <p className="warn">Showing sample data: /flags is not live yet.</p>}
      {err && <p className="err">{err} <button className="back" onClick={() => setTick((t) => t + 1)}>Retry</button></p>}
      {!err && data.items.length === 0 && <p>No flags match these filters.</p>}
      {data.items.map((f) => <FlagCard key={f.flag_id} f={f} review={review} />)}
    </div>
  );
}

export default function App() {
  const [view, setView] = useState({ page: "profiles" });
  const go = (page) => setView({ page });
  return (
    <>
      <header>
        <h1>Contradiction Dashboard</h1>
        <nav>
          <button className={view.page !== "flags" ? "on" : ""} onClick={() => go("profiles")}>Profiles</button>
          <button className={view.page === "flags" ? "on" : ""} onClick={() => go("flags")}>Flagged pairs</button>
        </nav>
      </header>
      <main>
        {view.page === "profiles" && <Profiles open={(id) => setView({ page: "profile", id })} />}
        {view.page === "profile" && <Profile id={view.id} back={() => go("profiles")} />}
        {view.page === "flags" && <Flags />}
      </main>
    </>
  );
}
