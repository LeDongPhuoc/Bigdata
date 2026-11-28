import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { Empty, ErrorState, Field, Loading } from "../../components/ui";
import { SourceGraph } from "./SourceGraph";
import "./exploration.css";

type Count = { value: string | number; count: number };
type Meta = {
  version: string;
  run: string;
  quality: {
    counts: { jobs_with_skill_mentions: number };
    distributions: Record<string, Count[]>;
  };
  facets: Record<string, { id: string; label: string }[]>;
  statistics: {
    denominator: number;
    years: Count[];
    locations: Count[];
    industries: Count[];
    skills: Count[];
  };
};
type Job = {
  id: string;
  title: string | null;
  company: string | null;
  year: number;
  location: string | null;
  salary_source: string | null;
  duplicate_count: number;
};
type JobDetail = { job: Record<string, unknown> };
const number = (value: number) => value.toLocaleString("vi-VN");

function Bars({ rows }: { rows: Count[] }) {
  const max = Math.max(1, ...rows.map((row) => row.count));
  return (
    <div className="tinix-bars">
      {rows.slice(0, 10).map((row) => (
        <div key={row.value}>
          <span>{row.value}</span>
          <strong>{number(row.count)}</strong>
          <progress
            value={row.count}
            max={max}
            aria-label={`${row.value}: ${number(row.count)}`}
          />
        </div>
      ))}
    </div>
  );
}

export function RecruitmentAnalyticsPage({
  mode = "analytics",
}: {
  mode?: "analytics" | "browse" | "graph";
}) {
  const metadata = useQuery({
    queryKey: ["tinix", "metadata"],
    queryFn: ({ signal }) => api<Meta>("/tinix/metadata", { signal }),
  });
  if (metadata.isPending)
    return <Loading label="Đang tải dữ liệu phân tích…" />;
  if (metadata.isError)
    return (
      <ErrorState
        error={metadata.error}
        retry={() => void metadata.refetch()}
      />
    );
  return (
    <Dataset key={metadata.data.version} meta={metadata.data} mode={mode} />
  );
}

