import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import type { components } from "../../lib/api.generated";
import type { Page, Job } from "../../lib/types";
import { api } from "../../lib/api";
import { useResumes } from "../career/data";
import { privateQuery } from "../../lib/query";
import {
  Empty,
  ErrorState,
  Heading,
  Loading,
  Pagination,
} from "../../components/ui";

export type Application = components["schemas"]["Application"];
export const applicationStates: Record<string, string> = {
  submitted: "Đã gửi",
  reviewing: "Đang xem xét",
  interview: "Phỏng vấn",
  offered: "Đề nghị tuyển dụng",
  rejected: "Đã từ chối",
  withdrawn: "Đã rút",
};
const states = applicationStates;

export function ApplyToInternalJob({ jobId }: { jobId: string }) {
  const [consent, setConsent] = useState(false);
  const [search, setSearch] = useSearchParams();
  const resumeId = search.get("resume") || "";
  const { hash, state } = useLocation();
  useEffect(() => {
    if (hash === "#apply") document.getElementById("apply")?.scrollIntoView();
  }, [hash]);
  const resumes = useResumes();
  const cache = useQueryClient();
  const resumeUnavailable =
    !!resumeId && !resumes.data?.items.some((r) => r.id === resumeId);
  const existing = useQuery({
    queryKey: ["applications", "job", jobId],
    queryFn: ({ signal }) =>
      api<Page<Application>>(`/applications/me?job_id=${jobId}&limit=1`, {
        signal,
      }),
  });
  const submit = useMutation({
    mutationFn: () =>
      api<Application>(`/jobs/${jobId}/applications`, {
        method: "POST",
        body: { consent, resume_id: resumeId || null },
      }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["applications"] }),
  });
  return (
    <section id="apply" className="panel" aria-label="Ứng tuyển tin nội bộ">
      <h2>Ứng tuyển vị trí này</h2>
      <p>Chọn một bản CV đã lưu để gửi cùng đơn ứng tuyển.</p>
      {existing.isPending ? (
        <Loading />
      ) : existing.isError ? (
        <ErrorState
          error={existing.error}
          retry={() => void existing.refetch()}
        />
      ) : submit.isSuccess ? (
        <p role="status">Đã gửi đơn ứng tuyển.</p>
      ) : existing.data.items.length ? (
        <p>
          Đã có đơn cho tin này:{" "}
          <strong>
            {states[existing.data.items[0].status] ||
              existing.data.items[0].status}
          </strong>
          . Theo dõi trong danh sách đơn của bạn.
        </p>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (consent && !resumeUnavailable) submit.mutate();
          }}
        >
          <label>
            CV đính kèm
            <select
              aria-label="CV đính kèm"
              value={resumeId}
              onChange={(e) => {
                const next = new URLSearchParams(search);
                if (e.target.value) next.set("resume", e.target.value);
                else next.delete("resume");
                setSearch(next, { replace: true, state });
              }}
            >
              <option value="">Gửi đơn không đính kèm CV</option>
              {resumeUnavailable && (
                <option value={resumeId} disabled>
                  CV đã chọn không còn khả dụng
                </option>
              )}
              {resumes.data?.items.map((resume) => (
                <option key={resume.id} value={resume.id}>
                  {resume.name}
                </option>
              ))}
            </select>
          </label>
          <Link
            className="text-link"
            state={state}
            to={{
              pathname: "/cv",
              search: new URLSearchParams({
                applicationJob: jobId,
                ...(resumeId && !resumeUnavailable ? { id: resumeId } : {}),
              }).toString(),
            }}
          >
            Soạn hoặc cập nhật CV
          </Link>
          <p className="muted">
            CV đã chọn sẽ được chia sẻ cùng đơn. Sửa CV sau khi gửi không đổi
            bản đã nộp. Bạn có thể dừng chia sẻ trong chi tiết đơn.
          </p>
          {resumes.isError && (
            <ErrorState
              error={resumes.error}
              retry={() => void resumes.refetch()}
            />
          )}
          <label className="application-consent">
            <input
              type="checkbox"
              checked={consent}
              onChange={(event) => setConsent(event.target.checked)}
            />
            Tôi đồng ý chia sẻ thông tin đơn ứng tuyển với đơn vị quản lý tin
            này.
          </label>
          <button
            className="button primary full"
            type="submit"
            disabled={!consent || resumeUnavailable || submit.isPending}
          >
            {submit.isPending ? "Đang gửi…" : "Gửi đơn ứng tuyển"}
          </button>
        </form>
      )}
      {submit.isError && <ErrorState error={submit.error} />}
      <div className="workspace-links">
        {(submit.data || existing.data?.items[0]) && (
          <Link
            to={"/applications/" + (submit.data || existing.data!.items[0]).id}
          >
            Xem chi tiết đơn
          </Link>
        )}
        <Link className="text-link" to="/applications">
          Theo dõi đơn ứng tuyển của tôi
        </Link>
      </div>
    </section>
  );
}

