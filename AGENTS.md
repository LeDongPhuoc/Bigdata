# Hướng dẫn tiếp tục dự án qua các phiên làm việc

## Đọc trạng thái trước khi làm

- Đọc phần cuối `docs/nhat-ky-chinh-sua.md` và `README.md` trước khi bắt đầu công việc tiếp theo.
- Khi người dùng nhắn “bắt đầu việc tiếp theo”, đối chiếu các mục còn chờ và yêu cầu mới để tiếp tục; không coi kế hoạch trong tài liệu là chức năng đã triển khai.
- Nguồn raw VietJobs hiện có: `DATA_/vietjobs-network/data/raw/vietjobs/VietJobs.csv` (workspace của người dùng: `E:\Hoc BigData\bigdata\bigdata`).

## Nhật ký bắt buộc cập nhật bằng cách bổ sung

- Sau mỗi đợt chỉnh sửa, sửa lỗi, phân tích dữ liệu hoặc triển khai, tự bổ sung mục vào **cuối** `docs/nhat-ky-chinh-sua.md`; không cần người dùng nhắc lại.
- Không xóa, ghi đè, viết lại hoặc đổi tên lịch sử đã có. Nếu kết luận cũ cần sửa, thêm mục đính chính dẫn tới mục cũ.
- Ghi ngày theo ngữ cảnh thời gian của người dùng ở `Asia/Saigon`; mô tả yêu cầu, phát hiện, file/chức năng đã thay đổi, kiểm thử thực sự đã chạy, giới hạn và công việc còn lại.
- Phân biệt “đã chạy/đã đạt”, “chưa kiểm tra” và “dự kiến”. Không ghi secrets, mật khẩu, token hay dữ liệu tài khoản riêng tư.
- Đối với nhật ký, có thể kiểm tra nội dung cũ vẫn là tiền tố nguyên vẹn sau khi thêm mục mới.

## Dữ liệu và phạm vi nghiệp vụ

- Trước khi điều chỉnh thông số hoặc mô hình dữ liệu, khảo sát database đang chạy và raw CSV; lưu báo cáo có phạm vi, hash nguồn, mẫu số, số lỗi/trùng/thiếu và quy tắc chuyển đổi.
- Giữ dữ liệu seed và các chức năng backend/frontend hiện có đang hoạt động ổn. Không reset database, xóa volume, seed lại hoặc gộp VietJobs vào graph giới thiệu một cách ngầm định.
- Giữ nguyên CSV raw. Các kết quả profiling/chuẩn hóa/preview phải nằm ở file hoặc vùng dữ liệu khác.
- Phân biệt seed trong ArangoDB, catalog công khai, raw CSV, dữ liệu đã chuẩn hóa và kết quả Spark trên API/UI/tài liệu.
- Không suy ra công ty, tài khoản, quan hệ nhân viên, quan hệ giới thiệu hay trạng thái tin đang tuyển khi CSV không cung cấp.
- `contract_type` khác `work_mode`; thiếu dữ liệu không đồng nghĩa không yêu cầu kỹ năng hoặc lương bằng 0. Kiểm tra đơn vị lương và độ chính xác số thập phân trước khi sử dụng.
- Kiểm thử ghi dữ liệu dùng database riêng có vòng đời tạo/dọn rõ ràng, giữ nguyên database đang sử dụng. Thực hiện các kiểm tra phù hợp với thay đổi trước khi báo hoàn thành.
- Khi sửa chức năng khai thác dữ liệu, đối chiếu mục 13 (mới nhất), 12 và 11 `README.md`; tra cứu, thống kê, graph và gợi ý phải ghi đúng nguồn/phiên bản/mẫu số. Không dùng seed để che lỗi đọc nguồn hoặc báo thành công giả.
- Luồng nghiệp vụ chính: `/jobs` → `/opportunities/{id}` → `/saved` → `/cv`; `/explore/career` cho chọn kỹ năng từ CV hoặc hồ sơ, ngành vẫn lấy từ hồ sơ. `/market` đọc aggregate Spark đã xuất bản, `/data-process` đọc receipt thật. Không đưa bảng debug vào trang tìm việc hoặc ngầm bật ứng tuyển tin lịch sử. Đơn nội bộ có thể chọn CV owner và consent; bản gửi nằm riêng ở `application_resumes`, không đổi theo CV cá nhân. `/recruitment` chỉ cho người quản lý tin; rút đơn/thu hồi consent xóa bản CV gửi kèm. Không cấp recruiter quyền đọc kho CV riêng.
- Diễn tập ghi dữ liệu dùng `scripts/start-rehearsal.ps1` (5174/18002, DB UUID riêng, nguồn chỉ đọc), dừng bằng Ctrl+C hoặc `-Stop`. Không đưa `.env.presentation` hay `build/rehearsal/login.json` vào gói nộp, log hoặc ảnh chiếu.
- Khi thay bố cục, kiểm các trang bị ảnh hưởng trên desktop/mobile và xem screenshot; cập nhật hướng dẫn luồng, task list và bổ sung nhật ký. Chỉ ghi các chức năng/kiểm thử thực sự đã chạy, giữ rõ các giới hạn còn lại.