function Dataset({
  meta,
  mode,
}: {
  meta: Meta;
  mode: "analytics" | "browse" | "graph";
}) {
  const [search, setSearch] = useSearchParams();
  const filters = {
    year: search.get("year") || "",
    industry: search.get("industry") || "",
    location: search.get("location") || "",
    skill: search.get("skill") || "",
  };
  const [after, setAfter] = useState("");
  const [history, setHistory] = useState<string[]>([]);
  const selected = search.get("job") || "";
  const setSelected = (id: string) => {
    const next = new URLSearchParams(window.location.search);
    id ? next.set("job", id) : next.delete("job");
    setSearch(next);
  };
  const params = new URLSearchParams({ version: meta.version });
  Object.entries(filters).forEach(([key, value]) => {
    if (value) params.set(key, value);
  });
  const query = params.toString();
  useEffect(() => {
    setAfter("");
    setHistory([]);
  }, [query]);
  const summary = useQuery({
    queryKey: ["tinix", "summary", query],
    queryFn: ({ signal }) =>
      api<{ total: number; years: Count[] }>(`/tinix/summary?${query}`, {
        signal,
      }),
  });
  const jobs = useQuery({
    queryKey: ["tinix", "jobs", query, after],
    queryFn: ({ signal }) =>
      api<{ items: Job[]; next: string | null }>(
        `/tinix/jobs?${query}&after=${after}`,
        { signal },
      ),
  });
  const cohort = useQuery({
    queryKey: ["tinix", "cohort-skills", query],
    enabled: mode === "analytics",
    queryFn: ({ signal }) =>
      api<{ denominator: number; skills: Count[]; engine: string }>(
        `/tinix/cohort-skills?${query}`,
        { signal },
      ),
  });
  const detail = useQuery({
    queryKey: ["tinix", "detail", meta.version, selected],
    enabled: !!selected,
    queryFn: ({ signal }) =>
      api<JobDetail>(`/tinix/jobs/${selected}?version=${meta.version}`, {
        signal,
      }),
  });
  const filtered = Object.values(filters).some(Boolean);
  return (
    <div className={`tinix-page mode-${mode}`}>
      <section className="panel">
        <p className="eyebrow">DỮ LIỆU TUYỂN DỤNG LỊCH SỬ</p>
        <h2>
          {mode === "browse"
            ? "Tra cứu dữ liệu tuyển dụng"
            : mode === "graph"
              ? "Khám phá quan hệ ngành nghề và kỹ năng"
              : "Phân tích dữ liệu tuyển dụng"}
        </h2>
        <p>
          Nguồn: Tinix Vietnam Job Descriptions. Dữ liệu lịch sử, không xác nhận
          tin còn tuyển.
        </p>
        <div className="button-row source-workspace-links">
          <Link className="text-link" to={`/explore/browse?${search}`}>
            Tra cứu
          </Link>
          <Link className="text-link" to={`/explore/insights?${search}`}>
            Thống kê cùng bộ lọc
          </Link>
          <Link className="text-link" to={`/explore/relationships?${search}`}>
            Graph cùng bộ lọc
          </Link>
          <Link className="text-link" to="/explore/career">
            Đối chiếu hồ sơ
          </Link>
        </div>
        <details>
          <summary>Thông tin nguồn và phiên bản dữ liệu</summary>
          <p>
            Đợt xử lý: {meta.run}. Mã phiên bản: {meta.version}.
          </p>
        </details>
        <div className="explore-metrics">
          <article>
            <strong>606.878</strong>
            <p>Dòng dữ liệu gốc</p>
          </article>
          <article>
            <strong>{number(meta.statistics.denominator)}</strong>
            <p>Nội dung đại diện sau gộp trùng</p>
          </article>
          <article>
            <strong>30.283</strong>
            <p>Dòng trùng dư, vẫn giữ trong raw/lineage</p>
          </article>
        </div>
        <details>
          <summary>Vì sao còn 576.595 nội dung?</summary>
          <p>
            Spark so sánh chính xác 13 trường ngoài ID, có cả năm nguồn. Những
            dòng có cùng nội dung được gom thành nhóm; ID nhỏ nhất là đại diện.
            606.878 − 30.283 = 576.595. Không loại tin chỉ vì thiếu lương, địa
            điểm hoặc kỹ năng. Raw giữ đủ 606.878 dòng; bảng lineage giữ liên
            kết từ mỗi ID gốc đến đại diện.
          </p>
          <p>
            Đây là số nhóm nội dung theo quy tắc gộp trùng, chưa chứng minh số
            vị trí tuyển dụng độc lập. Năm khác nhau vẫn là nhóm riêng.
          </p>
        </details>
      </section>
      <section className="panel">
        <h3>Bộ lọc phân tích</h3>
        <div className="tinix-filters">
          {(
            [
              ["year", "Năm nguồn"],
              ["industry", "Ngành nghề"],
              ["location", "Khu vực"],
              ["skill", "Kỹ năng được nhắc"],
            ] as const
          ).map(([key, label]) => (
            <Field key={key} id={`tinix-${key}`} label={label}>
              <select
                id={`tinix-${key}`}
                value={filters[key]}
                onChange={(event) => {
                  const next = new URLSearchParams(window.location.search);
                  event.target.value
                    ? next.set(key, event.target.value)
                    : next.delete(key);
                  next.delete("job");
                  setSearch(next);
                  setAfter("");
                  setHistory([]);
                }}
              >
                <option value="">Tất cả</option>
                {(key === "year"
                  ? meta.statistics.years.map((row) => ({
                      id: String(row.value),
                      label: String(row.value),
                    }))
                  : meta.facets[
                      {
                        industry: "industries",
                        location: "locations",
                        skill: "skills",
                      }[key]
                    ]
                ).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </select>
            </Field>
          ))}
        </div>
        <button
          className="button secondary"
          onClick={() => {
            setSearch({});
            setAfter("");
            setHistory([]);
          }}
        >
          Xóa bộ lọc
        </button>
        <p className="muted">
          Bộ lọc kết hợp bằng giao tập; mỗi nội dung được đếm một lần. Địa điểm
          theo nhãn nguồn/lịch sử; chưa rõ địa điểm vẫn được giữ trong toàn tập.
        </p>
        {summary.isPending ? (
          <Loading />
        ) : summary.isError ? (
          <ErrorState
            error={summary.error}
            retry={() => void summary.refetch()}
          />
        ) : (
          <>
            <h3>{number(summary.data.total)} nội dung phù hợp</h3>
            <Bars rows={summary.data.years} />
            <p className="muted">
              Số liệu trên toàn bộ phạm vi đã lọc; năm nguồn không là ngày đăng
              hay tốc độ tăng trưởng thị trường.
            </p>
          </>
        )}
      </section>
      {mode === "analytics" && (
        <section className="panel" aria-label="Kỹ năng theo bộ lọc">
          <h3>Kỹ năng trong phạm vi đã lọc</h3>
          {cohort.isPending ? (
            <Loading />
          ) : cohort.isError ? (
            <ErrorState
              error={cohort.error}
              retry={() => void cohort.refetch()}
            />
          ) : (
            <>
              <p>
                Mẫu số: {number(cohort.data.denominator)} nội dung. Mỗi cặp nội
                dung–kỹ năng được đếm một lần; một nội dung có thể nhắc nhiều kỹ
                năng. Kết quả từ{" "}
                {cohort.data.engine === "ArangoDB AQL"
                  ? "truy vấn ArangoDB theo bộ lọc"
                  : "bảng tổng hợp Spark đã lưu"}
                .
              </p>
              {cohort.data.skills.length ? (
                <Bars rows={cohort.data.skills} />
              ) : (
                <p>
                  Chưa có kỹ năng khớp dictionary trong phạm vi này; không đồng
                  nghĩa không yêu cầu kỹ năng.
                </p>
              )}
            </>
          )}
        </section>
      )}
      {mode === "graph" && !selected && (
        <p className="notice">
          Chọn một nội dung bên dưới để xem quan hệ thật trong ArangoDB. Bộ lọc
          thu hẹp danh sách gốc; graph hiển thị các nhãn trực tiếp của nội dung
          được chọn, kể cả nhãn ngoài bộ lọc.
        </p>
      )}
      <section className="panel tinix-results">
        <details open={mode !== "graph" || !selected}>
          <summary>Nội dung tuyển dụng trong phạm vi đã lọc</summary>
          <h3>Danh sách nội dung phù hợp</h3>
          {jobs.isPending ? (
            <Loading />
          ) : jobs.isError ? (
            <ErrorState error={jobs.error} retry={() => void jobs.refetch()} />
          ) : (
            <>
              {!jobs.data.items.length ? (
                <Empty title="Không có nội dung phù hợp" />
              ) : (
                <div className="tinix-job-list">
                  {jobs.data.items.map((job) => (
                    <article key={job.id}>
                      <button
                        className="text-link"
                        onClick={() => setSelected(job.id)}
                      >
                        {job.title || "Chưa có tiêu đề"}
                      </button>
                      <p>
                        {job.company || "Thiếu nhãn công ty"} · {job.year}
                      </p>
                      <small>
                        {job.location || "Chưa xác định địa điểm"} · Lương gốc:{" "}
                        {job.salary_source || "Chưa có"} · {job.duplicate_count}{" "}
                        dòng nguồn
                      </small>
                    </article>
                  ))}
                </div>
              )}
              <div className="tinix-pagination">
                <button
                  className="button secondary"
                  disabled={!history.length}
                  onClick={() => {
                    setAfter(history[history.length - 1]);
                    setHistory(history.slice(0, -1));
                  }}
                >
                  Trang trước
                </button>
                <button
                  className="button secondary"
                  disabled={!jobs.data.next}
                  onClick={() => {
                    setHistory([...history, after]);
                    setAfter(jobs.data.next!);
                  }}
                >
                  Trang sau
                </button>
              </div>
            </>
          )}
        </details>
      </section>
      {selected && (
        <section className="panel tinix-detail" aria-label="Chi tiết nội dung">
          <button className="button secondary" onClick={() => setSelected("")}>
            Đóng chi tiết
          </button>
          {detail.isPending ? (
            <Loading />
          ) : detail.isError ? (
            <ErrorState error={detail.error} />
          ) : (
            <>
              <h3>{String(detail.data.job.job_title || "Chưa có tiêu đề")}</h3>
              {mode === "graph" && (
                <SourceGraph id={selected} version={meta.version} />
              )}
              <details open={mode !== "graph"} className="source-description">
                <summary>Mô tả và yêu cầu trong nguồn</summary>
                {[
                  ["location", "Địa điểm gốc"],
                  ["salary", "Lương gốc"],
                  ["job_industry", "Ngành nguồn"],
                  ["requirements", "Yêu cầu"],
                  ["job_description", "Mô tả công việc"],
                  ["benefits", "Quyền lợi"],
                ].map(([key, title]) => (
                  <div key={key}>
                    <h4>{title}</h4>
                    <p className="tinix-source-text">
                      {String(detail.data.job[key] || "Chưa có dữ liệu")}
                    </p>
                  </div>
                ))}
                <details>
                  <summary>Cấu trúc chuẩn hóa và trạng thái chất lượng</summary>
                  <pre className="tinix-json">
                    {JSON.stringify(detail.data.job.normalized_v2, null, 2)}
                  </pre>
                </details>
              </details>
              {mode !== "graph" && (
                <SourceGraph id={selected} version={meta.version} />
              )}
            </>
          )}
        </section>
      )}
      {mode === "analytics" && (
        <section className="panel">
          <h3>Thống kê tổng hợp — toàn bộ 576.595 nội dung</h3>
          <p>
            {filtered
              ? "Các biểu đồ bên dưới vẫn là toàn tập, không áp dụng bộ lọc bên trên. "
              : ""}
            Một nội dung có thể thuộc nhiều ngành/vùng/kỹ năng; tổng các nhóm có
            thể vượt mẫu số. Kỹ năng là mention có bằng chứng, không mặc định là
            yêu cầu bắt buộc.
          </p>
          <div className="explore-analytics-grid">
            {(
              [
                ["locations", "Địa điểm"],
                ["industries", "Ngành"],
                ["skills", "Kỹ năng"],
              ] as const
            ).map(([key, label]) => (
              <div key={key}>
                <h4>{label} — Top 10</h4>
                <Bars rows={meta.statistics[key]} />
              </div>
            ))}
          </div>
          <p className="notice">
            Chưa công bố thống kê lương vì còn ngoại lệ cần xác minh. Lương gốc
            giữ nguyên USD/VND và chu kỳ; không tự gán tháng hoặc biến dữ liệu
            thiếu thành 0. Nhãn công ty chưa xác minh pháp nhân. Graph nằm trong
            chi tiết nội dung; gợi ý ở tab Theo hồ sơ của bạn có thể dùng kỹ
            năng từ CV đã soạn và lưu trong hệ thống. Chưa hỗ trợ tải lên và
            trích xuất nội dung từ tệp PDF/DOCX.
          </p>
        </section>
      )}
      {mode === "analytics" && (
        <section className="panel">
          <h3>Độ phủ và dữ liệu chưa xác định — toàn tập</h3>
          <p>
            {number(meta.quality.counts.jobs_with_skill_mentions)} nội dung có
            kỹ năng khớp dictionary; phần còn lại không đồng nghĩa không yêu cầu
            kỹ năng. Các trạng thái dưới đây áp dụng trên{" "}
            {number(meta.statistics.denominator)} nội dung, không theo bộ lọc.
          </p>
          <div className="explore-analytics-grid">
            {(
              [
                ["normalized_v2.locations.status", "Trạng thái địa điểm"],
                ["normalized_v2.industries.status", "Trạng thái ngành"],
              ] as const
            ).map(([key, label]) => (
              <div key={key}>
                <h4>{label}</h4>
                <Bars rows={meta.quality.distributions[key]} />
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
