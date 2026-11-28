import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Bookmark, FileText, MapPin, Building2 } from "lucide-react";
import { api } from "../../lib/api";
import { Empty, ErrorState, Loading } from "../../components/ui";
import { OpportunityCard } from "./OpportunityCard";
import { useSource, type Opportunity, type Saved } from "./data";
import "./career.css";

export function OpportunityPage() {
  const { jobId } = useParams(),
    meta = useSource(),
    cache = useQueryClient();
  const [search] = useSearchParams();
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
  const save = useMutation({
    mutationFn: () =>
      api<Saved>("/workspace/saved", {
        method: "POST",
        body: { job_id: jobId, version },
      }),
    onSuccess: () => {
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
      <Link className="text-link" to="/jobs">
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
            disabled={save.isPending}
            onClick={() => save.mutate()}
          >
            <Bookmark size={17} />
            {save.isSuccess ? "Đã lưu công việc" : "Lưu công việc"}
          </button>
          <Link className="button secondary" to={`/cv?job=${jobId}`}>
            <FileText size={17} />
            Chuẩn bị CV
          </Link>
          {save.isSuccess && <Link to="/saved">Xem việc đã lưu</Link>}
        </div>
        {save.isError && <ErrorState error={save.error} />}
        <p className="source-footnote">
          Tin tuyển dụng lịch sử, chưa xác nhận còn tuyển. Bạn có thể lưu và
          chuẩn bị hồ sơ; hệ thống không gửi CV đến công ty từ tin này.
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
                <p>Chưa có kỹ năng được nhận diện.</p>
              )}
            </div>
            <Link
              className="text-link"
              to={`/explore/relationships?job=${jobId}`}
            >
              Khám phá quan hệ kỹ năng
            </Link>
          </section>
        </aside>
      </div>
      <div className="section-heading">
        <h2>Công việc có kỹ năng tương đồng</h2>
      </div>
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
