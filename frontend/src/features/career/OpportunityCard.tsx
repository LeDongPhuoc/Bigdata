import { Link, useLocation } from "react-router-dom";
import { Building2, MapPin } from "lucide-react";
import type { Opportunity } from "./data";

export function OpportunityCard({ job }: { job: Opportunity }) {
  const { pathname, search } = useLocation();
  return (
    <article className="opportunity-card">
      <div className="opportunity-brand" aria-hidden="true">
        <Building2 size={24} />
      </div>
      <div className="opportunity-body">
        <h3>
          <Link
            to={`/opportunities/${job.id}`}
            state={
              pathname === "/jobs" ? { fromJobs: pathname + search } : undefined
            }
          >
            {job.title || "Vị trí chưa có tiêu đề"}
          </Link>
        </h3>
        <p>{job.company || "Chưa có thông tin công ty"}</p>
        <p className="salary-label">
          {job.salary_source || "Chưa có thông tin lương"}
        </p>
        <p className="muted">
          <MapPin size={14} /> {job.location || "Chưa rõ địa điểm"}
        </p>
        {job.overlap !== undefined && (
          <span className="skill-chip">{job.overlap} kỹ năng phù hợp</span>
        )}
      </div>
    </article>
  );
}
