import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";

export type Opportunity = {
  id: string;
  title: string;
  company: string | null;
  location: string | null;
  year: number;
  salary_source?: string | null;
  overlap?: number;
};
export type Facet = { id: string; label: string };
export type Metadata = {
  version: string;
  statistics: { years: { value: number; count: number }[] };
  facets: { industries: Facet[]; locations: Facet[]; skills: Facet[] };
};
export type Section = {
  organization: string;
  role: string;
  period: string;
  description: string;
};
export type Resume = {
  id: string;
  revision: string;
  name: string;
  full_name: string;
  title: string;
  email: string;
  phone: string;
  location: string;
  summary: string;
  skills: string[];
  experience: Section[];
  education: Section[];
};
export type Saved = {
  id: string;
  revision: string;
  source_job_id: string;
  source_version: string;
  title: string;
  company: string;
  location: string;
  year: number;
  stage: string;
  note: string;
  resume_id: string | null;
};
export type Listing<T> = { items: T[]; has_more: boolean };
export function useSource() {
  return useQuery({
    queryKey: ["tinix", "metadata"],
    queryFn: ({ signal }) => api<Metadata>("/tinix/metadata", { signal }),
  });
}
export function useResumes() {
  return useQuery({
    queryKey: ["workspace", "resumes"],
    queryFn: ({ signal }) =>
      api<Listing<Resume>>("/workspace/resumes", { signal }),
  });
}
