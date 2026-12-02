# Rà soát cấu trúc và phạm vi gói nộp ngày 18/11/2026

Thời gian theo Asia/Saigon. Phạm vi: cây file trong workspace, quy tắc chọn file của `scripts/package_project.py`, tham chiếu đầu vào trong launcher và tài liệu. Không thay đổi source nghiệp vụ, raw, database hoặc volume; không xóa file và không tạo ZIP.

## Kết luận

Chưa đủ căn cứ xác nhận sẵn sàng nộp chấm điểm. Workspace còn file cục bộ cần loại khỏi gói, nhưng vấn đề lớn hơn là thiếu một số thành phần mà tài liệu và launcher vẫn sử dụng. Không ZIP nguyên workspace. Không thể bảo đảm tránh bị nghi ngờ dùng AI qua việc dọn file; mã kiểm thử, tên công cụ hay file sinh tự động không tự chứng minh nguồn gốc tác giả. Giữ bằng chứng kiểm thử và trình bày trung thực phạm vi đã thực hiện.

## Cấu trúc đã rà soát

Số lượng dưới đây không bao gồm `.git`, môi trường Python, `node_modules`, `__pycache__`; trình duyệt cây không đi theo liên kết/reparse point. Không đọc nội dung backup, credential, ảnh hay tài liệu cá nhân để công bố trong báo cáo.

| Thành phần | Hiện trạng | Xử lý khi nộp |
|---|---|---|
| `backend/` | 100 file source | Giữ API và nghiệp vụ |
| `database/` | 30 file; migration, AQL, seed, catalog, công cụ | Giữ; phân biệt seed/catalog với dữ liệu nguồn |
| `pipelines/` | 12 file | Giữ pipeline và quy tắc dữ liệu |
| `frontend/` | 142 file ngoài dependencies/cache | Giữ source, lockfile, cấu hình, E2E; loại kết quả và build cũ |
| `frontend/e2e/` | 3 file spec | Giữ kiểm thử có chức năng; không coi là file thử thừa chỉ vì có tên test |
| `frontend/scripts/` | 3 công cụ kiểm tra workspace | Giữ nếu tiếp tục dùng để kiểm chứng; một công cụ còn tham chiếu credential cục bộ đã thiếu |
| `frontend/test-results/` | 50 file, 6.164.051 byte; ảnh, PDF, JSON, log, adapter | Loại khỏi gói source; chỉ chọn minh chứng đã kiểm nội dung riêng tư khi cần đưa vào báo cáo |
| `frontend/dist/` | 27 file, 865.011 byte | Loại bản build cũ; build lại khi nghiệm thu |
| `scripts/` | 31 file | Giữ công cụ vận hành, dữ liệu, kiểm chứng; cân nhắc tách nhóm dựng tài liệu/nghiên cứu khỏi gói source chạy |
| `docker/build-wheels/` | 2 file, 819.151 byte | Giữ wheel và hướng dẫn vì Dockerfile có phụ thuộc |
| `DATA_/` | Chỉ còn `tinix/`, 132 file, 1.846.486.432 byte | Giữ raw/lineage/manifest ở máy; cấp riêng theo phạm vi gói dữ liệu, không xóa vì tên file giống nhau |
| `docs/` trước đợt rà soát | Chỉ có nhật ký | Thiếu schema và bộ báo cáo nộp; bản rà soát này là tài liệu bổ sung mới |
| `backups/` | 410 file, 1.369.994 byte | Loại toàn bộ khỏi gói nộp, giữ riêng trên máy |
| `.venv/`, `.audit-venv/`, `frontend/node_modules/` | Có tồn tại | Loại khỏi gói; tái lập bằng dependency/lockfile |
| `job_referral_foundation.egg-info/` | 6 file | Loại metadata môi trường cài đặt |
| `.git/` | Có tồn tại | Loại khỏi ZIP source theo quy tắc hiện tại; không sửa lịch sử |
| `.env`, `.env.presentation` | Có tồn tại | Loại; không chia sẻ nội dung |
| `.env.example` | Có tồn tại | Giữ cấu hình mẫu, không thay bằng credential thật |
| File gốc còn lại | README, AGENTS, Compose, Dockerfile, pyproject, lockfile và ignore | Giữ cấu hình/source cần thiết; AGENTS/nhật ký là tài liệu nội bộ, không phải nội dung thân báo cáo KLTN |

## Thành phần đang thiếu và hậu quả

