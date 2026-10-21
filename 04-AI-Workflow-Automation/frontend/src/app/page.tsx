import Link from "next/link";
import { API, DashboardStats } from "@/lib/api";

export const dynamic = "force-dynamic";

async function loadStats(): Promise<DashboardStats | null> {
  try {
    const response = await fetch(`${API}/api/dashboard/stats`, { cache: "no-store" });
    return response.ok ? response.json() : null;
  } catch {
    return null;
  }
}

export default async function Dashboard() {
  const stats = await loadStats();
  const cards: [string, number | undefined][] = [
    ["Total leads", stats?.total_leads],
    ["Hot", stats?.hot_leads],
    ["Warm", stats?.warm_leads],
    ["Cold", stats?.cold_leads],
    ["Pending follow-ups", stats?.pending_follow_ups],
    ["Workflow failures", stats?.failed_workflows],
  ];

  return (
    <>
      <div className="row">
        <div>
          <h1>Lead command center</h1>
          <p className="sub">Live qualification and workflow health</p>
        </div>
        <Link className="button" href="/leads/new">
          Add lead
        </Link>
      </div>

      <div className="cards">
        {cards.map(([label, value]) => (
          <div className="card" key={label}>
            <span>{label}</span>
            <b>{value ?? "—"}</b>
          </div>
        ))}
      </div>

      <div className="panel">
        <h2>Recent leads</h2>
        {!stats ? (
          <p className="error">Backend unavailable. Start FastAPI on port 8000.</p>
        ) : stats.recent_leads.length === 0 ? (
          <p className="muted">No leads yet.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Status</th>
                <th>Score</th>
                <th>Workflow</th>
              </tr>
            </thead>
            <tbody>
              {stats.recent_leads.map((lead) => (
                <tr key={lead.id}>
                  <td>
                    <Link href={`/leads/${lead.id}`}>{lead.full_name}</Link>
                  </td>
                  <td>
                    <span className={`badge ${lead.lead_status ?? ""}`}>{lead.lead_status}</span>
                  </td>
                  <td>{lead.lead_score}</td>
                  <td>{lead.workflow_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
