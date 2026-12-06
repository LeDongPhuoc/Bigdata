import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { api, params } from "../../lib/api";
import { Empty, ErrorState, Loading } from "../../components/ui";
import { useSource, useResumes, type Opportunity } from "./data";
import { OpportunityCard } from "./OpportunityCard";
import "./career.css";

type Matches = {
  items: (Opportunity & { matched: string[]; additional: string[] })[];
  mapped_skills: { id: string; label: string }[];
  unmapped_skills: string[];
  skill_labels: Record<string, string>;
  industry: string;
  industry_status: string;
  profile_skills_count: number;
};
export function CareerSuggestions({ compact = false }: { compact?: boolean }) {
  const meta = useSource();
  const resumes = useResumes(),
    [search, setSearch] = useSearchParams();
  const resumeId = compact ? "" : search.get("resume") || "";
  const editSkillsPath = resumeId
    ? `/cv?id=${encodeURIComponent(resumeId)}`
    : "/profile";
  const results = useQuery({
    queryKey: ["careerMatches", meta.data?.version, resumeId],
    enabled: !!meta.data,
    queryFn: ({ signal }) =>
      api<Matches>(
        "/tinix/profile-matches" +
          params({ version: meta.data!.version, resume_id: resumeId }),
        {
          signal,
        },
      ),
  });
  const noSkills = results.data?.profile_skills_count === 0;
  const noMappedSkills = !results.data?.mapped_skills.length;
  const industryUnavailable = results.data?.industry_status === "not_mapped";
  return (
    <div className="career-workspace">
      {!compact && (
        <section className="panel">
          <h1>Việc làm gợi ý</h1>
          <p>Tin tham khảo từ Tinix, chưa xác nhận còn tuyển.</p>
          <p>
            {resumeId
              ? "Gợi ý dựa trên kỹ năng của CV đang chọn."
              : "Gợi ý dựa trên kỹ năng và ngành trong hồ sơ nghề nghiệp."}
          </p>
          <label>
            Lấy kỹ năng từ
            <select
              aria-label="Lấy kỹ năng từ"
              value={resumeId}
              onChange={(e) => {
                const next = new URLSearchParams(search);
                e.target.value
                  ? next.set("resume", e.target.value)
                  : next.delete("resume");
                setSearch(next);
              }}
            >
              <option value="">Hồ sơ nghề nghiệp</option>
              {resumes.data?.items.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
          {resumes.isError && <ErrorState error={resumes.error} />}
          <div className="workspace-actions">
            <Link className="button primary" to={editSkillsPath}>
              {resumeId ? "Chỉnh kỹ năng trong CV" : "Cập nhật hồ sơ"}
            </Link>
            <Link
              className="button secondary"
              to={resumeId ? "/jobs" : "/cv"}
            >
              {resumeId ? "Tìm theo từ khóa" : "Chuẩn bị CV"}
            </Link>
          </div>
        </section>
      )}
      {meta.isError || results.isError ? (
        <ErrorState error={meta.error || results.error} />
      ) : !results.data ? (
        <Loading label="Đang tìm công việc phù hợp…" />
      ) : (
        <>
          {!compact && (
            <p className="source-note">
              {resumeId
                ? null
                : industryUnavailable
                ? 'Chưa có gợi ý cho ngành "' +
                  results.data.industry +
                  '" trong hồ sơ.'
                : results.data.industry_status === "matched"
                  ? "Ngành trong hồ sơ: " + results.data.industry
                  : "Bạn có thể thêm ngành trong hồ sơ để thu hẹp kết quả."}
              {results.data.unmapped_skills.length > 0 &&
                ` Kỹ năng chưa dùng được: ${results.data.unmapped_skills.join(", ")}.`}
            </p>
          )}
          {!compact && !noMappedSkills && (
            <div className="skill-chips" aria-label="Kỹ năng dùng để gợi ý">
              {results.data.mapped_skills.map((skill) => (
                <span className="skill-chip" key={skill.id}>
                  {skill.label}
                </span>
              ))}
            </div>
          )}
          {!results.data.items.length ? (
            <Empty
              title={
                noSkills
                  ? resumeId
                    ? "CV này chưa có kỹ năng"
                    : "Hồ sơ chưa có kỹ năng"
                  : noMappedSkills
                    ? "Chưa nhận diện được kỹ năng đã nhập"
                    : industryUnavailable
                      ? "Chưa đối chiếu được ngành nghề"
                      : "Chưa có công việc theo các tiêu chí hiện tại"
              }
            >
              {noSkills || noMappedSkills
                ? `Bổ sung từng kỹ năng vào ${resumeId ? "CV đang chọn" : "hồ sơ nghề nghiệp"} để xem gợi ý.`
                : industryUnavailable
                  ? "Kiểm tra ngành trong hồ sơ hoặc tra cứu công việc theo từ khóa."
                  : "Thử tìm theo vị trí hoặc ngành nghề."}
              <div className="workspace-actions">
                <Link
                  to={
                    industryUnavailable && !noMappedSkills
                      ? "/profile"
                      : editSkillsPath
                  }
                >
                  {industryUnavailable && !noMappedSkills
                    ? "Xem ngành trong hồ sơ"
                    : resumeId
                      ? "Bổ sung kỹ năng trong CV"
                      : "Hoàn thiện hồ sơ"}
                </Link>
                <Link to="/jobs">Tìm việc làm</Link>
              </div>
            </Empty>
          ) : (
            <div className="opportunity-grid">
              {results.data.items.slice(0, compact ? 3 : 20).map((job) => (
                <div key={job.id}>
                  <OpportunityCard job={job} />
                  {!compact && (
                    <p className="source-footnote">
                      Kỹ năng phù hợp:{" "}
                      {job.matched
                        .map((id) => results.data.skill_labels[id] || id)
                        .join("; ")}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
