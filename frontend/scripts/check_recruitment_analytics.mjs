import { chromium, request } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { writeFile } from "node:fs/promises";
import assert from "node:assert/strict";

const http = await request.newContext({ baseURL: "http://127.0.0.1:18001" });
const scopeResponse = await http.get("/health/test-scope");
assert.equal(scopeResponse.status(), 200);
const scope = await scopeResponse.json();
assert.ok(
  scope.database.startsWith("jrn_e2e_") &&
    scope.database.length === 40 &&
    scope.dataset_readonly,
);
const signup = await http.post("/api/v1/auth/register", {
  data: {
    email: `tinix-${randomUUID()}@example.org`,
    display_name: "Tinix browser check",
    password: randomUUID() + "Aa1!",
  },
});
assert.equal(signup.status(), 201);
const tokens = await signup.json();
const headers = { Authorization: `Bearer ${tokens.access_token}` };
const metaResponse = await http.get("/api/v1/tinix/metadata", { headers });
assert.equal(metaResponse.status(), 200);
const meta = await metaResponse.json();
const version = meta.version;
const reports = [];
const layoutReports = [];
const serverErrors = [];
for (const params of [
  {},
  { year: "2025" },
  { skill: "python" },
  {
    year: "2024",
    industry: "sales",
    skill: "communication",
    location: meta.facets.locations.find((x) => x.label === "Hồ Chí Minh").id,
  },
]) {
  const query = new URLSearchParams({ version, ...params });
  const started = Date.now();
  const response = await http.get(`/api/v1/tinix/summary?${query}`, {
    headers,
  });
  assert.equal(
    response.status(),
    200,
    `summary ${query}: ${response.status()}`,
  );
  const data = await response.json();
  const skillResponse = await http.get(`/api/v1/tinix/cohort-skills?${query}`, {
    headers,
  });
  assert.equal(skillResponse.status(), 200);
  const skills = await skillResponse.json();
  assert.equal(skills.denominator, data.total);
  assert.ok(skills.skills.every((row) => row.count <= data.total));
  if (!Object.keys(params).length) assert.equal(data.total, 576595);
  if (params.year === "2025") assert.equal(data.total, 151280);
  const jobs = await http.get(`/api/v1/tinix/jobs?${query}`, { headers });
  assert.equal(jobs.status(), 200);
  assert.ok((await jobs.json()).items.length <= 20);
  reports.push({
    filters: params,
    total: data.total,
    elapsed_summary_and_list_ms: Date.now() - started,
  });
}
const browser = await chromium.launch({
  headless: true,
  channel: process.env.JRN_E2E_BROWSER || "msedge",
});
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));
page.on("response", (response) => {
  if (response.url().includes("/api/v1/") && response.status() >= 500)
    serverErrors.push({
      path: new URL(response.url()).pathname,
      status: response.status(),
    });
});
await page.route("**/api/v1/**", async (route) => {
  const incoming = new URL(route.request().url());
  try {
    const response = await route.fetch({
      url: "http://127.0.0.1:18001" + incoming.pathname + incoming.search,
      timeout: incoming.pathname.includes("/exploration/raw/") ? 245000 : 30000,
    });
    await route.fulfill({ response });
  } catch {
    if (!page.isClosed()) {
      serverErrors.push({
        path: incoming.pathname,
        status: "test_proxy_failed",
      });
      await route
        .fulfill({
          status: 503,
          contentType: "application/json",
          body: JSON.stringify({ error: { code: "offline" } }),
        })
        .catch(() => {});
    }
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
try {
  await page.goto("http://localhost:5173/explore");
  await page.waitForURL("**/explore/insights");
  await page
    .getByRole("heading", { name: "576.595 nội dung phù hợp", exact: true })
    .waitFor({ timeout: 30000 });
  await page.getByText("Vì sao còn 576.595 nội dung?", { exact: true }).click();
  await page.getByLabel("Năm nguồn", { exact: true }).selectOption("2025");
  await page
    .getByRole("heading", { name: "151.280 nội dung phù hợp", exact: true })
    .waitFor();
  await page.getByRole("button", { name: "Trang sau", exact: true }).click();
  await page
    .getByRole("button", { name: "Trang trước", exact: true })
    .waitFor({ state: "visible" });
  await page.locator(".tinix-job-list .text-link").first().click();
  await page.getByRole("region", { name: "Chi tiết nội dung" }).waitFor();
  await page
    .getByRole("button", { name: "Đóng chi tiết", exact: true })
    .click();
  await page
    .getByLabel("Kỹ năng được nhắc", { exact: true })
    .selectOption("python");
  await page
    .getByRole("heading", { name: "811 nội dung phù hợp", exact: true })
    .waitFor();
  const cohortRegion = page.getByRole("region", {
    name: "Kỹ năng theo bộ lọc",
  });
  await cohortRegion.getByText(/Mẫu số: 811 nội dung/).waitFor();
  await page
    .getByRole("link", { name: "Graph cùng bộ lọc", exact: true })
    .click();
  assert.equal(new URL(page.url()).searchParams.get("year"), "2025");
  assert.equal(new URL(page.url()).searchParams.get("skill"), "python");
  await page.locator(".tinix-job-list .text-link").first().click();
  await page
    .locator(".source-graph-section .react-flow__node")
    .first()
    .waitFor();
  assert.ok(
    (await page.locator(".source-graph-section .react-flow__edge").count()) > 0,
  );
  await page.screenshot({
    path: "frontend/test-results/source-graph-20261025.png",
    fullPage: true,
  });
  await page
    .getByRole("link", { name: "Thống kê cùng bộ lọc", exact: true })
    .click();
  await cohortRegion.getByText(/Mẫu số: 811 nội dung/).waitFor();
  await page.screenshot({
    path: "frontend/test-results/recruitment-dashboard-20261025.png",
    fullPage: true,
  });
  await page.goto("http://localhost:5173/profile");
  await page
    .getByLabel("Vị trí hoặc chuyên môn", { exact: true })
    .fill("Chuyên viên phục hồi hiện vật");
  await page
    .getByLabel("Ngành nghề / lĩnh vực chuyên môn", { exact: true })
    .fill("Bảo tồn di sản");
  await page
    .getByLabel("Giới thiệu chuyên môn và định hướng", { exact: true })
    .fill("Phục hồi đồ gốm; mong muốn làm việc tại bảo tàng.");
  await Promise.all([
    page.waitForResponse(
      (r) =>
        r.url().includes("/api/v1/users/me") &&
        r.request().method() === "PATCH" &&
        r.status() === 200,
    ),
    page.getByRole("button", { name: "Lưu hồ sơ", exact: true }).click(),
  ]);
  await page
    .getByLabel("Kỹ năng chuyên môn của bạn", { exact: true })
    .fill("Phục hồi đồ gốm cổ");
  await page.getByRole("button", { name: "Lưu kỹ năng", exact: true }).click();
  await page
    .locator(".skill-list")
    .getByText("Phục hồi đồ gốm cổ", { exact: true })
    .waitFor();
  await page
    .getByLabel("Hoặc chọn kỹ năng có sẵn", { exact: true })
    .selectOption("demo_python");
  await page.getByRole("button", { name: "Lưu kỹ năng", exact: true }).click();
  await page
    .locator(".skill-list")
    .getByText("python", { exact: true })
    .waitFor();
  await page.screenshot({
    path: "frontend/test-results/profile-flexible-20261025.png",
    fullPage: true,
  });
  const saved = await http.get("/api/v1/profiles/me", { headers });
  const savedProfile = (await saved.json()).profile;
  assert.equal(savedProfile.industry, "Bảo tồn di sản");
  assert.equal(savedProfile.salary_min, null);
  assert.equal(savedProfile.salary_max, null);
  await page.goto("http://localhost:5173/explore/career");
  await page
    .getByRole("heading", { name: "Công việc dành cho bạn", exact: true })
    .waitFor();
  await page.getByText(/Chưa đối chiếu được lĩnh vực Bảo tồn di sản/).waitFor();
  assert.equal(await page.locator(".opportunity-card").count(), 0);
  await page.goto("http://localhost:5173/profile");
  await page
    .getByLabel("Ngành nghề / lĩnh vực chuyên môn", { exact: true })
    .fill("Công nghệ thông tin");
  await page
    .getByLabel("Vị trí hoặc chuyên môn", { exact: true })
    .fill("Kỹ sư phần mềm");
  await Promise.all([
    page.waitForResponse(
      (r) =>
        r.url().includes("/api/v1/users/me") &&
        r.request().method() === "PATCH" &&
        r.status() === 200,
    ),
    page.getByRole("button", { name: "Lưu hồ sơ", exact: true }).click(),
  ]);
  await page.goto("http://localhost:5173/explore/career");
  await page
    .getByRole("heading", { name: "Công việc dành cho bạn", exact: true })
    .waitFor();
  await page.getByText("Cách gợi ý công việc", { exact: true }).click();
  await page
    .getByText(/Kỹ năng đã lưu nhưng chưa có đối chiếu: Phục hồi đồ gốm cổ/)
    .waitFor();
  assert.ok((await page.locator(".opportunity-card").count()) > 0);
  await page.locator(".opportunity-card h3 a").first().click();
  await page
    .getByRole("heading", { name: "Yêu cầu ứng viên", exact: true })
    .waitFor();
  await page.screenshot({
    path: "frontend/test-results/profile-matches-20261025.png",
    fullPage: true,
  });
  assert.deepEqual(errors, []);
  await page.goto("http://localhost:5173/jobs/demo_backend");
  await page.getByRole("region", { name: "Ứng tuyển tin nội bộ" }).waitFor();
  const consent = page.getByRole("checkbox", {
    name: "Tôi đồng ý chia sẻ thông tin đơn ứng tuyển với đơn vị quản lý tin này.",
  });
  assert.equal(
    await page
      .getByRole("button", { name: "Gửi đơn ứng tuyển", exact: true })
      .isDisabled(),
    true,
  );
  await consent.check();
  await page
    .getByRole("button", { name: "Gửi đơn ứng tuyển", exact: true })
    .click();
  await page.getByText("Đã gửi đơn ứng tuyển.", { exact: true }).waitFor();
  await page
    .getByRole("link", { name: "Theo dõi đơn ứng tuyển của tôi", exact: true })
    .click();
  await page.getByText("Đã gửi", { exact: true }).waitFor();
  await page
    .getByRole("button", { name: "Rút đơn ứng tuyển", exact: true })
    .click();
  await page.getByText("Đã rút", { exact: true }).waitFor();
  const applicationResponse = await http.get("/api/v1/applications/me", {
    headers,
  });
  const ownedApplications = (await applicationResponse.json()).items;
  assert.equal(ownedApplications.length, 1);
  assert.equal(ownedApplications[0].status, "withdrawn");
  assert.equal(ownedApplications[0].consent, false);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const path of [
      "/",
      "/jobs",
      "/jobs?source=internal",
      "/jobs?q=Backend",
      "/applications",
      "/explore/insights?year=2025&skill=python",
      "/explore/relationships?job=j14803",
      "/profile",
      "/profile/privacy",
      "/network",
      "/referrals",
      "/notifications",
      "/jobs/demo_backend",
      "/jobs/demo_backend/paths",
      "/explore/overview",
      "/explore/jobs",
      "/explore/recommendations",
      "/explore/graph",
      "/explore/analytics",
      "/explore/data",
    ]) {
      await page.goto("http://localhost:5173" + path);
      await page.locator("h1").first().waitFor();
      await page.waitForFunction(
        () => !document.querySelector(".state.loading"),
        null,
        { timeout: path === "/explore/data" ? 245000 : 25000 },
      );
      const dimensions = await page.evaluate(() => ({
        viewport: innerWidth,
        content: document.documentElement.scrollWidth,
        alerts: [...document.querySelectorAll(".error-box")].map(
          (e) => e.textContent,
        ),
      }));
      layoutReports.push({ path, width, ...dimensions });
      assert.ok(
        dimensions.content <= width + 1,
        `Horizontal overflow ${path} at ${width}: ${dimensions.content}`,
      );
      assert.deepEqual(dimensions.alerts, [], `API errors on ${path}`);
      if (path === "/jobs")
        await page
          .getByRole("heading", {
            name: "Tìm công việc phù hợp với bạn",
            exact: true,
          })
          .waitFor();
      if (path === "/jobs?q=Backend")
        assert.equal(
          await page
            .getByLabel("Từ khóa tìm việc", { exact: true })
            .inputValue(),
          "Backend",
        );
      if (path === "/")
        await page
          .getByRole("heading", { name: "Dành cho bạn", exact: true })
          .waitFor();
      if (["/", "/profile", "/explore/relationships?job=j14803"].includes(path))
        await page.screenshot({
          path: `frontend/test-results/system-${path === "/" ? "dashboard" : path === "/profile" ? "profile" : "graph"}-${width}-20261025.png`,
          fullPage: true,
        });
    }
  }
  assert.deepEqual(serverErrors, []);
  assert.deepEqual(errors, []);
  await writeFile(
    "frontend/test-results/recruitment-browser-20261025.json",
    JSON.stringify(
      {
        real_http: true,
        isolated_application_database: true,
        full_tinix_readonly: true,
        version,
        reports,
        browser_passed: true,
        flexible_profile_and_career_passed: true,
        synchronized_workspace_passed: true,
        application_submit_withdraw_passed: true,
        layoutReports,
        serverErrors,
        errors,
      },
      null,
      2,
    ),
  );
  console.log(JSON.stringify({ browser_passed: true, reports, errors }));
} finally {
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await browser.close();
  await http.dispose();
}
