import { chromium, request } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import assert from "node:assert/strict";

const apiBase = process.env.JRN_DEMO_API || "http://127.0.0.1:18001";
const webBase = process.env.JRN_DEMO_WEB || "http://localhost:5173";
const http = await request.newContext({ baseURL: apiBase });
const scope = await (await http.get("/health/test-scope")).json();
assert.ok(
  scope.database.startsWith("jrn_e2e_") &&
    scope.database.length === 40 &&
    scope.dataset_readonly,
);
const credentials = JSON.parse(
  await readFile(
    process.env.JRN_DEMO_CREDENTIALS ||
      "../build/tinix-normalization/review-browser-credentials.json",
    "utf8",
  ),
);
const registered = await http.post("/api/v1/auth/register", {
  data: {
    email: `apply-${randomUUID()}@example.org`,
    display_name: "Ứng viên kiểm thử",
    password: randomUUID() + "Aa1!",
  },
});
assert.equal(registered.status(), 201);
const candidate = await registered.json();
const logged = await http.post("/api/v1/auth/login", {
  data: { email: "demo-c@example.test", password: credentials.password },
});
assert.equal(logged.status(), 200);
const recruiter = await logged.json();
const headers = { Authorization: `Bearer ${candidate.access_token}` },
  recruiterHeaders = { Authorization: `Bearer ${recruiter.access_token}` };
const resumeResponse = await http.post("/api/v1/workspace/resumes", {
  headers,
  data: {
    name: "CV ứng tuyển",
    full_name: "Ứng viên kiểm thử",
    title: "Lập trình viên Python",
    summary: "Nội dung CV tại thời điểm gửi.",
    skills: ["Python", "SQL"],
  },
});
assert.equal(resumeResponse.status(), 201);
const resume = await resumeResponse.json();
const browser = await chromium.launch({
    headless: true,
    channel: process.env.JRN_E2E_BROWSER || "msedge",
  }),
  errors = [],
  serverErrors = [],
  layouts = [];
async function pageFor(tokens) {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1000 },
  });
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("response", (r) => {
    if (r.url().includes("/api/v1/") && r.status() >= 500)
      serverErrors.push({
        path: new URL(r.url()).pathname,
        status: r.status(),
      });
  });
  if (process.env.JRN_DEMO_NATIVE_PROXY !== "1")
    await page.route("**/api/v1/**", async (route) => {
      const url = new URL(route.request().url());
      try {
        const response = await route.fetch({
          url: apiBase + url.pathname + url.search,
          timeout: 30000,
        });
        await route.fulfill({ response });
      } catch {
        if (!page.isClosed())
          await route
            .fulfill({
              status: 503,
              contentType: "application/json",
              body: JSON.stringify({ error: { code: "offline" } }),
            })
            .catch(() => {});
      }
    });
  await page.addInitScript(
    (tokens) =>
      sessionStorage.setItem(
        "jrn.session.v1",
        JSON.stringify({
          ...tokens,
          expires_at: Date.now() + tokens.expires_in * 1000,
        }),
      ),
    tokens,
  );
  return page;
}
const applicant = await pageFor(candidate),
  employer = await pageFor(recruiter);
