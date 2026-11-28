import { chromium, request } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { writeFile } from "node:fs/promises";
import assert from "node:assert/strict";

const webBase = process.env.JRN_CAREER_WEB || "http://localhost:5173";
const apiBase = process.env.JRN_CAREER_API || "http://127.0.0.1:18001";
const http = await request.newContext({ baseURL: apiBase });
const scope = await (await http.get("/health/test-scope")).json();
assert.ok(
  scope.database.startsWith("jrn_e2e_") &&
    scope.database.length === 40 &&
    scope.dataset_readonly,
);
const signup = await http.post("/api/v1/auth/register", {
  data: {
    email: `career-${randomUUID()}@example.org`,
    display_name: "Hồ sơ kiểm thử",
    password: randomUUID() + "Aa1!",
  },
});
assert.equal(signup.status(), 201);
const tokens = await signup.json(),
  headers = { Authorization: `Bearer ${tokens.access_token}` };
const get = async (path) => {
  const response = await http.get("/api/v1" + path, {
    headers,
    timeout: 30000,
  });
  assert.equal(response.status(), 200, `${path} ${response.status()}`);
  return response.json();
};
const meta = await get("/tinix/metadata"),
  version = meta.version;
const data = await get(
  `/tinix/discover?version=${version}&keyword=${encodeURIComponent("kế toán")}`,
);
assert.ok(data.items.length > 0);
const unaccented = await get(
  `/tinix/discover?version=${version}&keyword=ke%20toan`,
);
assert.deepEqual(
  unaccented.items.map((r) => r.id),
  data.items.map((r) => r.id),
);
const market = await get(`/tinix/market?version=${version}`);
assert.equal(market.denominator, 576595);
assert.equal(market.receipt.source_rows, 576595);
assert.equal(market.receipt.status, "validated_market_v1");
assert.ok(market.skills.every((s) => s.count <= market.denominator));
const aggregateChecks = [];
for (const industry of [...meta.facets.industries]
  .sort(
    (a, b) =>
      Number(/kế toán/i.test(b.label)) - Number(/kế toán/i.test(a.label)),
  )
  .slice(0, 2)) {
  const query = new URLSearchParams({
    version,
    industry: industry.id,
    year: "2025",
  });
  const spark = await get(`/tinix/market?${query}`),
    aql = await get(`/tinix/summary?${query}`),
    skills = await get(`/tinix/cohort-skills?${query}`);
  assert.equal(spark.denominator, aql.total);
  assert.equal(spark.denominator, skills.denominator);
  assert.deepEqual(
    Object.fromEntries(spark.skills.map((s) => [s.label, s.count])),
    Object.fromEntries(skills.skills.map((s) => [s.value, s.count])),
  );
  aggregateChecks.push({
    industry: industry.id,
    year: 2025,
    denominator: aql.total,
    all_skill_counts_match: true,
  });
}
assert.equal(aggregateChecks.length, 2);
const root = data.items[0].id,
  related = await get(`/tinix/jobs/${root}/similar?version=${version}`);
