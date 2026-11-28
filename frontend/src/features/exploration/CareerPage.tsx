import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useMe } from "../../lib/query";
import { Empty, ErrorState, Loading } from "../../components/ui";

type Matches = {
  items: {
    id: string;
    title: string;
    company: string | null;
    year: number;
    location: string | null;
    matched: string[];
    additional: string[];
    overlap: number;
  }[];
  mapped_skills: { id: string; label: string }[];
  unmapped_skills: string[];
  skill_labels: Record<string, string>;
  profile_skills_count: number;
  candidate_limit_per_skill: number;
  industry: string;
  industry_status: string;
};

export function CareerPage({ compact = false }: { compact?: boolean }) {
  const me = useMe().data!;
  const metadata = useQuery({
    queryKey: ["tinix", "metadata"],
    queryFn: ({ signal }) =>
      api<{ version: string }>("/tinix/metadata", { signal }),
  });
  const results = useQuery({
    queryKey: ["careerMatches", metadata.data?.version],
    enabled: !!metadata.data,
    queryFn: ({ signal }) =>
      api<Matches>(`/tinix/profile-matches?version=${metadata.data!.version}`, {
        signal,
      }),
  });
  return (
    <div className="tinix-page">
      <section className="panel">
        <p className="eyebrow">HỒ SƠ VÀ ĐỊNH HƯỚNG NGHỀ NGHIỆP</p>
        <h2>Khám phá công việc theo kỹ năng của bạn</h2>
        <p>
          {me.profile.headline ||
            "Bổ sung vị trí hoặc chuyên môn trong hồ sơ để thể hiện nghề nghiệp của bạn."}
        </p>
        <Link className="button secondary" to="/profile">
          Cập nhật hồ sơ và kỹ năng
        </Link>
        <p className="muted">
          Hồ sơ có thể khai bất kỳ ngành nghề nào. Kết quả dưới đây là nội dung
          tuyển dụng lịch sử phù hợp về kỹ năng, không xác nhận đang tuyển hoặc
          hỗ trợ ứng tuyển trực tiếp.
        </p>
      </section>
      {metadata.isError ? (
        <ErrorState
          error={metadata.error}
          retry={() => void metadata.refetch()}
        />
      ) : metadata.isPending || results.isPending ? (
        <Loading label="Đang đối chiếu kỹ năng đã lưu…" />
      ) : results.isError ? (
        <ErrorState
          error={results.error}
          retry={() => void results.refetch()}
        />
      ) : (
        <>
          <section className="panel">
            <h3>Kỹ năng đã đối chiếu</h3>
            <p>
              {results.data.industry_status === "matched"
                ? `Đã lọc theo ngành bạn khai: ${results.data.industry}.`
                : results.data.industry_status === "not_mapped"
                  ? `Ngành ${results.data.industry} vẫn được lưu trong hồ sơ. Nguồn hiện tại chưa đối chiếu được ngành này, nên không tự gợi ý công việc khác ngành.`
                  : "Bạn chưa khai ngành; kết quả hiện chỉ đối chiếu kỹ năng."}
            </p>
            <p>
              {results.data.mapped_skills.map((s) => s.label).join("; ") ||
                "Chưa có kỹ năng cùng chuẩn trong nguồn tham khảo."}
            </p>
            {!!results.data.unmapped_skills.length && (
              <p>
                Kỹ năng khác đã lưu:{" "}
                <strong>{results.data.unmapped_skills.join("; ")}</strong>.
                Nguồn hiện tại chưa đối chiếu được các kỹ năng này; chúng vẫn
                thuộc hồ sơ của bạn.
              </p>
            )}
            <p className="muted">
              Xếp theo số kỹ năng trùng; tối đa{" "}
              {results.data.candidate_limit_per_skill.toLocaleString("vi-VN")}{" "}
              liên kết được xét cho mỗi kỹ năng. Đây là gợi ý khám phá có giới
              hạn, không phải xếp hạng toàn thị trường. Địa điểm, lương và thâm
              niên chưa tham gia điểm; mức tự đánh giá không được coi là đã xác
              minh.
            </p>
          </section>
          {!results.data.items.length ? (
            <Empty title="Chưa có nội dung tham khảo phù hợp">
              Bạn có thể tiếp tục hoàn thiện hồ sơ; không có kết quả không có
              nghĩa nghề nghiệp hoặc kỹ năng của bạn không hợp lệ.
            </Empty>
          ) : (
            results.data.items.slice(0, compact ? 3 : 20).map((job) => (
              <article className="panel" key={job.id}>
                <h3>{job.title || "Chưa có tiêu đề"}</h3>
                <p>
                  {job.company || "Chưa có nhãn công ty"} · Năm nguồn {job.year}
                </p>
                <p>{job.location || "Chưa xác định địa điểm"}</p>
                <p>
                  <strong>{job.overlap} kỹ năng trùng:</strong>{" "}
                  {job.matched
                    .map((id) => results.data.skill_labels[id] || id)
                    .join("; ")}
                </p>
                <p>
                  Kỹ năng được nhắc thêm:{" "}
                  {job.additional
                    .map((id) => results.data.skill_labels[id] || id)
                    .join("; ") || "Không có kỹ năng khác trong dictionary."}
                </p>
                <SourceDetail id={job.id} version={metadata.data!.version} />
                <Link
                  className="text-link"
                  to={`/explore/relationships?job=${job.id}`}
                >
                  Xem quan hệ ngành và kỹ năng
                </Link>
              </article>
            ))
          )}
        </>
      )}
    </div>
  );
}

function SourceDetail({ id, version }: { id: string; version: string }) {
  const [open, setOpen] = useState(false);
  const detail = useQuery({
    queryKey: ["tinix", "detail", version, id],
    enabled: open,
    queryFn: ({ signal }) =>
      api<{ job: Record<string, unknown> }>(
        `/tinix/jobs/${id}?version=${version}`,
        { signal },
      ),
  });
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Xem mô tả và yêu cầu gốc</summary>
      {open &&
        (detail.isPending ? (
          <Loading />
        ) : detail.isError ? (
          <ErrorState error={detail.error} />
        ) : (
          <>
            <h4>Yêu cầu trong nguồn</h4>
            <p className="tinix-source-text">
              {String(detail.data.job.requirements || "Chưa có dữ liệu")}
            </p>
            <h4>Mô tả công việc</h4>
            <p className="tinix-source-text">
              {String(detail.data.job.job_description || "Chưa có dữ liệu")}
            </p>
          </>
        ))}
    </details>
  );
}
