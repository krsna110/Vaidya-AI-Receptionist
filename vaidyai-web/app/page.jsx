"use client";
import { useEffect, useState } from "react";

const DAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

const LEAD_PRESETS = [
  { label: "Same day", days: 0 },
  { label: "3 days", days: 3 },
  { label: "1 week", days: 7 },
  { label: "2 weeks", days: 14 },
  { label: "1 month", days: 30 },
];

export default function Research() {
  const [data, setData] = useState(null);
  const [days, setDays] = useState(7);
  const [day, setDay] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("/research/metrics")
      .then((r) => {
        if (!r.ok) throw Error("Research data unavailable");
        return r.json();
      })
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  let probability = null;
  let bucket = 0;
  let leadWeight = 0;
  let dayWeight = 0;

  if (data) {
    const m = data.weights;
    bucket = m.lead_upper_bounds.findIndex((v) => days <= v);
    if (bucket < 0) bucket = m.lead_coefficients.length - 1;
    leadWeight = m.lead_coefficients[bucket];
    dayWeight = m.weekday_coefficients[day];
    probability = 1 / (1 + Math.exp(-(m.intercept + leadWeight + dayWeight)));
  }

  const pct = probability !== null ? 100 * probability : 0;
  const riskTier =
    pct >= 28 ? "elevated" : pct >= 20 ? "moderate" : "low";
  const riskLabel =
    pct >= 28
      ? "Extra 2-day reminder"
      : pct >= 20
        ? "Standard reminder"
        : "Low no-show risk";

  const ringRadius = 46;
  const ringCircumference = 2 * Math.PI * ringRadius;
  const ringOffset = ringCircumference * (1 - Math.min(1, pct / 100));

  return (
    <>
      <header>
        <div className="wrap top">
          <a className="brand" href="/chat">
            <span className="mark" aria-hidden="true">✳</span>Vaidya<span className="brand-dot">.</span>
          </a>
          <nav aria-label="Main navigation">
            <a href="/chat">Reception</a>
            <a href="/admin">Staff desk</a>
            <a aria-current="page" href="/lab/">Research lab</a>
          </nav>
        </div>
      </header>

      <main className="wrap">
        <div className="staff-hero">
          <p className="kicker">APPLIED AI · EVALUATION &amp; CALIBRATION</p>
          <h1>Research lab.</h1>
        </div>

        {error && <p role="alert">{error}</p>}
        {!data && !error && <p className="hint">Loading evaluation results…</p>}

        {data && (
          <>
            <section className="lab-simulator">
              <div className="lab-sim-controls">
                <p className="kicker">INTERACTIVE ESTIMATOR</p>
                <h2>No-show reminder simulator</h2>
                <p className="hint" style={{ marginBottom: "1rem" }}>
                  Explore how scheduling lead time and visit weekday shift the logistic regression estimate. Bookings at or above 28% trigger an extra 2-day reminder when consented.
                </p>

                <div className="lab-presets" role="group" aria-label="Lead time presets">
                  {LEAD_PRESETS.map((p) => (
                    <button
                      key={p.days}
                      type="button"
                      className={"filter-chip" + (days === p.days ? " active" : "")}
                      onClick={() => setDays(p.days)}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>

                <label>
                  Days between booking and visit · <strong>{days} {days === 1 ? "day" : "days"}</strong>
                  <input
                    type="range"
                    min="0"
                    max="90"
                    value={days}
                    onChange={(e) => setDays(+e.target.value)}
                  />
                </label>

                <div style={{ marginTop: "0.75rem" }}>
                  <span className="hint" style={{ display: "block", marginBottom: "0.4rem" }}>Visit weekday</span>
                  <div className="slot-pills" role="group" aria-label="Visit weekday">
                    {DAYS.map((d, i) => (
                      <button
                        key={d}
                        type="button"
                        className={"slot-pill" + (day === i ? " active" : "")}
                        onClick={() => setDay(i)}
                        aria-pressed={day === i}
                      >
                        {d.slice(0, 3)}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <div className={"lab-gauge-card risk-" + riskTier}>
                <svg className="gauge-ring" viewBox="0 0 112 112" aria-hidden="true">
                  <circle className="gauge-track" cx="56" cy="56" r={ringRadius} />
                  <circle
                    className="gauge-fill"
                    cx="56"
                    cy="56"
                    r={ringRadius}
                    strokeDasharray={ringCircumference}
                    strokeDashoffset={ringOffset}
                  />
                  <text x="56" y="59" textAnchor="middle" className="gauge-text">
                    {pct.toFixed(1)}%
                  </text>
                </svg>
                <span className={"status-pill status-" + (riskTier === "elevated" ? "missed" : riskTier === "moderate" ? "waiting" : "confirmed")}>
                  {riskLabel}
                </span>
                <div className="weight-breakdown">
                  <span>Intercept: {data.weights.intercept.toFixed(3)}</span>
                  <span>Lead bucket: {leadWeight >= 0 ? "+" : ""}{leadWeight.toFixed(3)}</span>
                  <span>{DAYS[day]}: {dayWeight >= 0 ? "+" : ""}{dayWeight.toFixed(3)}</span>
                </div>
                <p className="hint">
                  Administrative research estimate only. Trained on Brazilian clinic visits; not a clinical risk score.
                </p>
              </div>
            </section>

            <div className="overview-grid">
              <section>
                <p className="kicker">NO-SHOW MODEL</p>
                <h2>Time-split evaluation</h2>
                <div className="metrics" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                  {[
                    ["Held-out visits", data.model.test.toLocaleString()],
                    ["Model ROC AUC", data.model.model.roc_auc.toFixed(3)],
                    ["Baseline ROC AUC", data.model.prevalence_baseline.roc_auc.toFixed(3)],
                  ].map(([k, v]) => (
                    <div className="metric" key={k}>
                      {k}
                      <strong>{v}</strong>
                    </div>
                  ))}
                </div>
                <div className="lab-bars">
                  <div className="bar-row">
                    <span>Logistic model</span>
                    <progress max="1" value={data.model.model.roc_auc} />
                    <strong>{data.model.model.roc_auc.toFixed(3)}</strong>
                  </div>
                  <div className="bar-row">
                    <span>Baseline</span>
                    <progress max="1" value={data.model.prevalence_baseline.roc_auc} />
                    <strong>{data.model.prevalence_baseline.roc_auc.toFixed(3)}</strong>
                  </div>
                </div>
                <p className="hint" style={{ marginTop: "0.75rem" }}>
                  <a href="https://www.kaggle.com/datasets/joniarroba/noshowappointments" target="_blank" rel="noreferrer">
                    Original Kaggle dataset ↗
                  </a>
                </p>
              </section>

              <section>
                <p className="kicker">CONVERSATIONAL FLOW</p>
                <h2>Synthetic booking replay</h2>
                <div className="metrics" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                  <div className="metric">
                    Completed
                    <strong>
                      {Object.values(data.booking.by_language).reduce(
                        (n, v) => n + v.successful,
                        0,
                      )}{" "}
                      /{" "}
                      {Object.values(data.booking.by_language).reduce(
                        (n, v) => n + v.conversations,
                        0,
                      )}
                    </strong>
                  </div>
                  <div className="metric">
                    Median turn
                    <strong>{data.booking.median_turn_ms} ms</strong>
                  </div>
                  <div className="metric">
                    P95 turn
                    <strong>{data.booking.p95_turn_ms} ms</strong>
                  </div>
                </div>
                <p className="hint">
                  Evaluated across {data.booking.turns} API-handler turns in English, Hindi, and Hinglish using structured synthetic fixtures.
                </p>
              </section>
            </div>

            <section>
              <p className="kicker">MULTILINGUAL INTENT ROUTING</p>
              <h2>Reception language tests</h2>
              <p className="hint" style={{ marginBottom: "1rem" }}>
                Authored intent corpus ({Object.values(data.routing.by_language).reduce((n, v) => n + v.total, 0)} examples). Compares the current multilingual router against the earlier baseline.
              </p>
              <div className="metrics">
                {Object.entries(data.routing.by_language).map(([k, v]) => {
                  const acc = Math.round((v.correct * 100) / v.total);
                  const baseAcc = Math.round((v.baseline_correct * 100) / v.total);
                  return (
                    <div key={k} className="metric">
                      {k.toUpperCase()}
                      <strong>{v.correct} / {v.total} ({acc}%)</strong>
                      <progress max={v.total} value={v.correct} style={{ width: "100%", marginTop: "0.5rem", accentColor: "#125541" }} />
                      <span className="hint" style={{ display: "block" }}>
                        Baseline: {v.baseline_correct}/{v.total} ({baseAcc}%)
                      </span>
                    </div>
                  );
                })}
              </div>
            </section>
          </>
        )}
      </main>

      <footer className="wrap">
        <span>Vaidya Clinic · Pune</span>
        <span>Reproducible offline evaluation · Synthetic benchmarks</span>
      </footer>
    </>
  );
}
