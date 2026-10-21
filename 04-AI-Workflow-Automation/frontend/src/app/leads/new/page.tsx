"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { Lead, request } from "@/lib/api";

const FIELDS = [
  { name: "full_name", label: "Full name", type: "text", required: true },
  { name: "email", label: "Email", type: "email", required: true },
  { name: "phone", label: "Phone", type: "tel", required: false },
  { name: "company_name", label: "Company name", type: "text", required: false },
  { name: "business_type", label: "Business type", type: "text", required: false },
  { name: "estimated_budget", label: "Estimated budget", type: "text", required: false },
  { name: "preferred_timeline", label: "Preferred timeline", type: "text", required: false },
] as const;

export default function AddLeadPage() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [lead, setLead] = useState<Lead | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");

    // Send only filled-in fields so optional values stay null in the database.
    const body = Object.fromEntries(
      [...new FormData(event.currentTarget)]
        .map(([key, value]) => [key, String(value).trim()])
        .filter(([, value]) => value !== ""),
    );

    try {
      setLead(await request<Lead>("/api/leads", { method: "POST", body: JSON.stringify(body) }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit the lead.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <h1>Add a lead</h1>
      <p className="sub">AI qualifies the enquiry and launches automation.</p>

      {error && <p className="error">{error}</p>}

      {lead ? (
        <div className="success">
          <b>
            {lead.lead_status} · {lead.lead_score}/100
          </b>
          <p>{lead.ai_summary}</p>
          <p>Workflow: {lead.workflow_status}</p>
          <p className="row">
            <Link href={`/leads/${lead.id}`}>Open result</Link>
            <button type="button" onClick={() => setLead(null)}>
              Add another
            </button>
          </p>
        </div>
      ) : (
        <form className="panel grid" onSubmit={submit}>
          {FIELDS.map((field) => (
            <label key={field.name}>
              {field.label}
              <input name={field.name} type={field.type} required={field.required} />
            </label>
          ))}
          <label className="wide">
            Enquiry
            <textarea name="enquiry" minLength={10} maxLength={5000} required />
          </label>
          <button className="wide" disabled={loading}>
            {loading ? "Qualifying…" : "Qualify and automate"}
          </button>
        </form>
      )}
    </>
  );
}
