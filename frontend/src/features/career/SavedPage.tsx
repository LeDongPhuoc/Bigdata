import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { api, params } from "../../lib/api";
import { Heading, ErrorState, Loading, Empty } from "../../components/ui";
import { type Listing, type Saved, useResumes, type Resume } from "./data";
import "./career.css";

export function SavedPage() {
  const [search, setSearch] = useSearchParams(),
    offset = Math.max(0, Number(search.get("offset")) || 0),
    resumes = useResumes();
  const saved = useQuery({
    queryKey: ["workspace", "saved", offset],
    queryFn: ({ signal }) =>
      api<Listing<Saved>>("/workspace/saved" + params({ offset, limit: 20 }), {
        signal,
      }),
  });
  return (
    <div className="career-workspace">
      <Heading title="Việc đã lưu">
        Theo dõi vị trí bạn quan tâm và chuẩn bị hồ sơ cho bước tiếp theo.
      </Heading>
      {saved.isPending ? (
        <Loading />
      ) : saved.isError ? (
        <ErrorState error={saved.error} />
      ) : !saved.data.items.length ? (
        <Empty title="Chưa có công việc đã lưu">
          <Link className="button primary" to="/jobs">
            Khám phá việc làm
          </Link>
        </Empty>
      ) : (
        <>
          {saved.data.items.map((item) => (
            <SavedItem
              key={item.id + item.revision}
              item={item}
              resumes={resumes.data?.items || []}
            />
          ))}
          <div className="pagination">
            <button
              className="button secondary"
              disabled={offset === 0}
              onClick={() =>
                setSearch({ offset: String(Math.max(0, offset - 20)) })
              }
            >
              Trang trước
            </button>
            <button
              className="button secondary"
              disabled={!saved.data.has_more}
              onClick={() => setSearch({ offset: String(offset + 20) })}
            >
              Trang sau
            </button>
          </div>
        </>
      )}
      {resumes.isError && <ErrorState error={resumes.error} />}
    </div>
  );
}
function SavedItem({ item, resumes }: { item: Saved; resumes: Resume[] }) {
  const cache = useQueryClient(),
    [stage, setStage] = useState(item.stage),
    [note, setNote] = useState(item.note),
    [resume, setResume] = useState(item.resume_id || "");
  const change = useMutation({
    mutationFn: (remove: boolean) =>
      api(`/workspace/saved/${item.id}`, {
        method: remove ? "DELETE" : "PATCH",
        revision: item.revision,
        ...(!remove
          ? { body: { stage, note, resume_id: resume || null } }
          : {}),
      }),
    onSuccess: () =>
      void cache.invalidateQueries({ queryKey: ["workspace", "saved"] }),
  });
  return (
    <article className="panel saved-item">
      <span className="reference-badge">Tham khảo · {item.year}</span>
      <h2>
        <Link
          to={`/opportunities/${item.source_job_id}?version=${item.source_version}`}
        >
          {item.title}
        </Link>
      </h2>
      <p>
        {item.company} · {item.location}
      </p>
      <div className="saved-preparation">
        <label>
          Tiến độ chuẩn bị
          <select
            aria-label="Tiến độ chuẩn bị"
            value={stage}
            onChange={(e) => setStage(e.target.value)}
          >
            <option value="saved">Đã lưu</option>
            <option value="preparing">Đang chuẩn bị hồ sơ</option>
            <option value="ready">Hồ sơ đã sẵn sàng</option>
          </select>
        </label>
        <label>
          CV sử dụng
          <select
            aria-label="CV sử dụng"
            value={resume}
            onChange={(e) => setResume(e.target.value)}
          >
            <option value="">Chưa chọn CV</option>
            {resumes.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        Ghi chú riêng
        <textarea
          aria-label="Ghi chú riêng"
          value={note}
          maxLength={2000}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Điểm cần bổ sung, điều bạn muốn tìm hiểu…"
        />
      </label>
      <div className="workspace-actions">
        <button
          disabled={change.isPending}
          className="button primary"
          onClick={() => change.mutate(false)}
        >
          Lưu chuẩn bị
        </button>
        <Link
          className="button secondary"
          to={{
            pathname: "/cv",
            search: new URLSearchParams({
              job: item.source_job_id,
              version: item.source_version,
              ...(resume ? { id: resume } : {}),
            }).toString(),
          }}
        >
          {resume ? "Mở CV đã chọn" : "Chuẩn bị CV"}
        </Link>
        <button
          disabled={change.isPending}
          className="button secondary"
          onClick={() => change.mutate(true)}
        >
          Bỏ lưu
        </button>
      </div>
      {change.isError && <ErrorState error={change.error} />}
    </article>
  );
}
