import { ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";

import { fetchHealth, type HealthResponse } from "../api/health";
import { StatusCard } from "../components/StatusCard";

export function Dashboard() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;

    fetchHealth()
      .then((response) => {
        if (isMounted) {
          setHealth(response);
        }
      })
      .catch((unknownError: unknown) => {
        if (isMounted) {
          setError(unknownError instanceof Error ? unknownError.message : "Unknown health error");
        }
      });

    return () => {
      isMounted = false;
    };
  }, []);

  return (
    <main className="dashboard-shell">
      <header className="hero">
        <div className="hero__icon" aria-hidden="true">
          <ShieldCheck />
        </div>
        <div>
          <p className="eyebrow">Academic prototype</p>
          <h1>AI Drone Intelligence and Situational Awareness System</h1>
          <p>
            Phase 0 baseline for simulated video ingestion, structured observations, historical
            retrieval, and human-reviewed intelligence reports.
          </p>
        </div>
      </header>

      <section className="status-grid" aria-label="System status">
        <StatusCard
          title="Backend"
          value={error ? "unreachable" : health?.status ?? "checking"}
          tone={health?.status === "ok" ? "success" : error ? "warning" : "neutral"}
        />
        <StatusCard
          title="Database"
          value={health?.database ?? "checking"}
          tone={health?.database === "ok" ? "success" : "warning"}
        />
        <StatusCard title="Environment" value={health?.environment ?? "development"} />
      </section>

      {error ? <p className="error-banner">{error}</p> : null}

      <section className="panel-grid">
        <article className="panel">
          <h2>Next capability</h2>
          <p>Phase 1 will add local simulated video source registration and frame extraction.</p>
        </article>
        <article className="panel">
          <h2>Safety boundary</h2>
          <p>
            This system is limited to simulated, synthetic, or public data and keeps all AI output
            under human analyst review.
          </p>
        </article>
      </section>
    </main>
  );
}

