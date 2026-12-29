/**
 * Shared content types and static data for PEGTech frontend.
 */

export interface ClientOut {
  id: number
  company: string
  contact_name?: string
  email?: string
  phone?: string
  industry?: string
  market?: string
  engagement?: string
  campaign?: string
  status: string
  rag: string
  progress_pct: number
  created_at: string
  updated_at: string
}

export interface ProjectOut {
  id: number
  name: string
  slug: string
  status: string
  budget_usd?: number
  created_at: string
  updated_at: string
}

export interface LeadOut {
  id: number
  name: string
  business_name?: string
  email?: string
  phone?: string
  status: string
  score: string
  ai_score?: number
  created_at: string
  updated_at: string
}

export interface CampaignOut {
  id: number
  name: string
  status: string
  channel: string
  total_leads: number
  sent_count: number
  created_at: string
  updated_at: string
}

export interface AuditOut {
  annual_leak_usd: number
  monthly_leak_usd: number
  ad_waste_usd: number
  risk_pct: number
}

export interface AuditReportOut {
  id: number
  industry: string
  annual_leak_usd: number
  risk_pct: number
  created_at: string
}

export interface BookingOut {
  id: number
  name: string
  email: string
  day: string
  slot: string
  ref: string
  created_at: string
}

export interface ApplicationOut {
  id: number
  name: string
  email: string
  role: string
  status: string
  ai_score?: number
  created_at: string
}

export interface AiInteractionOut {
  id: number
  session_id: string
  response: string
  intent: string
  escalate: boolean
  created_at: string
}

// Static services data
export const SERVICES = [
  {
    name: "Web Development",
    description: "Websites and web applications scoped around product and business requirements.",
    icon: "globe",
  },
  {
    name: "Mobile Apps",
    description: "Mobile applications scoped around customer-facing or internal workflows.",
    icon: "smartphone",
  },
  {
    name: "AI Solutions",
    description: "AI features and automations considered for your workflows, data, and project scope.",
    icon: "cpu",
  },
  {
    name: "Digital Marketing",
    description: "SEO, content strategy, and campaign support with goals agreed for each engagement.",
    icon: "megaphone",
  },
  {
    name: "AI Video Production",
    description: "AI-assisted promotional video ads, product stories, and social-ready short-form content, scoped to each project's brief and authorized assets.",
    icon: "clapperboard",
  },
  {
    name: "Brand & Design",
    description: "Visual identity and UI/UX design aligned with your product and brand direction.",
    icon: "palette",
  },
  {
    name: "Tech Consulting",
    description: "Technology strategy and architecture review scoped to your organization's needs.",
    icon: "headset",
  },
]

// Static FAQs
export const FAQS = [
  {
    q: "What services does PEGTech offer?",
    a: "PEGTech works on web applications, mobile apps, AI solutions, AI-assisted video production, digital marketing, brand and design, and technology consulting. The specific scope is agreed for each engagement.",
  },
  {
    q: "How long does a typical project take?",
    a: "Timelines depend on scope, complexity, and project requirements. We outline a proposed schedule in the project proposal after discussing the work.",
  },
  {
    q: "Do you work with startups?",
    a: "We can discuss projects with startups, from early product planning through implementation. Scope and fit depend on your goals and requirements.",
  },
  {
    q: "What is your pricing model?",
    a: "Fees depend on the agreed scope. The written proposal or agreement sets out fees, payment milestones, and any ongoing support for that engagement.",
  },
]
