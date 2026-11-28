import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { api, params } from "../../lib/api";
import { Heading, ErrorState, Loading } from "../../components/ui";
import { useSource } from "./data";
import "./career.css";

type Market = {
  denominator: number;
  skills: { id: string; label: string; count: number }[];
  pairs: {
    a: string;
    b: string;
    a_label: string;
    b_label: string;
    count: number;
    jaccard: number;
  }[];
  receipt: {
    engine: string;
    spark_version: string;
    application_id: string;
    master: string;
    source_rows: number;
    distinct_ids: number;
    source_parts_verified: number;
    industry_year_groups: number;
    skill_pairs: number;
    duration_seconds: number;
    created_at: string;
    source_manifest_sha256: string;
    market_sha256: string;
    operations: string[];
  };
};
export function MarketPage({ process = false }: { process?: boolean }) {
  const meta = useSource(),
    [search, setSearch] = useSearchParams(),
    industry = search.get("industry") || "",
    year = search.get("year") || "";
  const market = useQuery({
    queryKey: ["market", meta.data?.version, industry, year],
    enabled: !!meta.data,
    queryFn: ({ signal }) =>
      api<Market>(
        "/tinix/market" +
          params({
            version: meta.data!.version,
            industry,
            year: industry ? year : "",
          }),
        { signal },
      ),
  });
  if (meta.isError || market.isError)
    return (
      <ErrorState
        error={meta.error || market.error}
        retry={() => {
          void meta.refetch();
          void market.refetch();
        }}
      />
    );
  if (!market.data) return <Loading />;
  const data = market.data,
    r = data.receipt,
    n = (v: number) => v.toLocaleString("vi-VN");
  if (process)
    return (
      <div className="career-workspace">
        <Heading
          eyebrow="NGUỒN VÀ PHƯƠNG PHÁP"
          title="Quy trình dữ liệu và khai thác"
        >
          Kết quả xử lý đã chạy và các truy vấn phục vụ chức năng của hệ thống.
        </Heading>
        <section className="panel">
          <h2>Luồng hoạt động</h2>
          <div className="processing-flow">
            Dữ liệu gốc → Spark chuẩn hóa → Parquet & tổng hợp → ArangoDB → Tìm
            việc, gợi ý & thị trường
          </div>
          <p>
            Spark xử lý theo lô; mở trang hoặc đổi bộ lọc không khởi động lại
            Spark. API đọc các kết quả đã xuất bản và truy vấn ArangoDB để trả
            lời tương tác.
          </p>
        </section>
        <section className="panel">
          <h2>Lượt xử lý thống kê đã hoàn tất</h2>
          <dl className="processing-receipt">
            {Object.entries({
              "Công cụ": `${r.engine} ${r.spark_version}`,
              "Ứng dụng": r.application_id,
              "Chế độ chạy": r.master,
              "Số nội dung": n(r.source_rows),
              "ID phân biệt": n(r.distinct_ids),
              "Phần Parquet đã đối chiếu hash": r.source_parts_verified,
              "Nhóm ngành / năm": r.industry_year_groups,
              "Cặp kỹ năng": n(r.skill_pairs),
              "Thời gian chạy (giây)": r.duration_seconds,
              "Hoàn tất": new Date(r.created_at).toLocaleString("vi-VN"),
            }).map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
          <p>{r.operations.join(" → ")}</p>
          <details>
            <summary>Định danh nguồn và kết quả</summary>
            <p className="source-text">
              Nguồn: {r.source_manifest_sha256}
              <br />
              Kết quả: {r.market_sha256}
            </p>
          </details>
        </section>
        <section className="panel">
          <h2>ArangoDB được dùng ở đâu?</h2>
          <ul>
            <li>
              ArangoSearch lập chỉ mục tiêu đề / công ty, kết hợp AQL lọc ngành
              và khu vực.
            </li>
            <li>
              Cạnh công việc–kỹ năng tạo đường hai bước để tìm các việc có kỹ
              năng chung.
            </li>
            <li>
              Hồ sơ, CV, việc đã lưu và đơn ứng tuyển được lưu thành document,
              có quyền chủ sở hữu và kiểm soát phiên bản.
            </li>
            <li>
              Mạng lưới giới thiệu dùng các quan hệ được người dùng xác nhận,
              giữ riêng với quan hệ trích từ tin tuyển dụng.
            </li>
          </ul>
        </section>
        <div className="workspace-links">
          <Link to="/jobs">Thử tìm kiếm</Link>
          <Link to="/market">Xem thống kê Spark</Link>
          <Link to="/explore/relationships">Khám phá đồ thị</Link>
        </div>
      </div>
    );
  return (
    <div className="career-workspace">
      <Heading eyebrow="GÓC NHÌN NGHỀ NGHIỆP" title="Thị trường & kỹ năng">
        Tìm hiểu kỹ năng thường được đề cập trong các mô tả tuyển dụng.
      </Heading>
      <section className="panel">
        <div className="saved-preparation">
          <label>
            Ngành nghề
            <select
              value={industry}
              onChange={(e) =>
                setSearch(e.target.value ? { industry: e.target.value } : {})
              }
            >
              <option value="">Tất cả ngành</option>
              {meta.data?.facets.industries.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Năm dữ liệu
            <select
              disabled={!industry}
              value={year}
              onChange={(e) =>
                setSearch({
                  industry,
                  ...(e.target.value ? { year: e.target.value } : {}),
                })
              }
            >
              <option value="">Tất cả năm</option>
              {meta.data?.statistics.years.map(({ value: y }) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
        </div>
        <p>
          <strong>{n(data.denominator)}</strong> nội dung trong phạm vi đã chọn
        </p>
        <div className="market-bars">
          {data.skills.slice(0, 15).map((s) => (
            <div key={s.id}>
              <div>
                <span>{s.label}</span>
                <strong>
                  {n(s.count)} ·{" "}
                  {data.denominator
                    ? ((100 * s.count) / data.denominator).toFixed(1)
                    : 0}
                  %
                </strong>
              </div>
              <div className="market-bar">
                <span
                  style={{
                    width: `${data.denominator ? (100 * s.count) / data.denominator : 0}%`,
                  }}
                />
              </div>
            </div>
          ))}
        </div>
        {!data.skills.length && (
          <p>Chưa có kỹ năng được nhận diện trong phạm vi này.</p>
        )}
      </section>
      <section className="panel">
        <h2>Kỹ năng thường xuất hiện cùng nhau</h2>
        <p className="muted">
          Thống kê trên toàn bộ nguồn dữ liệu, độc lập với bộ lọc phía trên.
        </p>
        <div className="skill-pair-grid">
          {data.pairs.slice(0, 12).map((p) => (
            <div key={p.a + p.b}>
              <strong>
                {p.a_label} + {p.b_label}
              </strong>
              <span>{n(p.count)} nội dung cùng đề cập</span>
            </div>
          ))}
        </div>
      </section>
      <details className="panel">
        <summary>Cách tính và nguồn dữ liệu</summary>
        <p>
          Đếm nội dung phân biệt sau gộp trùng; mỗi nội dung có thể thuộc nhiều
          ngành và nhắc nhiều kỹ năng. Tỷ lệ kỹ năng dùng số nội dung trong đúng
          phạm vi làm mẫu số. Đây là dữ liệu lịch sử, không đại diện toàn bộ tin
          đang tuyển và không khẳng định các kỹ năng đều bắt buộc.
        </p>
        <p>
          Kết quả được tính bằng Apache Spark, xuất bản cùng phiên bản nguồn và
          đọc từ ArangoDB.
        </p>
        <Link to="/data-process">Xem lượt xử lý và kiến trúc dữ liệu</Link>
      </details>
    </div>
  );
}
