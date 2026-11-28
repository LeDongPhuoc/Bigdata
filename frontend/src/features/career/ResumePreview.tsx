import type { Resume } from "./data";
import "./career.css";

export function ResumePreview({
  data,
  label = "Xem trước CV",
}: {
  data: Omit<Resume, "id" | "revision">;
  label?: string;
}) {
  return (
    <article className="resume-paper" aria-label={label}>
      <header>
        <h1>{data.full_name || "Họ và tên"}</h1>
        <h2>{data.title || "Vị trí chuyên môn"}</h2>
        <p>
          {[data.email, data.phone, data.location].filter(Boolean).join(" · ")}
        </p>
      </header>
      {data.summary && (
        <section>
          <h3>Giới thiệu</h3>
          <p>{data.summary}</p>
        </section>
      )}
      {data.skills.length > 0 && (
        <section>
          <h3>Kỹ năng</h3>
          <p>{data.skills.join(" · ")}</p>
        </section>
      )}
      {(
        [
          ["experience", "Kinh nghiệm"],
          ["education", "Học vấn"],
        ] as const
      ).map(
        ([kind, title]) =>
          data[kind].length > 0 && (
            <section key={kind}>
              <h3>{title}</h3>
              {data[kind].map((item, i) => (
                <div key={i}>
                  <h4>{item.role}</h4>
                  <p>
                    <strong>{item.organization}</strong>
                    {item.period && ` · ${item.period}`}
                  </p>
                  <p>{item.description}</p>
                </div>
              ))}
            </section>
          ),
      )}
    </article>
  );
}
