import { Link } from "react-router-dom";
import { ArrowRight, Bookmark, FileText, Compass } from "lucide-react";
import { useMe } from "../../lib/query";
import { Heading } from "../../components/ui";
import { CareerSuggestions } from "./CareerSuggestions";

export function HomePage() {
  const user = useMe().data!;
  return (
    <>
      <Heading
        eyebrow="HÀNH TRÌNH NGHỀ NGHIỆP"
        title={`Chào ${user.display_name}`}
      >
        Chuẩn bị hồ sơ, khám phá công việc và tìm hướng phát triển kỹ năng.
      </Heading>
      <section className="welcome-banner">
        <div>
          <span className="banner-label">BƯỚC TIẾP THEO CỦA BẠN</span>
          <h2>
            Đúng chuyên môn.
            <br />
            Thêm cơ hội mới.
          </h2>
          <p>
            Bắt đầu từ công việc bạn quan tâm, chuẩn bị một CV thể hiện thế mạnh
            của mình.
          </p>
          <div className="workspace-actions">
            <Link className="button light" to="/jobs">
              Tìm việc làm <ArrowRight size={17} />
            </Link>
            <Link className="button light" to="/cv">
              Tạo CV
            </Link>
          </div>
        </div>
      </section>
      <div className="overview-grid career-shortcuts">
        <Link className="overview-card" to="/cv">
          <FileText size={24} />
          <div>
            <strong>CV của tôi</strong>
            <span>Soạn, lưu và xuất hồ sơ</span>
          </div>
          <ArrowRight size={17} />
        </Link>
        <Link className="overview-card" to="/saved">
          <Bookmark size={24} />
          <div>
            <strong>Việc đã lưu</strong>
            <span>Theo dõi cơ hội và chuẩn bị hồ sơ</span>
          </div>
          <ArrowRight size={17} />
        </Link>
        <Link className="overview-card" to="/market">
          <Compass size={24} />
          <div>
            <strong>Thị trường & kỹ năng</strong>
            <span>Tìm hiểu chuyên môn được quan tâm</span>
          </div>
          <ArrowRight size={17} />
        </Link>
      </div>
      <section>
        <div className="section-heading">
          <h2>Dành cho bạn</h2>
          <Link className="text-link" to="/explore/career">
            Xem tất cả <ArrowRight size={16} />
          </Link>
        </div>
        <CareerSuggestions compact />
      </section>
      <section className="panel" style={{ marginTop: 24 }}>
        <h2>Kết nối và ứng tuyển</h2>
        <p>
          Khám phá tin do hệ thống quản lý, gửi đơn ứng tuyển và tìm cơ hội qua
          người quen.
        </p>
        <div className="workspace-links">
          <Link to="/jobs?source=internal">Việc có thể ứng tuyển</Link>
          <Link to="/applications">Đơn của tôi</Link>
          <Link to="/network">Mạng lưới của tôi</Link>
        </div>
      </section>
    </>
  );
}
