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
  const data = market.data;
  const n = (v: number) => v.toLocaleString("vi-VN");
  if (process) {
    if (!data) return <Loading />;
    const r = data.receipt;
    return (
      <div className="career-workspace">
        <Heading title="Nguồn dữ liệu" />
        <section className="panel">
          <h2>Tin tuyển dụng tham khảo</h2>
          <p>
            Tin tham khảo và thống kê trên trang đến từ bộ mô tả tuyển dụng
            Tinix. Các tin này chưa xác nhận còn tuyển.
          </p>
        </section>
        <section className="panel">
          <h2>Bản thống kê đang sử dụng</h2>
          <p>{n(r.distinct_ids)} mô tả tuyển dụng sau khi gộp trùng.</p>
          <p>
            Ngày xử lý:{" "}
            {new Date(r.created_at).toLocaleDateString("vi-VN", {
              timeZone: "Asia/Ho_Chi_Minh",
            })}
            .
          </p>
          <details>
            <summary>Thông tin xử lý dữ liệu</summary>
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
            <p className="source-text">
              Nguồn: {r.source_manifest_sha256}
              <br />
              Kết quả: {r.market_sha256}
            </p>
          </details>
        </section>
        <Link className="text-link" to="/market">
          Xem kỹ năng theo ngành
        </Link>
      </div>
    );
  }
  return (
    <div className="career-workspace">
      <Heading title="Kỹ năng theo ngành" />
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
        {!data ? (
          <Loading label="Đang tải thống kê…" />
        ) : (
          <>
            <p>
              Kỹ năng thường gặp trong <strong>{n(data.denominator)}</strong> mô
              tả tuyển dụng.
            </p>
            {!industry && (
              <p className="source-note">Chọn ngành để lọc theo năm.</p>
            )}
            <div className="market-bars">
              {data.skills.slice(0, 10).map((s) => (
                <div key={s.id}>
                  <div>
                    <span>{s.label}</span>
                    <strong>
                      {data.denominator
                        ? ((100 * s.count) / data.denominator).toLocaleString(
                            "vi-VN",
                            { maximumFractionDigits: 1 },
                          )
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
              <p>Chưa có số liệu kỹ năng cho lựa chọn này.</p>
            )}
          </>
        )}
      </section>
      {data && (
        <details className="panel">
          <summary>Kỹ năng thường đi cùng nhau</summary>
          <p className="muted">Tính trên toàn bộ dữ liệu Tinix.</p>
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
        </details>
      )}
      <p className="source-note">
        Nguồn Tinix. Tỷ lệ cho biết kỹ năng được nhắc đến trong bao nhiêu phần
        trăm mô tả đã chọn. <Link to="/data-process">Xem nguồn dữ liệu</Link>
      </p>
    </div>
  );
}
