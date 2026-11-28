import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { Search } from "lucide-react";
import { api, params } from "../../lib/api";
import { ErrorState, Heading, Loading, Empty } from "../../components/ui";
import { useSource, type Opportunity } from "./data";
import { OpportunityCard } from "./OpportunityCard";
import "./career.css";

export function DiscoveryPage() {
  const [search, setSearch] = useSearchParams(),
    metadata = useSource();
  const keyword = search.get("keyword") || "",
    industry = search.get("industry") || "",
    location = search.get("location") || "",
    after = search.get("after") || "";
  const [draft, setDraft] = useState(keyword);
  const jobs = useQuery({
    queryKey: [
      "discover",
      metadata.data?.version,
      keyword,
      industry,
      location,
      after,
    ],
    enabled: !!metadata.data,
    queryFn: ({ signal }) =>
      api<{ items: Opportunity[]; next: string | null }>(
        "/tinix/discover" +
          params({
            version: metadata.data!.version,
            keyword,
            industry,
            location,
            after,
          }),
        { signal },
      ),
  });
  const filter = (key: string, value: string) => {
    const next = new URLSearchParams(window.location.search);
    value ? next.set(key, value) : next.delete(key);
    next.delete("after");
    setSearch(next);
  };
  return (
    <div className="career-workspace">
      <Heading
        eyebrow="KHÁM PHÁ NGHỀ NGHIỆP"
        title="Tìm công việc phù hợp với bạn"
      >
        Tìm theo vị trí, công ty, lĩnh vực và nơi bạn muốn làm việc.
      </Heading>
      <form
        className="discovery-search panel"
        onSubmit={(e) => {
          e.preventDefault();
          filter("keyword", draft);
        }}
      >
        <label>
          <span>Vị trí hoặc công ty</span>
          <div className="search-input">
            <Search size={19} />
            <input
              aria-label="Vị trí hoặc công ty"
              placeholder="Tên công việc, công ty…"
              value={draft}
              maxLength={160}
              onChange={(e) => setDraft(e.target.value)}
            />
          </div>
        </label>
        <label>
          <span>Ngành nghề</span>
          <select
            aria-label="Ngành nghề"
            value={industry}
            onChange={(e) => filter("industry", e.target.value)}
          >
            <option value="">Tất cả ngành nghề</option>
            {metadata.data?.facets.industries.map((r) => (
              <option key={r.id} value={r.id}>
                {r.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>Khu vực</span>
          <select
            aria-label="Khu vực"
            value={location}
            onChange={(e) => filter("location", e.target.value)}
          >
            <option value="">Tất cả khu vực</option>
            {metadata.data?.facets.locations.map((r) => (
              <option key={r.id} value={r.id}>
                {r.label}
              </option>
            ))}
          </select>
        </label>
        <button className="button primary">Tìm kiếm</button>
      </form>
      <div className="section-heading">
        <h2>{keyword ? `Kết quả cho “${keyword}”` : "Khám phá công việc"}</h2>
        <div className="workspace-links">
          <Link to="/explore/career">Dành cho bạn</Link>
          <Link to="/saved">Việc đã lưu</Link>
          <Link to="/jobs?source=internal">Tin có thể ứng tuyển</Link>
        </div>
      </div>
      {metadata.isError ? (
        <ErrorState
          error={metadata.error}
          retry={() => void metadata.refetch()}
        />
      ) : jobs.isError ? (
        <ErrorState error={jobs.error} retry={() => void jobs.refetch()} />
      ) : jobs.isPending ? (
        <Loading />
      ) : !jobs.data.items.length ? (
        <Empty title="Chưa tìm thấy công việc">
          Thử từ khóa khác hoặc mở rộng khu vực, ngành nghề.
        </Empty>
      ) : (
        <>
          <div className="opportunity-grid">
            {jobs.data.items.map((job) => (
              <OpportunityCard key={job.id} job={job} />
            ))}
          </div>
          <div className="pagination">
            <button
              className="button secondary"
              disabled={!after}
              onClick={() => filter("after", "")}
            >
              Về trang đầu
            </button>
            {jobs.data.next && (
              <button
                className="button secondary"
                onClick={() => {
                  const next = new URLSearchParams(search);
                  next.set("after", jobs.data.next!);
                  setSearch(next);
                }}
              >
                Xem thêm công việc
              </button>
            )}
          </div>
        </>
      )}
      <p className="source-footnote">
        Các vị trí gắn nhãn Tham khảo giúp bạn tìm hiểu yêu cầu nghề nghiệp từ
        dữ liệu tuyển dụng lịch sử.{" "}
        <Link to="/market">Khám phá thị trường</Link> ·{" "}
        <Link to="/data-process">Thông tin dữ liệu</Link>
      </p>
    </div>
  );
}
