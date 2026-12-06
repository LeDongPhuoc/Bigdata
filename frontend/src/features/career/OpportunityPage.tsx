import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import {
  Link,
  useLocation,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { Bookmark, FileText, MapPin, Building2 } from "lucide-react";
import { api, params } from "../../lib/api";
import { privateQuery } from "../../lib/query";
import { Empty, ErrorState, Loading } from "../../components/ui";
import { OpportunityCard } from "./OpportunityCard";
import { useSource, type Listing, type Opportunity, type Saved } from "./data";
import "./career.css";

const SourceGraph = lazy(() =>
  import("../exploration/SourceGraph").then((module) => ({
    default: module.SourceGraph,
  })),
);

export function OpportunityPage() {
  const { jobId } = useParams(),
    meta = useSource(),
    cache = useQueryClient();
  const [search] = useSearchParams();
  const [graphJobId, setGraphJobId] = useState<string>();
  const { state } = useLocation();
  const from = state?.fromJobs;
  const version = search.get("version") || meta.data?.version;
  const detail = useQuery({
    queryKey: ["opportunity", version, jobId],
    enabled: !!meta.data,
    queryFn: ({ signal }) =>
      api<{ job: Record<string, unknown> }>(
        `/tinix/jobs/${jobId}?version=${version}`,
        { signal },
      ),
  });
  const related = useQuery({
    queryKey: ["similar", version, jobId],
    enabled: !!detail.data,
    queryFn: ({ signal }) =>
      api<{ items: Opportunity[] }>(
        `/tinix/jobs/${jobId}/similar?version=${version}`,
        { signal },
      ),
  });
  const savedKey = ["workspace", "saved", "job", jobId, version];
  const saved = useQuery({
    ...privateQuery,
    queryKey: savedKey,
    enabled: !!detail.data && !!jobId && !!version,
    queryFn: ({ signal }) =>
      api<Listing<Saved>>(
        "/workspace/saved" + params({ job_id: jobId, version, limit: 1 }),
        { signal },
      ),
  });
  const savedItem = saved.data?.items[0];
  const save = useMutation({
    mutationFn: () =>
      api<Saved>("/workspace/saved", {
        method: "POST",
        body: { job_id: jobId, version },
      }),
    onSuccess: (item) => {
      cache.setQueryData<Listing<Saved>>(savedKey, {
        items: [item],
        has_more: false,
      });
      void cache.invalidateQueries({ queryKey: ["workspace", "saved"] });
    },
  });
  if (meta.isError || detail.isError)
    return <ErrorState error={meta.error || detail.error} />;
  if (!detail.data) return <Loading />;
  const job = detail.data.job,
    value = (key: string) => String(job[key] || "Chưa có thông tin");
  const skills = ((job.positive_skill_ids as string[]) || []).map(
    (id) => meta.data!.facets.skills.find((s) => s.id === id)?.label || id,
  );
  return (
    <div className="career-workspace">
      <Link
        className="text-link"
        to={
          typeof from === "string" && /^\/jobs(?:\?|$)/.test(from)
            ? from
            : "/jobs"
        }
      >
        ← Tìm việc làm
      </Link>
      <section className="panel opportunity-heading">
        <span className="reference-badge">Tham khảo · {value("year")}</span>
        <h1>{value("job_title")}</h1>
        <p>
          <Building2 size={18} /> {value("company_name")}
        </p>
        <p>
          <MapPin size={18} /> {value("location")}
        </p>
        <p className="salary-label">{value("salary")}</p>
        <div className="workspace-actions">
          <button
            className="button primary"
            disabled={save.isPending || saved.isPending || !!savedItem}
            onClick={() => save.mutate()}
          >
            <Bookmark size={17} />
            {savedItem ? "Đã lưu công việc" : "Lưu công việc"}
          </button>
          <Link
            className="button secondary"
            to={{
              pathname: "/cv",
              search: new URLSearchParams({
                job: jobId!,
                version: version!,
                ...(savedItem?.resume_id ? { id: savedItem.resume_id } : {}),
              }).toString(),
            }}
            state={state}
          >
            <FileText size={17} />
            Chuẩn bị CV
          </Link>
          {savedItem && <Link to="/saved">Xem việc đã lưu</Link>}
        </div>
        {save.isError && <ErrorState error={save.error} />}
        <p className="source-footnote">
          Tin tham khảo từ Tinix, chưa xác nhận còn tuyển.
        </p>
      </section>
      <div className="opportunity-detail-grid">
        <div>
          <section className="panel">
            <h2>Mô tả công việc</h2>
            <p className="source-text">{value("job_description")}</p>
          </section>
          <section className="panel">
            <h2>Yêu cầu ứng viên</h2>
            <p className="source-text">{value("requirements")}</p>
          </section>
          <section className="panel">
            <h2>Quyền lợi</h2>
            <p className="source-text">{value("benefits")}</p>
          </section>
        </div>
        <aside>
          <section className="panel">
            <h3>Thông tin chung</h3>
            {[
              ["Ngành nghề", "job_industry"],
              ["Hình thức", "job_type"],
              ["Kinh nghiệm", "experience_level"],
              ["Trình độ", "education_level"],
            ].map(([label, key]) => (
              <p key={key}>
                <small className="muted">{label}</small>
                <br />
                {value(key)}
              </p>
            ))}
            <h3>Kỹ năng được đề cập</h3>
            <div className="skill-chips">
              {skills.length ? (
                skills.map((s) => (
                  <span className="skill-chip" key={s}>
                    {s}
                  </span>
                ))
              ) : (
                <p>Tin này chưa có thông tin kỹ năng.</p>
              )}
            </div>
          </section>
        </aside>
      </div>
      <div className="section-heading">
        <h2>Công việc có kỹ năng tương đồng</h2>
        {jobId && version && skills.length > 0 && (
          <button
            type="button"
            className="button secondary"
            aria-expanded={graphJobId === jobId}
            onClick={() =>
              setGraphJobId(graphJobId === jobId ? undefined : jobId)
            }
          >
            {graphJobId === jobId ? "Ẩn đồ thị kỹ năng" : "Xem đồ thị kỹ năng"}
          </button>
        )}
      </div>
      {jobId && version && graphJobId === jobId && (
        <div className="panel">
          <Suspense fallback={<Loading />}>
            <SourceGraph id={jobId} version={version} />
          </Suspense>
        </div>
      )}
      {related.isPending ? (
        <Loading />
      ) : related.isError ? (
        <ErrorState error={related.error} />
      ) : related.data.items.length ? (
        <div className="opportunity-grid">
          {related.data.items.map((j) => (
            <OpportunityCard key={j.id} job={j} />
          ))}
        </div>
      ) : (
        <Empty title="Chưa có công việc tương đồng" />
      )}
    </div>
  );
}
