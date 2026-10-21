export const API = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type LeadStatus = "Hot" | "Warm" | "Cold";

export type Lead = {
  id: number;
  full_name: string;
  email: string;
  phone?: string;
  company_name?: string;
  business_type?: string;
  enquiry: string;
  estimated_budget?: string;
  preferred_timeline?: string;
  ai_summary?: string;
  detected_service?: string;
  urgency?: string;
  budget_category?: string;
  lead_score?: number;
  lead_status?: LeadStatus;
  recommended_action?: string;
  personalized_reply?: string;
  workflow_status: string;
  workflow_result?: string;
  follow_up_status: string;
  error_message?: string;
  created_at: string;
  updated_at: string;
};

export type DashboardStats = {
  total_leads: number;
  hot_leads: number;
  warm_leads: number;
  cold_leads: number;
  completed_workflows: number;
  failed_workflows: number;
  pending_follow_ups: number;
  recent_leads: Lead[];
};

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(API + path, {
    ...options,
    headers: { "Content-Type": "application/json", ...options?.headers },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(`Request failed (${response.status})`);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
