import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { api, params } from "../../lib/api";
import type { Job, Page } from "../../lib/types";
import {
  Heading,
  ErrorState,
  Loading,
  Empty,
  Pagination,
} from "../../components/ui";
import { type Application, applicationStates } from "./ApplicationsPage";
import { dateTime } from "../../lib/format";
import { privateQuery } from "../../lib/query";

export function RecruitmentPage() {
  const [search, setSearch] = useSearchParams(),
    [offset, setOffset] = useState(0),
    [jobOffset, setJobOffset] = useState(0);
  const jobs = useQuery({
    queryKey: ["managedJobs", jobOffset],
    queryFn: ({ signal }) =>
      api<Page<Job>>(
        "/jobs/managed" + params({ offset: jobOffset, limit: 20 }),
        { signal },
      ),
  });
  const selected = search.get("job") || jobs.data?.items[0]?.id || "";
  const applications = useQuery({
    ...privateQuery,
    queryKey: ["applications", "inbox", selected, offset],
    enabled: !!selected && !!jobs.data?.items.length,
    staleTime: 0,
    queryFn: ({ signal }) =>
      api<Page<Application>>(
        `/jobs/${selected}/applications` + params({ offset, limit: 12 }),
        { signal },
      ),
  });
  return (
    <div className="career-workspace">
      <Heading title="Tiếp nhận ứng viên">
        Xem hồ sơ đã gửi và cập nhật tiến độ tuyển chọn của đơn vị bạn quản lý.
      </Heading>
      {jobs.isPending ? (
        <Loading />
      ) : jobs.isError ? (
        <ErrorState error={jobs.error} />
      ) : !jobs.data.items.length ? (
        <Empty title="Chưa có tin tuyển dụng được giao quản lý">
          Tài khoản cần là thành viên đã được xác nhận của đơn vị tuyển dụng.
        </Empty>
      ) : (
        <>
          <section className="panel">
            <label>
              Chọn tin tuyển dụng
              <select
                aria-label="Chọn tin tuyển dụng"
                value={selected}
                onChange={(e) => {
                  setSearch({ job: e.target.value });
                  setOffset(0);
                }}
              >
                {selected &&
                  !jobs.data.items.some((job) => job.id === selected) && (
                    <option value={selected} disabled>
                      Tin t? ???ng d?n ?ang m?
                    </option>
                  )}
                {jobs.data.items.map((job) => (
                  <option key={job.id} value={job.id}>
                    {job.title}
                    {job.status !== "open" ? " · Đã đóng" : ""}
                  </option>
                ))}
              </select>
            </label>
            <Pagination
              offset={jobOffset}
              more={jobs.data.has_more}
              size={20}
              onChange={(n) => {
                setJobOffset(n);
                setOffset(0);
                setSearch({});
              }}
            />
          </section>
          {applications.isPending ? (
            <Loading />
          ) : applications.isError ? (
            <ErrorState
              error={applications.error}
              retry={() => void applications.refetch()}
            />
          ) : !applications.data.items.length ? (
            <Empty title="Chưa có đơn ứng tuyển cho vị trí này" />
          ) : (
            <>
              <div className="application-list">
                {applications.data.items.map((item) => (
                  <article className="panel" key={item.id}>
                    <h2>Đơn ứng tuyển · {dateTime(item.created_at)}</h2>
                    <p>
                      <strong>
                        {applicationStates[item.status] || item.status}
                      </strong>{" "}
                      ·{" "}
                      {item.has_resume ? "Có CV đính kèm" : "Chưa đính kèm CV"}
                    </p>
                    <Link
                      className="button primary"
                      to={`/applications/${item.id}`}
                    >
                      Xem đơn và CV
                    </Link>
                  </article>
                ))}
              </div>
              <Pagination
                offset={offset}
                more={applications.data.has_more}
                onChange={setOffset}
                size={12}
              />
            </>
          )}
        </>
      )}
    </div>
  );
}
