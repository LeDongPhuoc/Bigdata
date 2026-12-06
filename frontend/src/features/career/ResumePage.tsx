import {
  useEffect,
  useRef,
  useState,
  type MouseEvent,
  type RefObject,
} from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useMe } from "../../lib/query";
import { Heading, ErrorState, Loading, Empty } from "../../components/ui";
import { useResumes, type Resume, type Section, type Listing } from "./data";
import "./career.css";
import { ResumePreview } from "./ResumePreview";

const section = (): Section => ({
  organization: "",
  role: "",
  period: "",
  description: "",
});
const skillEntries = (value: string) =>
  value
    .split(/[;,\n]+/)
    .map((s) => s.trim())
    .filter(Boolean);
export function ResumePage() {
  const resumes = useResumes(),
    [search, setSearch] = useSearchParams(),
    me = useMe().data!;
  const { state } = useLocation();
  const [justSaved, setJustSaved] = useState("");
  const nextStep = useRef<HTMLDivElement>(null);
  const dirtyDraft = useRef(false);
  const confirmLeavingDraft = () =>
    !dirtyDraft.current ||
    window.confirm(
      "CV có thay đổi chưa lưu. Bạn muốn rời đi và bỏ các thay đổi này?",
    );
  const guardDraftLink = (event: MouseEvent<HTMLAnchorElement>) => {
    if (
      event.button === 0 &&
      !event.metaKey &&
      !event.ctrlKey &&
      !event.shiftKey &&
      !event.altKey &&
      !confirmLeavingDraft()
    ) {
      event.preventDefault();
    }
  };
  const id = search.get("id");
  const job = search.get("job");
  const version = search.get("version");
  const applicationJob = search.get("applicationJob");
  const changeResume = (value: string) => {
    const next = new URLSearchParams(search);
    next.set("id", value || "new");
    setSearch(next, { state });
  };
  const selected = id
    ? resumes.data?.items.find((r) => r.id === id)
    : resumes.data?.items[0];
  useEffect(() => {
    if (justSaved && justSaved === selected?.id) nextStep.current?.focus();
  }, [justSaved, selected?.id]);
  if (resumes.isPending) return <Loading />;
  if (resumes.isError) return <ErrorState error={resumes.error} />;
  if (id && id !== "new" && !selected)
    return (
      <Empty title="Bản CV không còn khả dụng">
        <Link to="/cv">Về CV của tôi</Link>
      </Empty>
    );
  const blank: Resume = {
    id: "",
    revision: "",
    name: "CV của tôi",
    full_name: me.display_name,
    title: me.profile.headline || "",
    email: "",
    phone: "",
    location: me.profile.location || "",
    summary: me.profile.professional_summary || "",
    skills: [],
    experience: [],
    education: [],
  };
  return (
    <div className="career-workspace">
      <Heading title="CV của tôi">
        Soạn CV riêng cho từng vị trí. Bạn có thể xuất PDF, đính kèm khi ứng
        tuyển hoặc dùng kỹ năng trong CV để xem gợi ý việc làm.
      </Heading>
      <div className="workspace-actions no-print">
        <label>
          Chọn bản CV
          <select
            aria-label="Chọn bản CV"
            value={selected?.id || ""}
            onChange={(e) => {
              if (!confirmLeavingDraft()) return;
              setJustSaved("");
              changeResume(e.target.value);
            }}
          >
            <option value="">Tạo CV mới</option>
            {resumes.data.items.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </label>
        <span className="muted">
          Tối đa 5 bản CV. Chỉ bạn có quyền đọc và chỉnh sửa.
        </span>
      </div>
      {justSaved && justSaved === selected?.id && (
        <p className="notice no-print" role="status">
          Đã lưu CV “{selected.name}”.
        </p>
      )}
      {(applicationJob || job) && (
        <div
          ref={nextStep}
          tabIndex={-1}
          className="notice no-print workspace-links"
        >
          {applicationJob ? (
            <Link
              to={{
                pathname: "/jobs/" + encodeURIComponent(applicationJob),
                search: selected
                  ? new URLSearchParams({ resume: selected.id }).toString()
                  : "",
                hash: "#apply",
              }}
              state={state}
              onClick={guardDraftLink}
            >
              Quay lại ứng tuyển
            </Link>
          ) : (
            <Link
              to={{
                pathname: "/opportunities/" + encodeURIComponent(job!),
                search: version
                  ? new URLSearchParams({ version }).toString()
                  : "",
              }}
              state={state}
              onClick={guardDraftLink}
            >
              Xem lại yêu cầu công việc
            </Link>
          )}
          {job && (
            <Link to="/saved" onClick={guardDraftLink}>
              Về việc đã lưu
            </Link>
          )}
          <Link
            to={
              selected
                ? "/cv?" + new URLSearchParams({ id: selected.id })
                : "/cv"
            }
            onClick={(event) => {
              guardDraftLink(event);
              if (!event.defaultPrevented) setJustSaved("");
            }}
          >
            Về CV của tôi
          </Link>
        </div>
      )}
      <ResumeEditor
        key={selected ? selected.id + selected.revision : "new"}
        initial={selected || blank}
        dirtyDraft={dirtyDraft}
        onSaved={(r) => {
          dirtyDraft.current = false;
          setJustSaved(r.id);
          changeResume(r.id);
        }}
      />
    </div>
  );
}
function ResumeEditor({
  initial,
  dirtyDraft,
  onSaved,
}: {
  initial: Resume;
  dirtyDraft: RefObject<boolean>;
  onSaved: (r: Resume) => void;
}) {
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const [draft, setDraft] = useState(initial),
    [skillText, setSkillText] = useState(initial.skills.join("; ")),
    cache = useQueryClient();
  const hasUnsavedChanges =
    JSON.stringify({ ...draft, skills: skillEntries(skillText) }) !==
    JSON.stringify(initial);
  useEffect(() => {
    dirtyDraft.current = hasUnsavedChanges;
    return () => {
      dirtyDraft.current = false;
    };
  }, [dirtyDraft, hasUnsavedChanges]);
  const change = (key: keyof Resume, value: string) =>
    setDraft((old) => ({ ...old, [key]: value }));
  const save = useMutation({
    mutationFn: () => {
      const {
        id,
        revision,
        name,
        full_name,
        title,
        email,
        phone,
        location,
        summary,
        experience,
        education,
      } = draft;
      const body = {
        name,
        full_name,
        title,
        email,
        phone,
        location,
        summary,
        experience,
        education,
      };
      return api<Resume>(
        id ? `/workspace/resumes/${id}` : "/workspace/resumes",
        {
          method: id ? "PUT" : "POST",
          ...(id ? { revision } : {}),
          body: {
            ...body,
            skills: skillEntries(skillText),
          },
        },
      );
    },
    onSuccess: (r) => {
      cache.setQueryData<Listing<Resume>>(["workspace", "resumes"], (old) => ({
        items: old?.items.some((item) => item.id === r.id)
          ? old.items.map((item) => (item.id === r.id ? r : item))
          : [r, ...(old?.items || [])],
        has_more: false,
      }));
      void cache.invalidateQueries({ queryKey: ["careerMatches"] });
      if (mounted.current) onSaved(r);
      void cache.invalidateQueries({ queryKey: ["workspace", "resumes"] });
    },
  });
  const remove = useMutation({
    mutationFn: () =>
      api(`/workspace/resumes/${initial.id}`, {
        method: "DELETE",
        revision: initial.revision,
      }),
    onSuccess: () => {
      cache.setQueryData<Listing<Resume>>(["workspace", "resumes"], (old) => ({
        items: (old?.items || []).filter((item) => item.id !== initial.id),
        has_more: false,
      }));
      void cache.invalidateQueries({ queryKey: ["workspace", "saved"] });
      void cache.invalidateQueries({ queryKey: ["careerMatches"] });
      if (mounted.current) onSaved({ ...initial, id: "" });
      void cache.invalidateQueries({ queryKey: ["workspace", "resumes"] });
    },
  });
  const sections = (
    kind: "experience" | "education",
    title: string,
    max: number,
  ) => (
    <fieldset className="resume-sections">
      <legend>{title}</legend>
      {draft[kind].map((entry, i) => (
        <div className="resume-section-editor" key={i}>
          {(
            [
              ["organization", "Đơn vị / trường"],
              ["role", "Vị trí / chuyên ngành"],
              ["period", "Thời gian"],
            ] as const
          ).map(([key, label]) => (
            <label key={key}>
              {label}
              <input
                aria-label={label}
                maxLength={key === "period" ? 80 : 160}
                value={entry[key]}
                onChange={(e) =>
                  setDraft((old) => ({
                    ...old,
                    [kind]: old[kind].map((s, n) =>
                      n === i ? { ...s, [key]: e.target.value } : s,
                    ),
                  }))
                }
              />
            </label>
          ))}
          <label>
            Nội dung
            <textarea
              aria-label="Nội dung"
              maxLength={3000}
              value={entry.description}
              onChange={(e) =>
                setDraft((old) => ({
                  ...old,
                  [kind]: old[kind].map((s, n) =>
                    n === i ? { ...s, description: e.target.value } : s,
                  ),
                }))
              }
            />
          </label>
          <button
            type="button"
            className="button secondary small"
            onClick={() =>
              setDraft((old) => ({
                ...old,
                [kind]: old[kind].filter((_, n) => n !== i),
              }))
            }
          >
            Xóa mục
          </button>
        </div>
      ))}
      <button
        type="button"
        className="button secondary"
        disabled={draft[kind].length >= max}
        onClick={() =>
          setDraft((old) => ({ ...old, [kind]: [...old[kind], section()] }))
        }
      >
        Thêm {title.toLowerCase()}
      </button>
    </fieldset>
  );
  return (
    <div className="resume-layout">
      <form
        className="panel resume-editor no-print"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <h2>Nội dung CV</h2>
        {(
          [
            ["name", "Tên bản CV", 120],
            ["full_name", "Họ và tên", 120],
            ["title", "Vị trí / chuyên môn", 160],
            ["email", "Email", 254],
            ["phone", "Điện thoại", 40],
            ["location", "Địa điểm", 160],
          ] as const
        ).map(([key, label, max]) => (
          <label key={key}>
            {label}
            <input
              aria-label={label}
              type={key === "email" ? "email" : "text"}
              required={key === "name"}
              maxLength={max}
              value={draft[key]}
              onChange={(e) => change(key, e.target.value)}
            />
          </label>
        ))}
        <label>
          Giới thiệu chuyên môn
          <textarea
            aria-label="Giới thiệu chuyên môn"
            maxLength={3000}
            value={draft.summary}
            onChange={(e) => change("summary", e.target.value)}
          />
        </label>
        <label>
          Kỹ năng chuyên môn
          <input
            aria-label="Kỹ năng chuyên môn"
            value={skillText}
            onChange={(e) => setSkillText(e.target.value)}
            placeholder="Kế toán thuế; Excel; giao tiếp…"
          />
        </label>
        <small>Tách các kỹ năng bằng dấu phẩy hoặc chấm phẩy.</small>
        {sections("experience", "Kinh nghiệm", 20)}
        {sections("education", "Học vấn", 10)}
        <div className="workspace-actions">
          <button className="button primary" disabled={save.isPending}>
            Lưu CV
          </button>
          <button
            type="button"
            className="button secondary"
            onClick={() => window.print()}
          >
            Xuất PDF / In
          </button>
          {initial.id && !hasUnsavedChanges && !save.isPending && (
            <Link
              className="button secondary"
              to={`/explore/career?resume=${initial.id}`}
            >
              Tìm việc theo CV này
            </Link>
          )}
          {initial.id && (
            <button
              type="button"
              className="button secondary"
              disabled={remove.isPending}
              onClick={() => {
                if (
                  window.confirm(
                    "Xóa bản CV này? Các công việc đã lưu sẽ bỏ chọn CV. Bản CV đã nộp trong đơn vẫn được giữ; rút đơn hoặc dừng chia sẻ tại chi tiết đơn để thu hồi.",
                  )
                )
                  remove.mutate();
              }}
            >
              Xóa CV
            </button>
          )}
        </div>
        {initial.id && hasUnsavedChanges && (
          <p role="status">Lưu thay đổi CV trước khi tìm việc theo bản này.</p>
        )}
        {(save.isError || remove.isError) && (
          <ErrorState error={save.error || remove.error} />
        )}
        <p className="source-footnote">
          Để tải CV, chọn “Lưu dưới dạng PDF” trong cửa sổ in.
        </p>
      </form>
      <ResumePreview
        data={{
          ...draft,
          skills: skillEntries(skillText),
        }}
      />
    </div>
  );
}
