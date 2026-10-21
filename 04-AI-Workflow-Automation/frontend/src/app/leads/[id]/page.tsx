import Link from "next/link";
import { notFound } from "next/navigation";
import { API, Lead } from "@/lib/api";

async function loadLead(id: string): Promise<Lead | "missing" | "error"> {
  try {
    const response = await fetch(`${API}/api/leads/${id}`, { cache: "no-store" });
    if (response.status === 404) return "missing";
    return response.ok ? response.json() : "error";
  } catch {
    return "error";
  }
}

export default async function LeadDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();

  const lead = await loadLead(id);
  if (lead === "missing") notFound();
  if (lead === "error") {
    return <p className="error">Could not load lead. Check that FastAPI is running on port 8000.</p>;
  }

  return (
    <>
      <div className="row">
        <div>
          <h1>{lead.full_name}</h1>
          <p className="sub">{lead.company_name || lead.email}</p>
        </div>
        <Link href="/leads">Back</Link>
      </div>

      <div className="detail">
        <section>
          <h2>Qualification</h2>
          <p>
            <span className={`badge ${lead.lead_status ?? ""}`}>{lead.lead_status}</span> ·{" "}
            {lead.lead_score}/100
          </p>
          <p>{lead.ai_summary}</p>
          <p>
            <b>Service:</b> {lead.detected_service}
          </p>
          <p>
            <b>Urgency:</b> {lead.urgency}
          </p>
        </section>

        <section>
          <h2>Workflow</h2>
          <p className="badge">{lead.workflow_status}</p>
          <p>{lead.error_message || lead.workflow_result || "No response."}</p>
          <p>
            <b>Follow-up:</b> {lead.follow_up_status}
          </p>
        </section>

        <section className="wide">
          <h2>Original enquiry</h2>
          <p>{lead.enquiry}</p>
          <p>
            <b>Budget:</b> {lead.estimated_budget || "Not provided"} · <b>Timeline:</b>{" "}
            {lead.preferred_timeline || "Not provided"}
          </p>
        </section>

        <section>
          <h2>Recommended action</h2>
          <p>{lead.recommended_action}</p>
        </section>

        <section>
          <h2>Customer reply</h2>
          <p>{lead.personalized_reply}</p>
        </section>
      </div>
    </>
  );
}
