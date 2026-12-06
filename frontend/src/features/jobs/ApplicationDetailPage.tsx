import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useMe, privateQuery } from "../../lib/query";
import type { Job } from "../../lib/types";
import type { Resume } from "../career/data";
import { ResumePreview } from "../career/ResumePreview";
import { Heading, ErrorState, Loading } from "../../components/ui";
import { type Application, applicationStates } from "./ApplicationsPage";

const transitions: Record<string, { status: string; label: string }[]> = {
  submitted: [
    { status: "reviewing", label: "Bắt đầu xem hồ sơ" },
    { status: "rejected", label: "Từ chối" },
  ],
  reviewing: [
    { status: "interview", label: "Chuyển sang phỏng vấn" },
    { status: "rejected", label: "Từ chối" },
  ],
  interview: [
    { status: "offered", label: "Đề nghị tuyển dụng" },
    { status: "rejected", label: "Từ chối" },
  ],
};
export function ApplicationDetailPage() {
  const { applicationId } = useParams(),
    me = useMe().data!,
    cache = useQueryClient();
  const application = useQuery({
    ...privateQuery,
    queryKey: ["applications", "detail", applicationId],
    staleTime: 0,
    queryFn: ({ signal }) =>
      api<Application>(`/applications/${applicationId}`, { signal }),
  });
  const job = useQuery({
    queryKey: ["jobs", application.data?.job_id],
    enabled: !!application.data,
    queryFn: ({ signal }) =>
      api<Job>(`/jobs/${application.data!.job_id}`, { signal }),
  });
  const resume = useQuery({
    ...privateQuery,
    queryKey: ["applicationResume", applicationId],
    enabled: !!application.data?.has_resume && !!application.data?.consent,
    staleTime: 0,
    gcTime: 0,
    queryFn: ({ signal }) =>
      api<{ data: Omit<Resume, "id" | "revision"> }>(
        `/applications/${applicationId}/resume`,
        { signal },
      ),
  });
  const change = useMutation({
    mutationFn: (status: string | null) =>
      api<Application>(
        `/applications/${applicationId}/${status === "revoke_consent" ? "revoke-consent" : status ? "status" : "withdraw"}`,
        {
          method: status && status !== "revoke_consent" ? "PATCH" : "POST",
          revision: application.data!.revision,
          ...(status && status !== "revoke_consent"
            ? { body: { status } }
            : {}),
        },
      ),
    onSuccess: async () => {
      await cache.cancelQueries({
        queryKey: ["applicationResume", applicationId],
      });
      cache.removeQueries({ queryKey: ["applicationResume", applicationId] });
      await cache.invalidateQueries({ queryKey: ["applications"] });
    },
  });
  if (application.isPending) return <Loading />;
  if (application.isError)
    return (
      <ErrorState
        error={application.error}
        retry={() => void application.refetch()}
      />
    );
  const item = application.data,
    owner = item.candidate_id === me.id;
  const withdrawing =
    (change.variables === null || change.variables === "revoke_consent") &&
    (change.isPending || change.isSuccess);
  return (
    <div className="career-workspace">
      <div className="no-print">
        <Link
          className="back-link"
          to={
            owner
              ? "/applications"
              : "/recruitment?" + new URLSearchParams({ job: item.job_id })
          }
        >
          {owner ? "Về đơn ứng tuyển của tôi" : "Về danh sách ứng viên của tin"}
        </Link>
        <Heading
          eyebrow={owner ? "ĐƠN CỦA BẠN" : "TIẾP NHẬN ỨNG VIÊN"}
          title="Chi tiết đơn ứng tuyển"
        >
          {job.data?.title || "Vị trí đã ứng tuyển"}
        </Heading>
        <section className="panel">
          <p>
            Trạng thái:{" "}
            <strong>{applicationStates[item.status] || item.status}</strong>
          </p>
          <p>
            {item.consent
              ? "Đơn đang được chia sẻ với đơn vị quản lý tin."
              : "Đã thu hồi quyền xem đơn và CV của bên tuyển dụng."}
          </p>
          <div className="workspace-actions">
            {owner && !["rejected", "withdrawn"].includes(item.status) && (
              <button
                className="button secondary"
                disabled={change.isPending}
                onClick={() => change.mutate(null)}
              >
                Rút đơn ứng tuyển
              </button>
            )}
            {!owner &&
              (transitions[item.status] || []).map((next) => (
                <button
                  key={next.status}
                  className="button primary"
                  disabled={change.isPending}
                  onClick={() => change.mutate(next.status)}
                >
                  {next.label}
                </button>
              ))}
            {owner && item.consent && (
              <button
                className="button secondary"
                disabled={change.isPending}
                onClick={() => change.mutate("revoke_consent")}
              >
                Dừng chia sẻ hồ sơ
              </button>
            )}
          </div>
          {change.isError && (
            <ErrorState
              error={change.error}
              retry={() => void application.refetch()}
            />
          )}
        </section>
      </div>
      {item.has_resume && item.consent && !withdrawing ? (
        <>
          {resume.isPending ? (
            <Loading label="Đang tải CV đã gửi…" />
          ) : resume.isError ? (
            <ErrorState error={resume.error} />
          ) : (
            <>
              <p className="source-footnote no-print">
                Bản CV được lưu tại thời điểm nộp đơn. Sửa CV cá nhân sau đó
                không đổi bản đã gửi.
              </p>
              <ResumePreview data={resume.data.data} label="CV đã nộp" />
              <button
                className="button secondary no-print"
                onClick={() => window.print()}
              >
                In / Xuất PDF CV đã gửi
              </button>
            </>
          )}
        </>
      ) : item.has_resume && item.consent && withdrawing ? null : (
        <p className="panel">
          {!item.consent
            ? "Hồ sơ của đơn không còn được chia sẻ."
            : "Đơn không đính kèm bản CV trong hệ thống."}
        </p>
      )}
    </div>
  );
}