1. `tests/` không tồn tại. `scripts/start-rehearsal.ps1` vẫn gọi `tests.tinix_browser_server:create`; README vẫn hướng dẫn chạy `tests/test_submission_package.py`. Không thể dùng kết quả test ngày 16/11 để xác nhận trạng thái hôm nay. Cần khôi phục đúng nguồn kiểm thử/fixture trước khi xác nhận diễn tập.
2. `build/` không tồn tại. `scripts/docker-project-engine.sh` đặt `DOCKER_CONFIG` ở `build/tinix-normalization/docker-config`; chưa xác nhận launcher chạy được nếu thiếu cấu hình/plugin đó. Một số đường dẫn build là output có thể sinh mới, nhưng không được suy ra mọi file trong build đều là rác.
3. `docs/api.openapi.json` không tồn tại. Lệnh frontend `api:types` còn đọc file này. File TypeScript đã sinh hiện còn, không thay được schema đầu vào để tái lập.
4. `DATA_/vietjobs-network/data/raw/vietjobs/VietJobs.csv` không tồn tại, trong khi Compose vẫn mount đường dẫn đó. Bộ chọn `data=ready` báo thiếu đúng đầu vào này.
5. Không còn file Office nào trực tiếp trong `DATA_/`: thiếu báo cáo nguồn đã chọn `BigData_Nhom20_final (1).docx`, mẫu `CNTT_KLCN045_NguyenHaiYen.docx`, slide `Bigdata_DoAn.pptx` và các bản Office khác từng được ghi nhận. `docs/ban-nop/` cũng không tồn tại. Script dựng báo cáo còn nhưng không có đủ nguồn để chạy. Không đồng nhất script dựng với báo cáo/slide đã hoàn thiện.
6. README và nhật ký ngày 16/11 ghi nhận tests, build và Office còn tồn tại ở thời điểm đó; kiểm tra ngày 18/11 cho trạng thái khác. Chưa xác định nguyên nhân hoặc thời điểm các mục biến mất. Không sửa lại lịch sử cũ để che khác biệt.

## Bộ đóng gói hiện tại

Đã gọi trực tiếp hàm chọn file của `scripts/package_project.py`, không chạy CLI sinh inventory/ZIP. Trước khi bổ sung nhật ký đợt này, profile `submission`, `data=none` chọn 252 file, 2.635.068 byte. Số byte sẽ đổi sau khi bổ sung nhật ký; bản rà soát này không được chọn vào profile submission theo bộ lọc hiện hành.

- Kiểm tra đầu vào bắt buộc của `none`: đạt theo danh sách hiện có của công cụ. Danh sách này không bắt buộc tests, schema, Office, cấu hình Docker cục bộ nên không phải nghiệm thu khả năng chạy.
- Kiểm tra `ready`: không đạt vì thiếu CSV VietJobs. Không tạo gói ready hay bỏ qua kiểm tra.
- Quy tắc hiện tại loại env thật, backup, dependencies, cache, build/dist, test-results, metadata môi trường và các nhóm credential theo tên đã cấu hình.
- Đã chạy quét literal password/secret/token lấy từ hai env cục bộ, trên các file text thuộc lựa chọn `none`: không phát hiện literal trùng theo bộ quét. Không in giá trị bí mật. Đây không phải quét mọi loại bí mật hoặc kiểm dữ liệu riêng trong ảnh/Office/backup.
- Profile vẫn chọn mọi file trong `scripts/` và giữ `AGENTS.md`, nhật ký. Có thể tách công cụ dựng tài liệu như `build_final_submission.py`, `render_database_docs.py`, `draw_tinix_architecture.py` và công cụ khảo sát `research_job_datasets.py` sang gói tư liệu nếu phạm vi nộp chỉ yêu cầu ứng dụng. Chưa sửa bộ lọc hoặc xóa các công cụ này.
- Danh sách Office cho phép trong bộ đóng gói vẫn chứa tên báo cáo cũ `BigData_Nhom20.docx`, không phải tên báo cáo nguồn được chọn trong AGENTS. Hiện không file nào trong danh sách đó tồn tại; nếu khôi phục Office cần đối chiếu lựa chọn trước khi xuất gói.

## Kiểm nội dung và giới hạn

Đã tìm marker ChatGPT/OpenAI/Codex/prompt/TODO/FIXME/placeholder trong file text được chọn và xem ngữ cảnh các nhóm công cụ. Không thấy file prompt độc lập trong cây source được duyệt; nhiều kết quả chỉ là placeholder giao diện, thuật ngữ dữ liệu hoặc quy tắc ignore. Đây không phải kết luận về tác giả hay bảo đảm không còn nội dung cần biên tập. Không xóa ghi nhận công cụ hoặc sửa lịch sử để thay đổi nhận định nguồn gốc.

Chưa chạy backend, frontend build, E2E, launcher, Spark, kiểm DB sống, giải nén/cài sạch, render báo cáo hoặc xem lại ảnh. Không có archive hiện tại để kiểm đối chiếu nội dung ZIP. Không khảo sát bên trong dependency/môi trường, `.git` hoặc nội dung riêng tư của backup. Không kết luận ứng dụng chạy đạt từ kiểm tra chọn file.

## Thứ tự hoàn thiện

Khôi phục nguồn Office và tests/fixture từ bản tin cậy; xử lý cấu hình launcher, schema và CSV thiếu; đối chiếu README với cấu trúc thật. Sau đó chọn rõ gói source và gói dữ liệu/báo cáo, kiểm thử trên môi trường riêng, xuất ZIP mới và kiểm danh sách bên trong. Giữ raw, backup, lịch sử và credential riêng trên máy; không tiếp tục xóa cả thư mục chỉ để làm cây source ngắn hơn.
