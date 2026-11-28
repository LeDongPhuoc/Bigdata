# Hệ thống gợi ý việc làm và kết nối giới thiệu

Hệ thống hỗ trợ tra cứu dữ liệu tuyển dụng, gợi ý công việc theo hồ sơ kỹ năng và tìm đường kết nối giới thiệu. Apache Spark xử lý dữ liệu Tinix theo lô; ArangoDB lưu document/graph và thực thi AQL; FastAPI cung cấp API; React và TypeScript xây dựng giao diện web.

## Nguồn dữ liệu và giấy phép

Dữ liệu tuyển dụng Tinix được lấy từ [TiniX AI trên Hugging Face](https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions), revision `679c3a17347ff6ce769d9bf510c122a087493cf6`. Dataset card công bố giấy phép [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/); hãy ghi công nguồn, nêu các bước xử lý và chỉ sử dụng/chia sẻ cho mục đích phi thương mại theo điều khoản của nguồn. Trích dẫn nghiên cứu được dataset card yêu cầu: Le et al., “CareerPathKG: Knowledge Graph Integrated Framework for Career Intelligence,” EACL 2026 Industry Track, [doi:10.18653/v1/2026.eacl-industry.60](https://doi.org/10.18653/v1/2026.eacl-industry.60).

Repo này không chứa bản raw hoặc các Parquet đã xử lý. `python -m scripts.download_tinix` tải bản raw đúng revision và kiểm tra kích thước/hash; các tầng xử lý được tạo riêng theo hướng dẫn bên dưới.

## Chức năng chính

| Chức năng | Mô tả |
|---|---|
| Tra cứu việc làm | Tìm kiếm, lọc và xem chi tiết tin từ nguồn Tinix đã chuẩn hóa |
| Lưu việc và quản lý CV | Lưu công việc quan tâm; soạn, lưu và in CV ra PDF |
| Gợi ý công việc | Kỹ năng từ hồ sơ hoặc CV được chọn; ngành lấy từ hồ sơ |
| Thống kê thị trường | Hiển thị aggregate Spark đã công bố và thông tin lần xử lý |
| Kết nối và giới thiệu | Quản lý kết nối, tìm đường liên hệ và yêu cầu giới thiệu |
| Ứng tuyển nội bộ | Gửi đơn kèm bản CV được chấp thuận; rút đơn hoặc thu hồi quyền chia sẻ |
| Quản lý tuyển dụng | Quản lý tin và đơn ứng tuyển theo quyền của người quản lý tin |

Tin lịch sử không mặc định còn tuyển. Dữ liệu Tinix và mạng giới thiệu nghiệp vụ được lưu riêng. Nhãn công ty nguồn không tự tạo quan hệ nhân viên hay giới thiệu. Nhà tuyển dụng chỉ đọc bản CV gửi kèm đơn có consent, không truy cập kho CV cá nhân.

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `backend/` | API, xác thực, phân quyền và nghiệp vụ |
| `frontend/` | Giao diện React/TypeScript |
| `database/` | Migration, AQL, seed minh họa và catalog |
| `pipelines/` | Xử lý, kiểm định, nhập và công bố dữ liệu Tinix |
| `scripts/` | Công cụ khởi tạo, vận hành và khảo sát dữ liệu |
| `docker/build-wheels/` | Dependency build của Dockerfile |
| `DATA_/tinix/` | Dữ liệu nguồn và các tầng đã xử lý, trong gói kèm dữ liệu |

## Khởi động và chuẩn bị dữ liệu

Chạy các lệnh PowerShell từ thư mục chứa `compose.yaml`. Cần Docker Desktop ở chế độ Linux containers, Docker Compose hỗ trợ `--wait`, kết nối mạng để tải image/dependency và các cổng 5173, 8000, 8529 còn trống. Không chia sẻ `.env` hoặc đưa mật khẩu vào ảnh/log.

### 1. Chọn đúng trường hợp

- **Máy đã có container và database của dự án:** dùng mục 2. Không tạo lại `.env`, không bootstrap/seed hoặc nhập lại Tinix.
- **Máy mới:** thực hiện mục 3 đến 7 theo thứ tự.
- **Gói chỉ có source:** cần nhận thêm dữ liệu Tinix trước mục 5. Thiếu dữ liệu thì chưa thể dùng đầy đủ tra cứu, gợi ý và thống kê nguồn.

Gói source hoặc gói kèm file Tinix đều không chứa bản dump ArangoDB. Không có bước restore được mặc định thực hiện. Database nghiệp vụ `job_referral` và database nguồn `tinix_staging_20261025` là hai database riêng.

### 2. Mở lại hệ thống đã chuẩn bị

Mở Docker Desktop, chờ Engine sẵn sàng:

```powershell
docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker Engine chưa sẵn sàng.' }
docker compose --profile web start
if ($LASTEXITCODE -ne 0) { throw 'Không mở được container hiện có; xem thông báo trước khi tiếp tục.' }
docker compose --profile web ps
```

Sau đó kiểm tra theo mục 7. `start` chỉ mở container đã có; khi chưa có container phải dùng quy trình máy mới. Giữ nguyên `.env` và volume hiện hữu.

### 3. Chuẩn bị môi trường trên máy mới

Cài Python 3.12 kèm Python Launcher (`py`), mở lại PowerShell và kiểm tra:

```powershell
py -3.12 --version
docker compose version
docker info --format '{{.ServerVersion}}'
```

Nếu một lệnh báo lỗi, xử lý Python/Docker trước khi tiếp tục. Tạo môi trường riêng và cài dependencies; PyArrow dùng để đọc/kiểm Parquet, không nằm trong requirements của API:

```powershell
py -3.12 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Không tạo được môi trường Python.' }
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
if ($LASTEXITCODE -ne 0) { throw 'Cài dependency API thất bại.' }
.\.venv\Scripts\python.exe -m pip install pyarrow==25.0.1
if ($LASTEXITCODE -ne 0) { throw 'Cài PyArrow thất bại.' }
.\.venv\Scripts\python.exe -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency chưa tương thích.' }
.\.venv\Scripts\python.exe -c "import fastapi, pydantic_core, arango, pyarrow; print('Imports OK')"
if ($LASTEXITCODE -ne 0) { throw 'Import dependency thất bại; dừng trước bước tạo DB.' }
```

Không dùng môi trường Python sao chép từ máy khác. Các lệnh không cần activate môi trường hoặc thay ExecutionPolicy toàn máy.

### 4. Tạo cấu hình và database nghiệp vụ mới

Mục này chỉ dùng cho máy/database mới. Script tạo mật khẩu ngẫu nhiên trong `.env`; không sao chép mật khẩu mẫu hoặc ghi đè `.env` của DB cũ.

```powershell
.\.venv\Scripts\python.exe -m scripts.init_env
if ($LASTEXITCODE -ne 0) { throw 'Không tạo được cấu hình.' }
Add-Content -LiteralPath .env -Value 'TINIX_ARANGO_DATABASE=tinix_staging_20261025'
Add-Content -LiteralPath .env -Value 'APP_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173'
docker compose --profile web config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Cấu hình Compose chưa hợp lệ.' }
docker compose up -d --wait --wait-timeout 180 arangodb
if ($LASTEXITCODE -ne 0) { throw 'ArangoDB chưa healthy; kiểm tra log, không bootstrap tiếp.' }
.\.venv\Scripts\python.exe -m database.cli bootstrap
if ($LASTEXITCODE -ne 0) { throw 'Khởi tạo schema thất bại.' }
.\.venv\Scripts\python.exe -m database.cli verify
if ($LASTEXITCODE -ne 0) { throw 'Schema/integrity chưa đạt.' }
.\.venv\Scripts\python.exe -m scripts.provision_runtime
if ($LASTEXITCODE -ne 0) { throw 'Chưa tạo được tài khoản runtime.' }
```

`bootstrap` tạo schema, không nhập Tinix hay tự tạo tài khoản đăng nhập website. Không cần chạy `seed` để thay cho dữ liệu nguồn. Nếu tài khoản runtime đã tồn tại nhưng `.env` mất thông tin tương ứng, cần khôi phục cấu hình phù hợp; không tự xóa user hoặc database.

### 5. Kiểm tra dữ liệu Tinix

Gói kèm dữ liệu phải có cấu trúc sau; với gói source nhẹ, sao chép bộ Tinix được cung cấp riêng vào đúng vị trí này:

```text
DATA_/tinix/data/raw/
  tinix_Data.parquet
  tinix_normalized/
    full-20261022-04/       (Silver, lineage và manifest)
    processed-20261022-02/ (enriched, graph và manifest)
    market-20261025-01/    (market.json và manifest.json)
```

Giữ nguyên tên thư mục, nội dung và cấu trúc part. Trước khi nhập, chạy từ thư mục gốc:

```powershell
$base = 'DATA_/tinix/data/raw/tinix_normalized'
foreach ($relative in @('DATA_/tinix/data/raw/tinix_Data.parquet', "$base/full-20261022-04/manifest.json", "$base/processed-20261022-02/manifest.json", "$base/market-20261025-01/manifest.json", "$base/market-20261025-01/market.json")) {
    if (-not (Test-Path -LiteralPath $relative -PathType Leaf)) { throw "Thiếu dữ liệu: $relative" }
}
.\.venv\Scripts\python.exe -m pipelines.tinix.verify "$base/full-20261022-04"
if ($LASTEXITCODE -ne 0) { throw 'Silver chưa đạt kiểm định.' }
.\.venv\Scripts\python.exe -m pipelines.tinix.verify "$base/processed-20261022-02"
if ($LASTEXITCODE -ne 0) { throw 'Enriched chưa đạt kiểm định.' }
```

Kết quả phải có `hashes_and_counts_verified: true`. Nếu báo thiếu base manifest hoặc hash khác, lấy lại đúng bộ dữ liệu; không sửa manifest để bỏ qua lỗi. Các bước này kiểm dữ liệu đã xử lý, không chạy lại Spark.

### 6. Nhập, công bố và cấp quyền nguồn

Chạy sau khi mục 4 và 5 đều đạt. Các lệnh dưới dùng database nguồn riêng `tinix_staging_20261025`, khớp cấu hình `.env` đã tạo ở mục 4:

```powershell
$base = 'DATA_/tinix/data/raw/tinix_normalized'
$importReport = 'arango-import-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json'
.\.venv\Scripts\python.exe -m pipelines.tinix.import_arango --run "$base/processed-20261022-02" --database tinix_staging_20261025 --report $importReport
if ($LASTEXITCODE -ne 0) { throw 'Import Tinix chưa đạt; không publish tiếp.' }
.\.venv\Scripts\python.exe -m pipelines.tinix.serving "$base/market-20261025-01" --database tinix_staging_20261025
if ($LASTEXITCODE -ne 0) { throw 'Publish market/search chưa đạt.' }
.\.venv\Scripts\python.exe -m scripts.provision_tinix_reader --database tinix_staging_20261025
if ($LASTEXITCODE -ne 0) { throw 'Chưa cấp/kiểm được quyền đọc Tinix.' }
```

Import phải báo `staging_validated`; publish phải báo `published: true`; cấp quyền phải báo `Validated Tinix read-only grant`. Thời gian phụ thuộc máy và dữ liệu; chờ lệnh kết thúc trước khi chạy bước tiếp theo. Import ghi báo cáo mới vào thư mục enriched, không sửa raw Parquet. Nếu database đã chứa nguồn/phiên bản khác hoặc báo lỗi import, dừng để kiểm tra, không xóa database hay volume để thử lại.

Tài khoản runtime chỉ được đọc nguồn Tinix, còn quyền nghiệp vụ được cấp riêng. Lệnh publish đối chiếu hash market và phiên bản nguồn trong database trước khi công bố thống kê.

### 7. Bật web/API và kiểm tra

Trên máy mới, sau mục 6:

```powershell
docker compose --profile web up -d --build --wait --wait-timeout 180
if ($LASTEXITCODE -ne 0) { throw 'Dịch vụ chưa healthy; xem log trước khi sử dụng.' }
docker compose --profile web ps
Invoke-RestMethod 'http://127.0.0.1:8000/health/ready'
Invoke-WebRequest 'http://localhost:5173' -UseBasicParsing | Select-Object StatusCode
```

API phải trả `status: ready`, web trả HTTP 200. Readiness chỉ kiểm khả năng phục vụ API/schema, chưa chứng minh Tinix đã nhập/công bố đúng. Mở website, đăng ký tài khoản mới hoặc đăng nhập bằng tài khoản được cung cấp riêng, rồi kiểm:

1. `/jobs`: danh sách và chi tiết tin lịch sử từ Tinix.
2. `/market`: có thống kê thị trường từ aggregate đã công bố.
3. `/data-process`: có thông tin nguồn/lần xử lý, không thay bằng seed khi nguồn lỗi.
4. Điền hồ sơ kỹ năng/ngành trước khi kiểm `/explore/career`; gợi ý phụ thuộc dữ liệu hồ sơ.

Database mới không có sẵn quan hệ kết nối, tin nội bộ hoặc đơn ứng tuyển. Các trang này có thể trống cho đến khi có dữ liệu nghiệp vụ phù hợp.

| Dịch vụ | Địa chỉ |
|---|---|
| Web | http://localhost:5173 |
| API và tài liệu tương tác | http://127.0.0.1:8000/docs |
| Trạng thái API | http://127.0.0.1:8000/health/ready |
| ArangoDB | http://localhost:8529 |

### 8. Xử lý lỗi và dừng hệ thống

```powershell
docker compose --profile web ps
docker compose --profile web logs --tail 50 backend frontend
docker compose logs --tail 50 arangodb
```

| Hiện tượng | Kiểm tra và xử lý |
|---|---|
| Không kết nối Docker/named pipe | Mở Docker Desktop, chọn Linux containers; chờ `docker info` thành công |
| `ArgsKwargs`, `pydantic_core` hoặc `pip check` lỗi | Dừng bước thiết lập; dùng môi trường Python 3.12 mới ở thư mục khác và cài lại đúng requirements; không sao chép `.venv` cũ |
| Cổng đang sử dụng | Kiểm tra ứng dụng giữ cổng; nếu đổi cổng phải cập nhật URL/proxy/CORS tương ứng |
| API thiếu schema/migration | Kiểm đúng database và bước bootstrap; không seed/reset DB đang dùng |
| `HTTP runtime requires a non-root database account` | Kiểm bước provision runtime và cặp biến `APP_ARANGO_USERNAME`, `APP_ARANGO_PASSWORD` |
| ArangoDB báo sai mật khẩu trên volume cũ | Dùng cấu hình gốc của volume đó; thay `.env` không đổi mật khẩu đã lưu trong DB |
| Tinix báo 503/không có market | Kiểm dữ liệu, import, publish, quyền đọc và `TINIX_ARANGO_DATABASE`; không coi API ready là nguồn đã sẵn sàng |
| Tinix API báo 401 khi gọi trực tiếp | Các endpoint nguồn yêu cầu đăng nhập; dùng website hoặc Authorize tại API docs |
| Import báo report đã tồn tại | Dùng tên báo cáo mới; không xóa báo cáo hay sửa manifest để vượt kiểm tra |
| Build/cài dependency không tải được | Kiểm kết nối registry, phiên bản Python/Node và lỗi cụ thể; không bỏ pin phiên bản để báo chạy đạt |

Dừng dịch vụ và giữ dữ liệu:

```powershell
docker compose --profile web stop
```

Không dùng `docker compose down -v` để dừng thông thường vì thao tác đó xóa volume dữ liệu.

### Phát triển giao diện và trình bày Spark

Phát triển giao diện cần Node.js từ 22.12 và API cổng 8000:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Không chạy đồng thời Vite và container frontend trên cùng cổng 5173. Nếu cần sinh lại API types, bật backend trước rồi chạy `npm.cmd --prefix frontend run api:types`.

Phiên Spark cần bộ Tinix, Python đã cài PySpark/PyArrow và Java tương thích. Manifest dữ liệu ghi Spark 4.2.0; đây là dependency riêng cho xử lý dữ liệu, không cần để web đọc DB đã chuẩn bị. Truyền đường dẫn thực của máy đang dùng:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-spark-demo.ps1 -Python "C:/path/to/python.exe" -JavaHome "C:/path/to/jdk"
```

Trong phiên có thể dùng `jobs.count()` hoặc `top_skills('accounting', 2025).show(5)`. Spark UI tại cổng 4040 chỉ tồn tại khi phiên đang chạy. Website đọc kết quả đã công bố, không chạy Spark mỗi request.

Các bước trên mô tả quy trình từ mã nguồn hiện tại. Việc cài mới, import/publish và kiểm web/API trên máy nhận cần được thực hiện đầy đủ trước khi xác nhận chạy đạt. Gói không kèm nguồn CSV VietJobs, báo cáo hoặc slide.