const original = (await get(`/tinix/jobs/${root}?version=${version}`)).job;
for (const item of related.items.slice(0, 2)) {
  assert.notEqual(item.id, root);
  const target = (await get(`/tinix/jobs/${item.id}?version=${version}`)).job;
  const a = new Set(original.positive_skill_ids),
    b = new Set(target.positive_skill_ids),
    overlap = [...a].filter((x) => b.has(x)).length;
  assert.equal(item.overlap, overlap);
  assert.equal(item.score, overlap / new Set([...a, ...b]).size);
}
const browser = await chromium.launch({
  headless: true,
  channel: process.env.JRN_E2E_BROWSER || "msedge",
});
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } }),
  errors = [],
  failures = [],
  layouts = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("response", (r) => {
  if (r.url().includes("/api/v1/") && r.status() >= 500)
    failures.push({ path: new URL(r.url()).pathname, status: r.status() });
});
await page.route("**/api/v1/**", async (route) => {
  const url = new URL(route.request().url());
  try {
    const response = await route.fetch({
      url: apiBase + url.pathname + url.search,
      timeout: 30000,
    });
    await route.fulfill({ response });
  } catch {
    if (!page.isClosed()) {
      failures.push({ path: url.pathname, status: "proxy_failed" });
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
  await page.goto(webBase + "/cv");
  await page
    .getByLabel("Tên bản CV", { exact: true })
    .fill("CV Python thử nghiệm");
  await page.getByLabel("Họ và tên", { exact: true }).fill("Hồ sơ kiểm thử");
  await page
    .getByLabel("Vị trí / chuyên môn", { exact: true })
    .fill("Phân tích dữ liệu");
  await page
    .getByLabel("Kỹ năng chuyên môn", { exact: true })
    .fill("Python, SQL; kế toán thuế");
  await page
    .getByRole("button", { name: "Thêm kinh nghiệm", exact: true })
    .click();
  await page
    .getByLabel("Đơn vị / trường", { exact: true })
    .fill("Dự án học tập");
  await page
    .getByLabel("Nội dung", { exact: true })
    .fill("Phân tích dữ liệu và trình bày kết quả.");
  const createdResponse = page.waitForResponse(
    (r) =>
      r.url().endsWith("/workspace/resumes") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Lưu CV", exact: true }).click();
  const created = await createdResponse;
  assert.equal(created.status(), 201);
  const resume = await created.json();
  assert.deepEqual(resume.skills, ["Python", "SQL", "kế toán thuế"]);
  await page.waitForURL(`**/cv?id=${resume.id}`);
  await page.getByRole("link", { name: "Tìm việc theo CV này" }).waitFor();
  await page
    .getByLabel("Giới thiệu chuyên môn", { exact: true })
    .fill("Kinh nghiệm phân tích và chuẩn bị báo cáo.");
  assert.equal(
    await page
      .getByRole("link", { name: "Tìm việc theo CV này", exact: true })
      .count(),
    0,
  );
  await page
    .getByText("Lưu thay đổi CV trước khi tìm việc theo bản này.", {
      exact: true,
    })
    .waitFor();
  const updatedResponse = page.waitForResponse(
    (r) =>
      r.url().includes(`/workspace/resumes/${resume.id}`) &&
      r.request().method() === "PUT",
  );
  await page.getByRole("button", { name: "Lưu CV", exact: true }).click();
  assert.equal((await updatedResponse).status(), 200);
  await page.reload();
  await page.getByLabel("Giới thiệu chuyên môn", { exact: true }).waitFor();
  assert.equal(
    await page
      .getByLabel("Giới thiệu chuyên môn", { exact: true })
      .inputValue(),
    "Kinh nghiệm phân tích và chuẩn bị báo cáo.",
  );
  await page.emulateMedia({ media: "print" });
  assert.equal(await page.locator(".resume-editor").isVisible(), false);
  assert.equal(await page.locator(".sidebar").isVisible(), false);
  const pdf = await page.pdf({
    path: "test-results/career-cv-check.pdf",
    format: "A4",
    printBackground: true,
  });
  assert.ok(pdf.length > 2000 && pdf.subarray(0, 4).toString() === "%PDF");
  await page.emulateMedia({ media: "screen" });
  await page.goto(webBase + "/jobs");
  await page.getByLabel("Vị trí hoặc công ty", { exact: true }).fill("kế toán");
  await page.getByRole("button", { name: "Tìm kiếm", exact: true }).click();
  await page.waitForURL("**/jobs?keyword=*");
  await page.locator(".opportunity-card h3 a").first().click();
  await page
    .getByRole("button", { name: "Lưu công việc", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Đã lưu công việc", exact: true })
    .waitFor();
  await page
    .getByRole("link", { name: "Xem việc đã lưu", exact: true })
    .click();
  await page
    .getByLabel("Tiến độ chuẩn bị", { exact: true })
    .selectOption("preparing");
  await page.getByLabel("CV sử dụng", { exact: true }).selectOption(resume.id);
  await page
    .getByLabel("Ghi chú riêng", { exact: true })
    .fill("Rà kỹ năng trước khi ứng tuyển.");
  const prepared = page.waitForResponse(
    (r) =>
      r.url().includes("/workspace/saved/") && r.request().method() === "PATCH",
  );
  await page.getByRole("button", { name: "Lưu chuẩn bị", exact: true }).click();
  assert.equal((await prepared).status(), 200);
  await page.reload();
  await page.getByLabel("Ghi chú riêng", { exact: true }).waitFor();
  assert.equal(
    await page.getByLabel("CV sử dụng", { exact: true }).inputValue(),
    resume.id,
  );
  assert.equal(
    await page.getByLabel("Ghi chú riêng", { exact: true }).inputValue(),
    "Rà kỹ năng trước khi ứng tuyển.",
  );
  await page.goto(`${webBase}/explore/career?resume=${resume.id}`);
  await page.locator(".opportunity-card").first().waitFor({ timeout: 30000 });
  assert.equal(
    await page.getByLabel("Kỹ năng dùng để đối chiếu").inputValue(),
    resume.id,
  );
  // Use SPA links so the earlier matching result stays in QueryClient's cache.
  await page.getByRole("link", { name: "CV của tôi", exact: true }).click();
  await page.getByLabel("Chọn bản CV", { exact: true }).selectOption(resume.id);
  await page.getByLabel("Kỹ năng chuyên môn", { exact: true }).fill("Python");
  const revised = page.waitForResponse(
    (r) =>
      r.url().includes(`/workspace/resumes/${resume.id}`) &&
      r.request().method() === "PUT",
  );
  await page.getByRole("button", { name: "Lưu CV", exact: true }).click();
  assert.equal((await revised).status(), 200);
  const rematched = page.waitForResponse(
    (r) =>
      r.url().includes("/tinix/profile-matches?") &&
      r.url().includes(resume.id),
  );
  await page
    .getByRole("link", { name: "Tìm việc theo CV này", exact: true })
    .click();
  const fresh = await rematched;
  assert.equal(fresh.status(), 200);
  assert.deepEqual(
    (await fresh.json()).mapped_skills.map((s) => s.id),
    ["python"],
  );
  const matchingCases = [];
  for (const [slug, skills, title] of [
    ["empty", [], "CV này chưa có kỹ năng"],
    [
      "unknown",
      ["Nghề kiểm thử ngoài danh mục"],
      "Chưa nhận diện được kỹ năng đã nhập",
    ],
  ]) {
    const response = await http.post("/api/v1/workspace/resumes", {
      headers,
      data: { name: `CV ${slug}`, skills },
    });
    assert.equal(response.status(), 201);
    const item = await response.json();
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 1000 });
      await page.goto(`${webBase}/explore/career?resume=${item.id}`);
      await page.getByRole("heading", { name: title, exact: true }).waitFor();
      assert.equal(
        await page
          .getByRole("link", { name: "Bổ sung kỹ năng trong CV", exact: true })
          .getAttribute("href"),
        `/cv?id=${item.id}`,
      );
      assert.equal(
        await page
          .getByRole("link", { name: "Chỉnh kỹ năng trong CV", exact: true })
          .getAttribute("href"),
        `/cv?id=${item.id}`,
      );
      assert.equal(
        await page.evaluate(
          () => document.documentElement.scrollWidth > innerWidth + 2,
        ),
        false,
      );
      await page.screenshot({
        path: `test-results/career-matching-${slug}-${width}.png`,
        fullPage: true,
      });
      matchingCases.push({ slug, width, passed: true });
    }
  }
  const legacy = await http.post("/api/v1/workspace/resumes", {
    headers,
    data: {
      name: "CV nhiều kỹ năng",
      skills: ["Ngôn ngữ lập trình: C/C++, C#, Python, Java"],
    },
  });
  assert.equal(legacy.status(), 201);
  const legacyId = (await legacy.json()).id;
  const legacyMatches = await get(
    `/tinix/profile-matches?version=${version}&resume_id=${legacyId}`,
  );
  assert.deepEqual(
    legacyMatches.mapped_skills.map((s) => s.id),
    ["csharp", "java", "python"],
  );
  assert.ok(legacyMatches.items.length > 0);
  assert.deepEqual(legacyMatches.unmapped_skills, [
    "Ngôn ngữ lập trình: C/C++",
  ]);
  const accounting = await http.post("/api/v1/workspace/resumes", {
    headers,
    data: { name: "CV kế toán", skills: ["MS Excel", "MISA"] },
  });
  assert.equal(accounting.status(), 201);
  const accountingId = (await accounting.json()).id;
  const beforeProfile = await get("/users/me");
  async function industry(value) {
    const current = await get("/users/me");
    const response = await http.patch("/api/v1/profiles/me", {
      headers: { ...headers, "If-Match": `"${current.revision}"` },
      data: { ...current.profile, industry: value },
    });
    assert.equal(response.status(), 200);
  }
  try {
    await industry("Kế toán");
    const matches = await get(
      `/tinix/profile-matches?version=${version}&resume_id=${accountingId}`,
    );
    assert.equal(matches.industry_status, "matched");
    assert.deepEqual(
      matches.mapped_skills.map((s) => s.id),
      ["excel", "misa"],
    );
    assert.ok(matches.items.length > 0);
    await industry("Ngành kiểm thử ngoài danh mục");
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 1000 });
      await page.goto(`${webBase}/explore/career?resume=${accountingId}`);
      await page
        .getByRole("heading", {
          name: "Chưa đối chiếu được ngành nghề",
          exact: true,
        })
        .waitFor();
      assert.equal(
        await page
          .getByRole("link", { name: "Xem ngành trong hồ sơ", exact: true })
          .getAttribute("href"),
        "/profile",
      );
      await page.screenshot({
        path: `test-results/career-matching-industry-${width}.png`,
        fullPage: true,
      });
      matchingCases.push({ slug: "industry", width, passed: true });
    }
  } finally {
    await industry(beforeProfile.profile.industry);
  }
  const urls = [
    "/",
    "/jobs",
    "/jobs?keyword=ke%20toan",
    `/opportunities/${root}`,
    "/saved",
    `/cv?id=${resume.id}`,
    `/explore/career?resume=${resume.id}`,
    "/market",
    "/data-process",
    "/profile",
    "/network",
    "/referrals",
    "/applications",
    "/jobs?source=internal",
  ];
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const url of urls) {
      await page.goto(webBase + url);
      await page.locator("h1").first().waitFor();
      await page.waitForFunction(
        () => !document.querySelector(".state.loading"),
        {},
        { timeout: 30000 },
      );
      assert.equal(
        await page.locator(".error-box").count(),
        0,
        `${width} ${url} error`,
      );
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > innerWidth + 2,
      );
      assert.equal(overflow, false, `${width} ${url} overflow`);
      layouts.push({ width, url, passed: true });
      if (
        [
          "/jobs",
          "/market",
          `/cv?id=${resume.id}`,
          `/opportunities/${root}`,
          `/explore/career?resume=${resume.id}`,
        ].includes(url)
      )
        await page.screenshot({
          path: `test-results/career-${width}-${url.split(/[/?]/)[1]}.png`,
          fullPage: true,
        });
    }
  }
  assert.deepEqual(errors, []);
  assert.deepEqual(failures, []);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole("link", { name: "Việc đã lưu", exact: true }).click();
  await page.getByRole("link", { name: "Soạn CV", exact: true }).click();
  page.once("dialog", (dialog) => dialog.accept());
  const deleted = page.waitForResponse(
    (r) =>
      r.url().includes(`/workspace/resumes/${resume.id}`) &&
      r.request().method() === "DELETE",
  );
  await page.getByRole("button", { name: "Xóa CV", exact: true }).click();
  assert.equal((await deleted).status(), 204);
  await page.getByRole("link", { name: "Việc đã lưu", exact: true }).click();
  await page.getByLabel("CV sử dụng", { exact: true }).waitFor();
  assert.equal(
    await page.getByLabel("CV sử dụng", { exact: true }).inputValue(),
    "",
  );
  await writeFile(
    "test-results/career-workspace-check.json",
    JSON.stringify(
      {
        scope,
        version,
        source_rows: market.denominator,
        spark_vs_aql: aggregateChecks,
        spark_application: market.receipt.application_id,
        search_accent_equivalence: true,
        similarity_verified_against_documents: true,
        cv_create_update_reload: true,
        cv_print_pdf_bytes: pdf.length,
        saved_resume_progress_reload: true,
        cv_change_invalidates_matching_without_reload: true,
        cv_comma_separated_skills: true,
        cv_unsaved_changes_guard: true,
        legacy_cv_partial_mapping: true,
        accounting_cv_aliases_and_profile_industry: true,
        matching_cases: matchingCases,
        cv_delete_clears_saved_reference: true,
        layouts,
        page_errors: errors,
        server_errors: failures,
      },
      null,
      2,
    ),
  );
  console.log(
    JSON.stringify({
      passed: true,
      layout_checks: layouts.length,
      source_rows: market.denominator,
      spark_vs_aql: aggregateChecks,
      spark_application: market.receipt.application_id,
      pdf_bytes: pdf.length,
    }),
  );
} catch (error) {
  await page
    .screenshot({ path: "test-results/career-failure.png", fullPage: true })
    .catch(() => {});
  console.log(
    JSON.stringify({
      url: page.url(),
      errors,
      failures,
      body: (await page.locator("body").innerText()).slice(0, 2800),
    }),
  );
  throw error;
} finally {
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await browser.close();
  await http.dispose();
}