function ApplicationCard({ application }: { application: Application }) {
  const cache = useQueryClient();
  const job = useQuery({
    queryKey: ["jobs", application.job_id],
    queryFn: ({ signal }) =>
      api<Job>(`/jobs/${application.job_id}`, { signal }),
  });
  const withdraw = useMutation({
    mutationFn: () =>
      api<Application>(`/applications/${application.id}/withdraw`, {
        method: "POST",
        revision: application.revision,
      }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["applications"] }),
  });
  return (
    <article className="panel application-card">
      <h2>
        <Link to={`/jobs/${application.job_id}`}>
          {job.data?.title || `Tin ${application.job_id}`}
        </Link>
      </h2>
      <p>
        Trạng thái:{" "}
        <strong>{states[application.status] || application.status}</strong>
      </p>
      <p>
        {application.has_resume ? "Có CV đính kèm" : "Không có CV đính kèm"}
      </p>
      <Link className="button secondary" to={`/applications/${application.id}`}>
        Xem đơn và CV
      </Link>
      <p>
        {application.consent
          ? "Đang cho phép bên quản lý tin xem đơn."
          : "Đã thu hồi đồng ý chia sẻ đơn."}
      </p>
      {!["withdrawn", "rejected"].includes(application.status) && (
        <button
          className="button secondary"
          disabled={withdraw.isPending}
          onClick={() => withdraw.mutate()}
        >
          Rút đơn ứng tuyển
        </button>
      )}
      {withdraw.isError && (
        <ErrorState
          error={withdraw.error}
          retry={() =>
            void cache.invalidateQueries({ queryKey: ["applications"] })
          }
        />
      )}
    </article>
  );
}

export function ApplicationsPage() {
  const [offset, setOffset] = useState(0);
  const applications = useQuery({
    ...privateQuery,
    queryKey: ["applications", offset],
    queryFn: ({ signal }) =>
      api<Page<Application>>(`/applications/me?offset=${offset}&limit=12`, {
        signal,
      }),
  });
  return (
    <>
      <Heading title="Đơn ứng tuyển của tôi">
        Theo dõi hồ sơ đã gửi và tiến độ tuyển chọn.
      </Heading>
      {applications.isPending ? (
        <Loading />
      ) : applications.isError ? (
        <ErrorState
          error={applications.error}
          retry={() => void applications.refetch()}
        />
      ) : (
        <>
          {!applications.data.items.length ? (
            <Empty title="Bạn chưa có đơn ứng tuyển">
              <Link to="/jobs?source=internal" className="text-link">
                Xem tin nội bộ
              </Link>
            </Empty>
          ) : (
            <div className="application-list">
              {applications.data.items.map((application) => (
                <ApplicationCard
                  key={application.id}
                  application={application}
                />
              ))}
            </div>
          )}
          <Pagination
            offset={offset}
            more={applications.data.has_more}
            onChange={setOffset}
            size={12}
          />
        </>
      )}
    </>
  );
}
