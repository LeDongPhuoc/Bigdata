import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Search } from "lucide-react";
import { CareerSuggestions } from "./CareerSuggestions";

export function HomePage() {
  const navigate = useNavigate();
  return (
    <div className="career-workspace">
      <section className="job-search-hero">
        <h1>Tìm việc làm</h1>
        <form
          className="home-job-search"
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            const keyword = String(data.get("keyword") || "").trim();
            navigate(
              keyword ? "/jobs?" + new URLSearchParams({ keyword }) : "/jobs",
            );
          }}
        >
          <label className="search-input">
            <Search size={20} aria-hidden="true" />
            <span className="sr-only">Vị trí hoặc công ty</span>
            <input
              name="keyword"
              type="search"
              maxLength={160}
              placeholder="Tên công việc hoặc công ty"
            />
          </label>
          <button className="button primary" type="submit">
            Tìm kiếm
          </button>
        </form>
        <div className="workspace-links">
          <Link to="/jobs">Xem tất cả việc làm</Link>
          <Link to="/saved">Việc đã lưu</Link>
          <Link to="/cv">CV của tôi</Link>
        </div>
      </section>
      <section>
        <div className="section-heading">
          <h2>Việc làm gợi ý</h2>
          <Link className="text-link" to="/explore/career">
            Xem gợi ý <ArrowRight size={16} />
          </Link>
        </div>
        <p className="source-note">
          Tin tham khảo từ Tinix, chưa xác nhận còn tuyển.
        </p>
        <CareerSuggestions compact />
      </section>
    </div>
  );
}