## Báo cáo KLTN, slide và ảnh minh họa

- Bản nguồn báo cáo được chọn ngày14/11/2026: `DATA_/BigData_Nhom20_final (1).docx`.
  Mẫu tham chiếu bố cục/cách viết là `DATA_/CNTT_KLCN045_NguyenHaiYen.docx`;
  không lấy đề tài, thành viên, nội dung hay kết quả của mẫu sang đồ án này.
  Slide ứng dụng nguồn là `DATA_/Bigdata_DoAn.pptx`; bộ lý thuyết giữ riêng.
  Khi có bản mới do người dùng chỉ định, đối chiếu tên/hash và cập nhật lựa chọn.
- Giữ sáu chương theo mẫu KLTN: Khảo sát; Cơ sở lý thuyết; Phân tích; Thiết kế;
  Cài đặt; Thử nghiệm và triển khai. Không nhầm bố cục tài liệu kế hoạch MD với
  bố cục báo cáo nộp. Đối chiếu style/lề/giãn dòng/đánh số thực tế trong mẫu.
- Viết thành văn tiếng Việt học thuật, giải thích bài toán → phương pháp →
  hiện thực → bằng chứng → giới hạn. Không chép nhật ký, checklist nội bộ,
  câu giao tiếp với người dùng hoặc đoạn quảng bá chung chung vào thân báo cáo.
  Tránh lặp ý, lỗi ghép chữ/số, thuật ngữ không nhất quán và câu khẳng định quá mức.
- Tên đề tài/thông tin nhóm/GVHD lấy từ báo cáo nguồn; không tự thêm thành viên,
  ngày bảo vệ, khảo sát người dùng, accuracy hay benchmark chưa thực hiện.
  Công thức catalog cũ không dùng thay thuật toán gợi ý nguồn hiện tại.
- Ảnh phải chụp chức năng/AQL/Spark thực sự chạy; thao tác ghi dùng DB diễn tập.
  Dữ liệu minh họa gắn nhãn đúng, không đưa CV/tài khoản riêng, password/token
  hoặc file credential vào ảnh/bản nộp. Ghi nguồn/phạm vi/ngày và giải thích
  input–thao tác–output; không dùng ảnh dựng để giả kết quả hệ thống.
- Chú thích hình/bảng, số mục, mục lục, danh mục hình/bảng, công thức và trích
  dẫn phải thống nhất. Dùng nguồn thật, ưu tiên tài liệu chính thức theo phiên bản.
  Coverage/test pass không phải accuracy; thời gian một job không phải full ETL;
  dữ liệu lịch sử không phải tin còn tuyển; số cạnh không phải số tin độc lập.
- Xuất file mới, giữ nguyên DOCX/PPTX gốc, đặc biệt khi có file khóa Office.
  Chỉ giao bản hoàn thiện sau khi kiểm nội dung và render DOCX/PPTX/PDF, xem
  toàn bộ trang/slide, sửa tràn chữ/bảng, hình khó đọc, trang trắng và mục lục lỗi.
  Không tuyên bố đã render/kiểm trang nếu chưa làm; ghi rõ phần chưa kiểm nếu bị chặn.
