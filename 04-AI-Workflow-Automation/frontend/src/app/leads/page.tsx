"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { Lead, request } from "@/lib/api";

export default function LeadsPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback((q: string, leadStatus: string) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (leadStatus) params.set("lead_status", leadStatus);
    return request<Lead[]>(`/api/leads?${params}`)
      .then((data) => {
        setLeads(data);
        setError("");
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load leads."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    void load("", "");
  }, [load]);

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    void load(query, status);
  }

  async function remove(id: number) {
    if (!confirm("Delete this lead permanently?")) return;
    try {
      await request(`/api/leads/${id}`, { method: "DELETE" });
      await load(query, status);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete the lead.");
    }
  }

  return (
    <>
      <h1>All leads</h1>
      <p className="sub">Search, filter and manage enquiries.</p>

      <form className="panel row" onSubmit={applyFilters}>
        <input
          aria-label="Search"
          placeholder="Search name, email, company or enquiry"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option>
          <option>Hot</option>
          <option>Warm</option>
          <option>Cold</option>
        </select>
        <button type="submit">Apply</button>
      </form>

      {error && <p className="error">{error}</p>}

      <div className="panel">
        {loading ? (
          <p className="muted">Loading…</p>
        ) : leads.length === 0 ? (
          <p className="muted">No matching leads.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Lead</th>
                <th>Company</th>
                <th>Status</th>
                <th>Score</th>
                <th>Recommended action</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {leads.map((lead) => (
                <tr key={lead.id}>
                  <td>
                    <Link href={`/leads/${lead.id}`}>{lead.full_name}</Link>
                    <br />
                    <small>{lead.email}</small>
                  </td>
                  <td>{lead.company_name || "—"}</td>
                  <td>
                    <span className={`badge ${lead.lead_status ?? ""}`}>{lead.lead_status}</span>
                  </td>
                  <td>{lead.lead_score}</td>
                  <td>{lead.recommended_action}</td>
                  <td>
                    <button className="danger" onClick={() => remove(lead.id)}>
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
