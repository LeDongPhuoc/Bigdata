import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { ErrorState, Loading } from "../../components/ui";
import "./exploration.css";

export function DatasetSummary() {
  const meta = useQuery({
    queryKey: ["tinix", "metadata"],
    queryFn: ({ signal }) =>
      api<{
        statistics: { denominator: number };
        facets: Record<string, unknown[]>;
      }>("/tinix/metadata", { signal }),
  });
  return (
    <section
      className="panel dataset-summary"
      aria-label="Dữ liệu đang khai thác"
    >
      <h2>Dữ liệu tuyển dụng đang khai thác</h2>
      {meta.isPending ? (
        <Loading />
      ) : meta.isError ? (
        <ErrorState error={meta.error} retry={() => void meta.refetch()} />
      ) : (
        <>
          <div className="explore-metrics">
            {[
              ["Nội dung đại diện", meta.data.statistics.denominator],
              ["Ngành nghề", meta.data.facets.industries.length],
              ["Khu vực", meta.data.facets.locations.length],
              ["Kỹ năng tham khảo", meta.data.facets.skills.length],
            ].map(([label, count]) => (
              <article key={label}>
                <strong>{Number(count).toLocaleString("vi-VN")}</strong>
                <p>{label}</p>
              </article>
            ))}
          </div>
          <p>
            Toàn bộ dữ liệu lịch sử đã chuẩn hóa bằng Spark, truy vấn từ
            ArangoDB. Số tin nội bộ phục vụ ứng tuyển/giới thiệu được hiển thị
            riêng.
          </p>
          <div className="button-row source-workspace-links">
            <Link className="button primary" to="/jobs">
              Tra cứu tuyển dụng
            </Link>
            <Link className="button secondary" to="/explore/insights">
              Thống kê
            </Link>
            <Link className="button secondary" to="/explore/relationships">
              Quan hệ kỹ năng
            </Link>
          </div>
        </>
      )}
    </section>
  );
}