try {
  await applicant.goto(webBase + "/jobs/demo_backend");
  await applicant
    .getByLabel("CV đính kèm", { exact: true })
    .selectOption(resume.id);
  await applicant.getByRole("checkbox").check();
  const send = applicant.waitForResponse(
    (r) =>
      r.url().endsWith("/jobs/demo_backend/applications") &&
      r.request().method() === "POST",
  );
  await applicant
    .getByRole("button", { name: "Gửi đơn ứng tuyển", exact: true })
    .click();
  const submitted = await send;
  assert.equal(submitted.status(), 201);
  const application = await submitted.json();
  assert.equal(application.has_resume, true);
  const detail = `/applications/${application.id}`;
  await applicant
    .getByRole("link", { name: "Theo dõi đơn ứng tuyển của tôi", exact: true })
    .click();
  await applicant.locator(`a[href="${detail}"]`).click();
  await applicant.getByRole("article", { name: "CV đã nộp" }).waitFor();
  await employer.goto(webBase + "/recruitment");
  await employer
    .getByLabel("Chọn tin tuyển dụng", { exact: true })
    .selectOption("demo_backend");
  await employer.locator(`a[href="${detail}"]`).click();
  await employer.getByRole("article", { name: "CV đã nộp" }).waitFor();
  assert.equal(
    (
      await http.get(`/api/v1/workspace/resumes/${resume.id}`, {
        headers: recruiterHeaders,
      })
    ).status(),
    404,
  );
  const updated = await http.put(`/api/v1/workspace/resumes/${resume.id}`, {
    headers: { ...headers, "If-Match": `"${resume.revision}"` },
    data: {
      name: "CV đã cập nhật",
      summary: "Nội dung chỉnh sửa sau khi gửi.",
      skills: ["Python"],
    },
  });
  assert.equal(updated.status(), 200);
  const snapshot = await http.get(`/api/v1${detail}/resume`, {
    headers: recruiterHeaders,
  });
  assert.equal(snapshot.status(), 200);
  assert.equal(
    (await snapshot.json()).data.summary,
    "Nội dung CV tại thời điểm gửi.",
  );
  const review = employer.waitForResponse(
    (r) =>
      r.url().endsWith(`${detail}/status`) && r.request().method() === "PATCH",
  );
  await employer
    .getByRole("button", { name: "Bắt đầu xem hồ sơ", exact: true })
    .click();
  assert.equal((await review).status(), 200);
  await employer.getByText("Đang xem xét", { exact: true }).waitFor();
  await employer.getByRole("article", { name: "CV đã nộp" }).waitFor();
  const interview = employer.waitForResponse(
    (r) =>
      r.url().endsWith(`${detail}/status`) && r.request().method() === "PATCH",
  );
  await employer
    .getByRole("button", { name: "Chuyển sang phỏng vấn", exact: true })
    .click();
  assert.equal((await interview).status(), 200);
  await employer.getByText("Phỏng vấn", { exact: true }).waitFor();
  for (const width of [1440, 390]) {
    for (const [role, page, urls] of [
      ["candidate", applicant, ["/applications", detail, "/jobs/demo_backend"]],
      ["recruiter", employer, ["/recruitment?job=demo_backend", detail]],
    ]) {
      await page.setViewportSize({ width, height: 1000 });
      for (const url of urls) {
        await page.goto(webBase + "" + url);
        await page.locator("h1").first().waitFor();
        await page.waitForFunction(
          () => !document.querySelector(".state.loading"),
          null,
          { timeout: 30000 },
        );
        assert.equal(
          await page.locator(".error-box").count(),
          0,
          `${role} ${url}`,
        );
        assert.equal(
          await page.evaluate(
            () => document.documentElement.scrollWidth > innerWidth + 2,
          ),
          false,
          `${role} ${url} overflow`,
        );
        layouts.push({ role, width, url, passed: true });
        if (url === detail || url.startsWith("/recruitment"))
          await page.screenshot({
            path: `test-results/application-${role}-${width}-${url === detail ? "detail" : "inbox"}.png`,
            fullPage: true,
          });
      }
    }
  }
  await applicant.goto(webBase + "" + detail);
  const withdrawn = applicant.waitForResponse(
    (r) =>
      r.url().endsWith(`${detail}/withdraw`) && r.request().method() === "POST",
  );
  await applicant
    .getByRole("button", { name: "Rút đơn ứng tuyển", exact: true })
    .click();
  const withdrawnResponse = await withdrawn;
  assert.equal(withdrawnResponse.status(), 200);
  assert.equal((await withdrawnResponse.json()).has_resume, false);
  await applicant
    .getByText("CV chia sẻ của đơn đã được thu hồi.", { exact: true })
    .waitFor();
  assert.equal(
    (
      await http.get(`/api/v1${detail}/resume`, { headers: recruiterHeaders })
    ).status(),
    404,
  );
  const inbox = await http.get("/api/v1/jobs/demo_backend/applications", {
    headers: recruiterHeaders,
  });
  assert.ok(
    !(await inbox.json()).items.some((item) => item.id === application.id),
  );
  const employerJob = await (
    await http.get("/api/v1/jobs/demo_backend", { headers: recruiterHeaders })
  ).json();
  const newJob = await http.post("/api/v1/jobs", {
    headers: recruiterHeaders,
    data: {
      company_id: employerJob.company_id,
      title: "Vị trí kiểm thử quyền chia sẻ",
      description: "Tin trong database thử.",
      location: "Hà Nội",
      work_mode: "onsite",
      level: "junior",
      requirements: [],
    },
  });
  assert.equal(newJob.status(), 201);
  const newJobData = await newJob.json();
  const second = await http.post(`/api/v1/jobs/${newJobData.id}/applications`, {
    headers,
    data: { consent: true, resume_id: resume.id },
  });
  assert.equal(second.status(), 201);
  const secondData = await second.json();
  const rejected = await http.patch(
    `/api/v1/applications/${secondData.id}/status`,
    {
      headers: { ...recruiterHeaders, "If-Match": `"${secondData.revision}"` },
      data: { status: "rejected" },
    },
  );
  assert.equal(rejected.status(), 200);
  await applicant.goto(`${webBase}/applications/${secondData.id}`);
  const revoked = applicant.waitForResponse(
    (r) =>
      r.url().endsWith(`/applications/${secondData.id}/revoke-consent`) &&
      r.request().method() === "POST",
  );
  await applicant
    .getByRole("button", { name: "Dừng chia sẻ hồ sơ", exact: true })
    .click();
  const revokedResponse = await revoked;
  assert.equal(revokedResponse.status(), 200);
  const revokedData = await revokedResponse.json();
  assert.equal(revokedData.status, "rejected");
  assert.equal(revokedData.consent, false);
  assert.equal(
    (
      await http.get(`/api/v1/applications/${secondData.id}/resume`, {
        headers: recruiterHeaders,
      })
    ).status(),
    404,
  );
  assert.deepEqual(errors, []);
  assert.deepEqual(serverErrors, []);
  await writeFile(
    process.env.JRN_REPORT_FILE ||
      "test-results/application-workspace-check.json",
    JSON.stringify(
      {
        scope,
        layouts,
        cv_submit: true,
        cv_snapshot_immutable: true,
        private_cv_denied_to_recruiter: true,
        status_review_interview: true,
        withdraw_revokes_shared_cv: true,
        rejected_candidate_can_revoke_consent: true,
        page_errors: errors,
        server_errors: serverErrors,
      },
      null,
      2,
    ),
  );
  console.log(
    JSON.stringify({
      passed: true,
      layout_checks: layouts.length,
      cv_submit: true,
      snapshot_and_revocation: true,
    }),
  );
} catch (error) {
  await applicant
    .screenshot({
      path: "test-results/application-candidate-failure.png",
      fullPage: true,
    })
    .catch(() => {});
  await employer
    .screenshot({
      path: "test-results/application-recruiter-failure.png",
      fullPage: true,
    })
    .catch(() => {});
  console.log(
    JSON.stringify({
      candidate_url: applicant.url(),
      recruiter_url: employer.url(),
      errors,
      serverErrors,
    }),
  );
  throw error;
} finally {
  await Promise.all(
    [applicant, employer].map((page) =>
      page.unrouteAll({ behavior: "ignoreErrors" }),
    ),
  );
  await browser.close();
  await http.dispose();
}
