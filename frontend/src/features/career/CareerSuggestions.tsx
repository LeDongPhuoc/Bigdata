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
  candidate_limit_per_skill: number;
  industry: string;
  industry_status: string;
  profile_skills_count: number;
  basis: "profile" | "resume";
};
export function CareerSuggestions({ compact = false }: { compact?: boolean }) {
  const meta = useSource();
  const resumes = useResumes(),
    [search, setSearch] = useSearchParams();
  const resumeId = compact ? "" : search.get("resume") || "";
  const selectedResume = resumes.data?.items.find((r) => r.id === resumeId);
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
          <h1>Công việc dành cho bạn</h1>
          <p>Chọn kỹ năng từ hồ sơ hoặc một bản CV để khám phá việc làm.</p>
          <label>
            Kỹ năng dùng để đối chiếu
            <select
              aria-label="Kỹ năng dùng để đối chiếu"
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
              to={resumeId ? "/profile" : "/cv"}
            >
              {resumeId ? "Đổi ngành trong hồ sơ" : "Chuẩn bị CV"}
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
            <section
              className="panel match-context"
              aria-label="Tiêu chí gợi ý"
            >
              <h2>Nội dung đang dùng để gợi ý</h2>
              <p>
                Kỹ năng từ:{" "}
                <strong>
                  {results.data.basis === "resume"
                    ? selectedResume?.name || "CV đã chọn"
                    : "Hồ sơ nghề nghiệp"}
                </strong>
                .
                {resumeId &&
                  " Kỹ năng trong hồ sơ không tự bổ sung vào CV này."}
              </p>
              <p>
                {results.data.industry_status === "matched"
                  ? `Ngành lọc từ hồ sơ: ${results.data.industry}.`
                  : industryUnavailable
                    ? `Ngành trong hồ sơ: ${results.data.industry}. Nguồn tham khảo chưa đối chiếu được ngành này; hệ thống không tự chuyển sang ngành khác.`
                    : "Hồ sơ chưa khai ngành; hiện đối chiếu theo kỹ năng."}
                {resumeId &&
                  " Chọn CV khác không tự thay đổi ngành trong hồ sơ."}
              </p>
              <h3>Kỹ năng đã nhận diện</h3>
              <div className="skill-chips">
                {results.data.mapped_skills.map((s) => (
                  <span key={s.id} className="skill-chip">
                    {s.label}
                  </span>
                ))}
                {noMappedSkills && <span>Chưa có kỹ năng được đối chiếu.</span>}
              </div>
              {!!results.data.unmapped_skills.length && (
                <p>
                  Chưa nhận diện:{" "}
                  <strong>{results.data.unmapped_skills.join("; ")}</strong>.
                  Nội dung vẫn được giữ. Hãy nhập riêng từng kỹ năng; ví dụ
                  Python; Java hoặc Excel; MISA. Kỹ năng ngoài danh mục hiện tại
                  chưa được dùng để gợi ý.
                </p>
              )}
            </section>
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
                ? `Bổ sung từng kỹ năng vào ${resumeId ? "CV đang chọn" : "hồ sơ nghề nghiệp"} để bắt đầu đối chiếu.`
                : industryUnavailable
                  ? "Kiểm tra ngành trong hồ sơ hoặc tra cứu công việc theo từ khóa."
                  : "Chưa có kết quả trong phạm vi gợi ý hiện tại. Bạn có thể tra cứu thêm theo vị trí hoặc ngành nghề."}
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
          {!compact && (
            <details className="panel" style={{ marginTop: 24 }}>
              <summary>Cách gợi ý công việc</summary>
              <p>
                Đối chiếu từng kỹ năng đã khai báo, gồm tên tương đương trong từ
                điển; không tự đọc kỹ năng từ phần giới thiệu hoặc kinh nghiệm.
                Ngành lấy từ hồ sơ; ngành đã khai nhưng chưa đối chiếu được sẽ
                không có gợi ý. Xếp theo số kỹ năng trùng trong tập ứng viên
                giới hạn{" "}
                {results.data.candidate_limit_per_skill.toLocaleString("vi-VN")}{" "}
                liên kết mỗi kỹ năng. Địa điểm, mức lương và kinh nghiệm chưa
                tham gia điểm.
              </p>
              {!!results.data.unmapped_skills.length && (
                <p>
                  Kỹ năng đã lưu nhưng chưa có đối chiếu:{" "}
                  {results.data.unmapped_skills.join("; ")}.
                </p>
              )}
              <p>
                Tin tham khảo là dữ liệu lịch sử. Điểm phù hợp không phải xác
                suất được tuyển.
              </p>
              <Link to="/data-process">Nguồn dữ liệu và phương pháp</Link>
            </details>
          )}
        </>
      )}
    </div>
  );
}
