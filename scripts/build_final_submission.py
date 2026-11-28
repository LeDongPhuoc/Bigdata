"""Build the reviewed report and application slides from the selected originals.

Requires python-docx, python-pptx, Pillow. Output is new; source files are read only.
Rendering/index refresh is a separate LibreOffice step, followed by visual review.
"""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
import re
import textwrap

from docx import Document
from docx.shared import Cm, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pptx import Presentation
from pptx.util import Inches, Pt as PPt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/ban-nop/2026-11-14'
ASSETS = OUT / 'anh-minh-hoa'
BUILD = ROOT / 'build/final-report-20261114'
SOURCE = ROOT / 'DATA_/BigData_Nhom20_final (1).docx'
DOCX = OUT / 'BigData_Nhom20_final_2026-11-14.docx'
PPTX = OUT / 'Bigdata_DoAn_final_2026-11-14.pptx'
OUT.mkdir(parents=True, exist_ok=True)
ASSETS.mkdir(exist_ok=True)
TEAL = '#0d5b52'
INK = '#173c42'
PALE = '#eff6f3'


def font(size, bold=False):
    candidates = [Path('/report-fonts') / ('arialbd.ttf' if bold else 'arial.ttf'),
                  Path('/usr/share/fonts/truetype/dejavu') / ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')]
    return ImageFont.truetype(str(next(p for p in candidates if p.exists())), size)


def diagram(name, title, boxes, arrows, footer):
    im = Image.new('RGB', (1500, 980), 'white')
    draw = ImageDraw.Draw(im)
    draw.text((50, 30), title, font=font(36, True), fill=TEAL)
    for x1,y1,x2,y2 in arrows:
        draw.line((x1,y1,x2,y2), fill=TEAL, width=4)
        if abs(x2-x1)>abs(y2-y1):
            sign=1 if x2>x1 else -1
            draw.polygon([(x2,y2),(x2-sign*15,y2-8),(x2-sign*15,y2+8)], fill=TEAL)
        else:
            sign=1 if y2>y1 else -1
            draw.polygon([(x2,y2),(x2-8,y2-sign*15),(x2+8,y2-sign*15)], fill=TEAL)
    for x,y,w,h,heading,lines in boxes:
        draw.rounded_rectangle((x,y,x+w,y+h), radius=14, fill=PALE, outline=TEAL,width=3)
        draw.text((x+18,y+16),heading,font=font(27,True),fill=INK)
        for j,line in enumerate(lines):draw.text((x+18,y+62+j*36),line,font=font(25),fill=INK)
    draw.text((50,918),footer,font=font(21),fill='#556c70')
    target=ASSETS/(name+'.png');im.save(target)
    return target


diagram('33-kien-truc','KIẾN TRÚC XỬ LÝ DỮ LIỆU VÀ PHỤC VỤ TRUY VẤN',[
 (45,115,425,175,'1. Nguồn cố định',['606.878 dòng Parquet','Revision và SHA-256','Giữ nguyên dữ liệu gốc']),
 (535,115,425,175,'2. Apache Spark',['Gộp trùng, chuẩn hóa','Truy vết, nhận diện kỹ năng','Tổng hợp ngành – năm']),
 (1020,115,435,175,'3. Kết quả kiểm định',['Parquet và đồ thị xuất','Manifest, chất lượng','Thống kê theo phiên bản']),
 (535,380,425,210,'4. ArangoDB nguồn',['Nhập đỉnh trước cạnh','Kiểm khóa và đầu mút','AQL, ArangoSearch','576.595 nội dung đại diện']),
 (45,670,425,185,'6. Giao diện web',['Tra cứu, gợi ý, lưu việc','Thị trường, CV và kết nối','Đọc kết quả qua API']),
 (535,670,425,185,'5. FastAPI',['Kiểm quyền và phiên bản','Truy vấn và xếp hạng','Phối hợp hai database']),
 (1020,670,435,185,'ArangoDB nghiệp vụ',['Tài khoản, hồ sơ, CV','Tin nội bộ, đơn ứng tuyển','Kết nối và giới thiệu'])
],[(470,200,530,200),(960,200,1015,200),(1230,300,1230,480),(1230,480,970,480),(747,595,747,665),(530,760,475,760),(965,760,1015,760)],
 'Spark xử lý theo lô; API đọc nguồn và thống kê đã xuất bản. Mạng giới thiệu có dữ liệu nghiệp vụ riêng.')
diagram('34-luong-khai-thac','LUỒNG KHAI THÁC CÔNG VIỆC VÀ ĐƯỜNG GIỚI THIỆU',[
 (45,120,425,185,'Hồ sơ nghề nghiệp',['Ngành + kỹ năng đã lưu','Hoặc chọn kỹ năng của CV','Ngành vẫn lấy từ hồ sơ']),
 (535,120,425,185,'Đối chiếu dữ liệu nguồn',['Nhận diện tên và alias','Lọc ngành khi hợp lệ','Đếm kỹ năng chung']),
 (1020,120,435,185,'Kết quả có giải thích',['Xem công việc và kỹ năng','Lưu cơ hội, chuẩn bị CV','Tin lịch sử: tham khảo']),
 (45,470,425,210,'Tin nội bộ minh họa',['Chọn vị trí còn mở','Chọn công ty đích','Ứng viên yêu cầu tìm đường']),
 (535,470,425,210,'Duyệt mạng nghiệp vụ',['Kết nối accepted, tối đa 3','Kiểm privacy và chặn','Người cuối làm việc hiện tại','Quan hệ đã được xác minh']),
 (1020,470,435,210,'Yêu cầu giới thiệu',['Chọn người nhận, gửi lời nhắn','Kiểm lại đường khi tạo','Người nhận xử lý trạng thái','Lưu lịch sử và thông báo'])
],[(475,215,530,215),(965,215,1015,215),(475,565,530,565),(965,565,1015,565)],
 'Hai nhánh dùng dữ liệu khác nhau. Nhãn công ty trong nguồn không tạo ra nhân viên hoặc kết nối giới thiệu.')

d = Document(SOURCE)
source_hash = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
paras = list(d.paragraphs)
# Remove cached indexes, not the original cover or the section starting the body.
start, end = paras[51]._p, paras[128]._p
node=start
while node is not end:
    nxt=node.getnext();node.getparent().remove(node);node=nxt
anchor = next(p for p in d.paragraphs if p.text=='MỞ ĐẦU')
for label, marker in [('MỤC LỤC','__TOC__'),('DANH MỤC HÌNH','__LOF__'),('DANH MỤC BẢNG','__LOT__')]:
    p=anchor.insert_paragraph_before(label,style='Front Index Title')
    p.paragraph_format.page_break_before=True
    anchor.insert_paragraph_before(marker)
ab_anchor=next(p for p in d.paragraphs if p.text=='DANH MỤC HÌNH')
ab_title=ab_anchor.insert_paragraph_before('DANH MỤC TỪ VIẾT TẮT',style='Front Index Title')
ab_title.paragraph_format.page_break_before=True
ab_table=d.add_table(rows=1, cols=2)
ab_table.rows[0].cells[0].text='Viết tắt';ab_table.rows[0].cells[1].text='Giải thích'
for left,right in [('AQL','ArangoDB Query Language – ngôn ngữ truy vấn ArangoDB'),('API','Application Programming Interface – giao diện lập trình ứng dụng'),('CV','Curriculum Vitae – hồ sơ năng lực và quá trình làm việc'),('ETL','Extract, Transform, Load – trích xuất, biến đổi và nạp'),('ID','Identifier – định danh'),('JWT','JSON Web Token – token xác thực dạng JSON'),('SQL','Structured Query Language – ngôn ngữ truy vấn có cấu trúc'),('UI','User Interface – giao diện người dùng')]:
    cells=ab_table.add_row().cells;cells[0].text=left;cells[1].text=right
ab_anchor._p.addprevious(ab_table._tbl)
# Front matter section break belongs after the generated indexes.
boundary=paras[128]._p
boundary.getparent().remove(boundary)
anchor._p.addprevious(boundary)


def style_format(style, size, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    style.font.name='Times New Roman';style.font.size=Pt(size);style.font.bold=bold
    style._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Times New Roman')
    f=style.paragraph_format;f.alignment=align;f.line_spacing=1.3
    f.space_before=Pt(6);f.space_after=Pt(6);f.first_line_indent=Cm(.8)


style_format(d.styles['Normal'],13)
for n,size in [('Heading 1',18),('Heading 2',14),('Heading 3',13)]:
    s=d.styles[n];style_format(s,size,True,WD_ALIGN_PARAGRAPH.CENTER if n=='Heading 1' else WD_ALIGN_PARAGRAPH.LEFT)
    s.paragraph_format.first_line_indent=Cm(0);s.paragraph_format.keep_with_next=True
    s.paragraph_format.page_break_before=n=='Heading 1'
for n in ['Report Caption Figure','Report Caption Table']:
    style_format(d.styles[n],12,False,WD_ALIGN_PARAGRAPH.CENTER)
    d.styles[n].paragraph_format.first_line_indent=Cm(0)
for sec in d.sections:
    sec.page_width=Cm(21);sec.page_height=Cm(29.7)
    sec.left_margin=Cm(3.5);sec.right_margin=Cm(2.5);sec.top_margin=Cm(2.5);sec.bottom_margin=Cm(2.5)
    sec.header_distance=Cm(1);sec.footer_distance=Cm(1)
# Keep only the main report's own acknowledgement, remove mixed singular/plural.
for p in d.paragraphs:
    if p.text.startswith('Trước hết, nhóm em'):
        p.text='Nhóm xin trân trọng cảm ơn ThS. Ngô Dương Hà đã hướng dẫn, góp ý và hỗ trợ xác định phạm vi nghiên cứu, phương pháp thực hiện cũng như cách trình bày kết quả của đề tài.'
    elif p.text.startswith('Em cũng xin gửi'):
        p.text='Nhóm xin cảm ơn quý thầy, cô Khoa Công nghệ thông tin, Trường Đại học Công Thương TP. Hồ Chí Minh đã cung cấp kiến thức nền tảng trong quá trình học tập.'
    elif p.text.startswith('Do kiến thức và kinh nghiệm'):
        p.text='Do kinh nghiệm thực hiện còn hạn chế, báo cáo có thể còn thiếu sót. Nhóm mong nhận được ý kiến đóng góp để hoàn thiện phương pháp và sản phẩm nghiên cứu.'
    elif p.text=='Em xin chân thành cảm ơn !':p.text='Nhóm xin chân thành cảm ơn.'
    elif '123,31' in p.text:p.text=p.text.replace('123,31','137,14')
    if p.text.startswith('[10]'):
        p.text='[10] Scikit-learn developers. Jaccard similarity coefficient. https://scikit-learn.org/stable/modules/generated/sklearn.metrics.jaccard_score.html'
    if p.style.name=='Normal':
        # Direct formatting in the source otherwise overrides the measured template.
        f=p.paragraph_format;f.line_spacing=1.3;f.first_line_indent=Cm(.8)
        f.space_before=Pt(6);f.space_after=Pt(6);f.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
        for r in p.runs:
            r.font.name='Times New Roman';r.font.size=Pt(13)
for table in d.tables:
    for row in table.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.first_line_indent=Cm(0)
                p.paragraph_format.line_spacing=1.15
                for r in p.runs:r.font.name='Times New Roman';r.font.size=Pt(11)
                if '123,31' in p.text:p.text=p.text.replace('123,31','137,14')
        trpr=row._tr.get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))

# Replace selected existing figures with current diagrams and real screenshots.
replacements={'Hình 4.1.':'33-kien-truc.png','Hình 4.4.':'04-tim-viec.png','Hình 4.5.':'14-duong-gioi-thieu.png'}
for p in list(d.paragraphs):
    if p.style.name=='Report Caption Figure':
        for prefix,filename in replacements.items():
            if p.text.startswith(prefix):
                el=p._p.getprevious()
                if el is not None and el.xpath('.//w:drawing'):
                    from docx.text.paragraph import Paragraph
                    imgp=Paragraph(el,d);imgp.clear();imgp.alignment=WD_ALIGN_PARAGRAPH.CENTER
                    imgp.add_run().add_picture(str(ASSETS/filename),width=Cm(15))
                    imgp.paragraph_format.keep_with_next=True
                if prefix=='Hình 4.4.':p.text='Hình 4.4. Giao diện tra cứu dữ liệu tuyển dụng đã chuẩn hóa'

chap6=next(p for p in d.paragraphs if p.style.name=='Heading 1' and p.text=='THỬ NGHIỆM VÀ TRIỂN KHAI')


def add(text, style='Normal', before=chap6):
    return before.insert_paragraph_before(text,style=style)


fig_no=0
def figure(filename,caption,before=chap6):
    global fig_no
    fig_no+=1
    p=before.insert_paragraph_before();p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent=Cm(0);p.paragraph_format.keep_with_next=True
    im=Image.open(ASSETS/filename)
    width=min(15,10.8*im.width/im.height)
    p.add_run().add_picture(str(ASSETS/filename),width=Cm(width))
    p=before.insert_paragraph_before(f'Hình 5.{fig_no}. {caption}',style='Report Caption Figure')
    p.paragraph_format.keep_with_next=False


add('LUỒNG CHỨC NĂNG TRÊN ỨNG DỤNG WEB','Heading 2')
add('Các màn hình dưới đây được ghi nhận ngày 14/11/2026 trên ứng dụng đang hoạt động. Dữ liệu tuyển dụng được đọc từ nguồn đã kiểm định, còn các thao tác ghi sử dụng database diễn tập riêng. Tài khoản và CV trong ảnh là dữ liệu minh họa. Mỗi luồng được mô tả theo đầu vào, thao tác và kết quả để làm rõ mối liên hệ giữa giao diện và thành phần xử lý.')
figure('34-luong-khai-thac.png','Hai nhánh khai thác dữ liệu và xử lý giới thiệu')

workflows=[
('Đăng nhập và quản lý hồ sơ',
 'Người dùng đăng nhập để hệ thống xác định quyền truy cập tới hồ sơ và không gian cá nhân. Thông tin xác thực ứng dụng được lưu trong database nghiệp vụ; mật khẩu được băm Argon2id. Đây là tài khoản sử dụng web, khác với tài khoản quản trị hoặc tài khoản chỉ đọc của ArangoDB. Sau xác thực, backend cấp token và kiểm quyền ở từng yêu cầu; việc biết một ID không đủ để đọc CV của người khác.',
 'Tại hồ sơ nghề nghiệp, người dùng khai vị trí, ngành, địa điểm, kinh nghiệm và kỹ năng. Tên kỹ năng ngoài danh mục vẫn được lưu theo nội dung tự khai. Khi gợi ý trên dữ liệu nguồn, chỉ phần đối chiếu được với từ điển mới tham gia truy vấn. Trong ví dụ, hồ sơ ngành Kế toán có các kỹ năng Excel, MISA và giao tiếp; địa điểm và kỳ vọng lương phục vụ mô tả mong muốn, chưa tham gia điểm gợi ý của nhánh dữ liệu nguồn.',
 '03-ho-so.png','Khai báo hồ sơ và kỹ năng của ứng viên minh họa'),
('Tra cứu và xem chi tiết công việc',
 'Từ trang Tìm việc làm, người dùng chọn ngành, năm nguồn hoặc từ khóa để thu hẹp danh sách. Frontend gửi điều kiện tới API; backend truy vấn các document và chỉ mục ở ArangoDB nguồn. Khi mở một thẻ công việc, ID và phiên bản được chuyển sang trang chi tiết. Nội dung gốc, địa điểm, lương và kỹ năng được trình bày để người dùng kiểm tra căn cứ trước khi lưu.',
 'Tin trong nguồn được dùng để tham khảo yêu cầu nghề nghiệp. Năm nguồn không xác nhận ngày đăng và không chứng minh tin còn tuyển. Vì vậy trang chi tiết hỗ trợ lưu cơ hội, soạn CV và xem nội dung tương đồng, nhưng không gửi hồ sơ tới doanh nghiệp từ tin lịch sử. Các nội dung tương đồng được tìm qua liên kết công việc – kỹ năng – công việc và xếp theo Jaccard trong tập ứng viên có giới hạn.',
 '07-chi-tiet.png','Chi tiết công việc từ nguồn lịch sử và hành động lưu'),
('Gợi ý theo hồ sơ hoặc CV',
 'Người dùng chọn Hồ sơ nghề nghiệp hoặc một bản CV đã lưu tại trang Công việc dành cho bạn. Với lựa chọn CV, đầu vào chỉ gồm các mục kỹ năng của CV đó; hệ thống không cộng thêm kỹ năng hồ sơ và không tự trích kỹ năng từ đoạn giới thiệu. Cả hai lựa chọn vẫn sử dụng ngành trong hồ sơ. Bởi vậy khi chuyển từ CV kế toán sang CV lập trình, người dùng cần kiểm tra và điều chỉnh ngành trước khi đối chiếu.',
 'Sau khi nhận diện tên và alias, API lấy các công việc liên quan qua cạnh kỹ năng, gộp ID và đếm lại kỹ năng chung. Trong ảnh, Excel, MISA và giao tiếp đều đã được nhận diện; thẻ kết quả hiển thị ba kỹ năng phù hợp. Con số này là số phần tử giao của hai tập kỹ năng, không phải phần trăm phù hợp hay xác suất được tuyển. Nếu ngành chưa nhận diện hoặc không có kỹ năng khớp, giao diện trả trạng thái tương ứng và dẫn về đúng nguồn đầu vào cần sửa.',
 '06-goi-y-cv.png','Gợi ý từ kỹ năng của CV, ngành lấy từ hồ sơ'),
('Lưu cơ hội và chuẩn bị CV',
 'Nút Lưu công việc tạo một cơ hội riêng thuộc người dùng, gắn ID và phiên bản dữ liệu nguồn. Trang Việc đã lưu cho phép ghi chú, cập nhật giai đoạn chuẩn bị và chọn CV liên quan. Các thay đổi này chỉ cập nhật không gian cá nhân, không sửa document công việc của bộ dữ liệu. Ràng buộc theo người dùng, ID và phiên bản giúp thao tác lưu lặp không tạo nhiều cơ hội giống nhau.',
 'Từ cơ hội đã chọn, người dùng chuyển đến trang CV để soạn thông tin, kinh nghiệm, học vấn và từng kỹ năng. CV cần được lưu trước khi dùng làm đầu vào gợi ý; các mục kỹ năng có thể ngăn bằng dấu chấm phẩy, dấu phẩy hoặc xuống dòng. Chức năng In/PDF tạo bản trình bày để người dùng tự sử dụng. Nguyên mẫu chưa có chức năng tải tệp CV bên ngoài, OCR hay phân tích tự động tài liệu PDF/DOCX.',
 '08-viec-da-luu.png','Theo dõi cơ hội đã lưu và bản CV chuẩn bị'),
('Soạn và xem trước CV',
 'Mỗi tài khoản có thể lưu tối đa năm bản CV để chuẩn bị cho các vị trí khác nhau. Màn hình soạn đặt biểu mẫu bên cạnh bản xem trước, giúp kiểm tra cách nội dung xuất hiện trước khi in. CV minh họa trong ảnh chứa tên và email thử nghiệm, không phải hồ sơ cá nhân lấy từ hệ thống đang sử dụng.',
 'CV được lưu ở resume_documents theo chủ sở hữu. Chỉ chủ sở hữu được mở và cập nhật bản cá nhân. Khi ứng tuyển tin nội bộ có chia sẻ CV, dữ liệu được chụp thành bản gửi riêng; sửa CV cá nhân sau đó không làm thay đổi hồ sơ đã gửi. Cách tách này giữ được nội dung tại thời điểm ứng tuyển và giới hạn phạm vi thông tin nhà tuyển dụng được đọc.',
 '09-cv.png','Biểu mẫu CV và bản xem trước của dữ liệu minh họa'),
('Thống kê thị trường và phạm vi số liệu',
 'Trang Thị trường đọc aggregate do Spark tạo và đã được xuất bản vào nguồn phục vụ. Với bộ lọc Kế toán, năm nguồn 2025, mẫu số là 13.273 nội dung đại diện. Biểu đồ hiển thị số nội dung có từng kỹ năng; một nội dung có thể nhắc nhiều kỹ năng nên tổng các cột không bằng số công việc. Số cặp kỹ năng đồng xuất hiện được đọc cùng phạm vi và không được diễn giải như quan hệ nhân quả.',
 'Khi thay bộ lọc, API chọn nhóm thống kê đã công bố thay vì chạy lại Spark. Trang Phân tích tuyển dụng bổ sung truy vấn AQL theo phạm vi đang chọn và có các biểu đồ toàn tập được ghi riêng mẫu số. Đối chiếu Spark và AQL phải dùng cùng ngành, năm, phiên bản và countDistinct ID. Các thống kê lương tháng chưa được công bố vì phần lớn nội dung thiếu kỳ trả rõ ràng.',
 '10-thi-truong.png','Thống kê Spark cho ngành Kế toán, năm nguồn 2025'),
('Khám phá quan hệ trong dữ liệu tuyển dụng',
 'Người dùng mở một công việc làm điểm xuất phát của đồ thị nguồn. API duyệt các cạnh tới kỹ năng, ngành, địa điểm và nhãn tổ chức, sau đó trả tập đỉnh/cạnh được giới hạn. React Flow chỉ bố trí và hiển thị tập kết quả này; việc truy vấn quan hệ được thực hiện tại ArangoDB. Danh sách quan hệ đi kèm giúp đọc dữ liệu khi sơ đồ có nhiều nhãn hoặc trên màn hình nhỏ.',
 'Ví dụ ID đại diện 14803 có các liên kết trực tiếp tới giao tiếp, ngành Bảo hiểm, địa điểm và nhãn tổ chức trong nguồn. Đây là quan hệ được rút từ nội dung tuyển dụng. Đồ thị này không chứng minh người dùng đang làm tại tổ chức đó và không được dùng thay mạng kết nối phục vụ giới thiệu.',
 '12-kham-pha.png','Đồ thị quan hệ trực tiếp của một nội dung tuyển dụng'),
('Kết nối và quyền chia sẻ',
 'Tại Mạng lưới, người dùng xem các kết nối được chấp nhận, lời mời đến và lời mời đã gửi. Thêm kết nối bắt đầu bằng mã hồ sơ được người nhận chia sẻ; hệ thống kiểm tra khả năng hiển thị trước khi cho xem và gửi lời mời. Một lời mời chưa được chấp nhận chưa đủ điều kiện tham gia đường giới thiệu.',
 'Quyền xuất hiện trong tìm kiếm, trong đường giới thiệu và quyền hiển thị thông tin nghề nghiệp được người dùng điều chỉnh tại Quyền riêng tư. Backend kết hợp các cờ quyền này với trạng thái tài khoản, kết nối và danh sách chặn. Do đó một đường có thể không còn hợp lệ sau khi quan hệ hoặc quyền chia sẻ thay đổi; việc kiểm tra không chỉ nằm ở phần ẩn nút trên giao diện.',
 '13-mang-luoi.png','Mạng kết nối của tài khoản diễn tập'),
('Tìm và giải thích đường giới thiệu',
 'Với tin nội bộ còn mở, ứng viên chọn Xem đường giới thiệu. API duyệt mạng nghiệp vụ tới người đang có quan hệ làm việc hiện tại và đã xác minh tại công ty đích, trong tối đa ba kết nối. Điều kiện accepted/active, quyền chia sẻ và chặn được dùng để loại nhánh và lọc kết quả; đường không hợp lệ không được đưa ra để người dùng chọn.',
 'Trong ví dụ mô phỏng, ứng viên A đi qua cầu nối B tới người giới thiệu C bằng hai kết nối. Mức tin cậy khai báo trung bình là 0,85, nên điểm đường bằng 0,6 × 0,85 + 0,4 ÷ 2 = 0,71, hiển thị 71/100. Một đường ba kết nối khác được giữ làm phương án thay thế. Điểm này phục vụ xếp hạng đường trong mạng đã biết, không phải tỷ lệ giới thiệu thành công.',
 '14-duong-gioi-thieu.png','Đường A – B – C trên mạng nghiệp vụ mô phỏng'),
('Gửi và xử lý yêu cầu giới thiệu',
 'Ứng viên chọn một người nhận từ đường hợp lệ và viết lời nhắn. Trước khi tạo yêu cầu, backend kiểm lại công việc, người tham gia và khả năng đi tới người giới thiệu theo trạng thái hiện tại. Khóa chống gửi trùng bảo vệ thao tác thử lại; revision được dùng khi cập nhật để tránh ghi đè một trạng thái đã thay đổi. Yêu cầu và thông báo liên quan được xử lý trong giao dịch.',
 'Người nhận mở yêu cầu, xem nội dung và chọn chấp nhận hoặc từ chối theo quyền. Luồng được chấp nhận có thể tiếp tục sang đã ghi nhận giới thiệu rồi hoàn tất khi có thông tin xác nhận. Người gửi theo dõi các mốc và có thể hủy ở trạng thái cho phép; hệ thống cũng quản lý hết hạn. Các trạng thái là sự kiện nghiệp vụ trong ứng dụng, không đồng nghĩa đã gửi email hay CV tới một doanh nghiệp bên ngoài.',
 '21-chap-nhan-gioi-thieu.png','Người nhận chấp nhận yêu cầu và xem lịch sử trạng thái'),
('Ứng tuyển nội bộ và quản lý bản CV gửi kèm',
 'Đối với tin nội bộ do hệ thống quản lý, ứng viên có thể chọn một CV thuộc mình và đồng ý chia sẻ trước khi gửi đơn. Backend lưu trạng thái đơn và bản CV tại thời điểm gửi trong application_resumes. Người quản lý tin được đọc bản gửi gắn với đơn của tin mình quản lý; quyền này không cho phép mở kho CV cá nhân của ứng viên.',
 'Người quản lý cập nhật tiến độ tiếp nhận theo quy trình cho phép; ứng viên theo dõi trong Đơn ứng tuyển. Khi ứng viên rút đơn hoặc thu hồi đồng ý chia sẻ, bản CV gửi kèm được xóa theo quy tắc nghiệp vụ. Luồng này minh họa quản lý quyền và giao dịch trên dữ liệu ứng dụng. Nó được trình bày như chức năng hỗ trợ, tách khỏi hai trọng tâm gợi ý công việc và tìm người giới thiệu.',
 '22-quan-ly-ung-tuyen.png','Người quản lý tin tiếp nhận đơn trong môi trường diễn tập'),
('Quyền riêng tư và thông báo nghiệp vụ',
 'Trang Quyền riêng tư cho phép người dùng lựa chọn khả năng được tìm thấy, xuất hiện trong đường giới thiệu và chia sẻ thông tin nghề nghiệp. Các lựa chọn được lưu vào hồ sơ nghiệp vụ rồi được backend dùng trong các truy vấn và phép kiểm quyền. Thay đổi quyền có thể làm mất một đường giới thiệu trước đây; kết quả tìm đường vì vậy phải được kiểm lại ở thời điểm tạo yêu cầu.',
 'Thông báo được hình thành từ các sự kiện nghiệp vụ như kết nối và yêu cầu giới thiệu. Người nhận mở thông báo để đi tới đúng đối tượng được chia sẻ, nhưng quyền đọc vẫn được kiểm lại khi tải đối tượng đó. Một thông báo cũ không cấp quyền xem tài nguyên đã bị thu hồi. Phần ghi nhận thông báo được phối hợp với thay đổi trạng thái để tránh hiển thị một sự kiện chưa được lưu thành công.',
 '18-quyen-rieng-tu.png','Thiết lập quyền chia sẻ của tài khoản minh họa')
]
for title,a,b,img,caption in workflows:
    add(title,'Heading 3');add(a);add(b);figure(img,caption)

add('TƯƠNG TÁC VÀ KIỂM CHỨNG TRÊN ARANGODB','Heading 2')
add('Giao diện quản lý được truy cập tại http://localhost:8529. Sau đăng nhập, người vận hành chọn đúng database nguồn tinix_staging_20261025. Các collection tn_jobs và những collection cạnh không nằm trong _system; chọn sai database sẽ gây lỗi collection or view not found. Tài khoản chỉ đọc được dùng để minh họa, không cần cấp quyền quản trị hay nạp lại dữ liệu đang hoạt động.')
figure('27-arango-collections.png','Các collection document và edge trong database nguồn')
add('Dữ liệu có sẵn trong giao diện vì các bước tạo cấu trúc, nhập và kiểm định đã được thực hiện trước. Spark xuất đỉnh/cạnh từ tập chuẩn hóa; importer tạo database đích, collection và named graph khi cần, nạp đỉnh trước cạnh theo lô, rồi đối chiếu số lượng và đầu mút. Chỉ sau khi đạt kiểm định, trạng thái nhập được hoàn tất và các thành phần phục vụ mới sử dụng phiên bản đó. Giao diện ArangoDB giúp kiểm chứng kết quả lưu, không tự thực hiện các quy tắc chuẩn hóa của Spark.')
add('Ở mục Queries, truy vấn kiểm quy mô bên dưới trả một document tổng hợp. Tên collection được lấy từ schema thực tế. Kết quả ghi nhận trong lượt chụp là 576.595 công việc, 63 kỹ năng, 39 ngành và 64 nhãn địa điểm. Đây là số thực thể theo mô hình của nguồn, không phải số tài khoản hay số công ty đã được xác minh.')
add('RETURN {jobs: LENGTH(tn_jobs), skills: LENGTH(tn_skills),\n        industries: LENGTH(tn_industries), locations: LENGTH(tn_locations)}','Report Code')
figure('28-arango-query.png','AQL đếm trực tiếp các collection nguồn')
add('Truy vấn traversal sau lấy các đường một bước từ công việc đại diện 14803. Trường vertices trong path chứa document đỉnh, edges chứa các cạnh nối. Kết quả Graph trên giao diện là cách xem tập đường truy vấn trả về; LIMIT 12 chỉ giới hạn số kết quả hiển thị. Nó không diễn tả toàn bộ 2.798.733 cạnh của nguồn.')
add("FOR v, e, p IN 1..1 OUTBOUND 'tn_jobs/j14803'\n  GRAPH 'tinix_network'\n  LIMIT 12\n  RETURN p",'Report Code')
figure('29-arango-traversal.png','Traversal AQL và đồ thị quan hệ trực tiếp')
add('Trong khi đó, truy vấn giới thiệu chạy trên database nghiệp vụ và graph jobReferralGraph. Hai database có phạm vi collection riêng; backend mở kết nối thích hợp rồi phối hợp thông tin cần thiết. Không có một phép JOIN AQL xuyên hai database và không có cạnh employment được suy ra từ nhãn công ty của tập tuyển dụng.')

add('TƯƠNG TÁC VÀ QUAN SÁT THỰC THI SPARK','Heading 2')
add('Phiên tương tác được mở bằng scripts/start-spark-demo.ps1. Chương trình tạo SparkSession local[2], đọc raw và các part chuẩn hóa theo manifest, rồi đăng ký view jobs_normalized. Người trình bày gõ lệnh ở dấu nhắc Python; Spark UI tại http://localhost:4040 dùng để quan sát thực thi, không phải biểu mẫu nhập hoặc chỉnh sửa dữ liệu. Cổng thực tế được in khi khởi động; giao diện chỉ tồn tại trong thời gian ứng dụng Spark còn chạy [3].')
add("check()\ntop_skills('accounting', 2025).show(5, truncate=False)\nindustry_counts.explain('formatted')",'Report Code')
add('Hàm check kích hoạt các phép đếm raw, nội dung đại diện và nhóm Kế toán năm 2025. Sau đó top_skills lọc cùng ngành/năm, explode mảng kỹ năng, groupBy theo kỹ năng và countDistinct ID. Các phép biến đổi tạo kế hoạch; count, first hoặc show mới kích hoạt thực thi. Vì một hành động có thể cần nhiều job và mỗi job có nhiều stage, số job trên UI không đồng nhất với số bước nghiệp vụ của quy trình.')
figure('24-spark-jobs.png','Các job hoàn tất trong phiên Spark chỉ đọc ngày 14/11/2026')
add('Trang Stages giúp quan sát các nhóm tác vụ, số task thành công và sự phân chia công việc. Trang SQL/DataFrame ghi các truy vấn DataFrame đã thực thi và cho phép mở kế hoạch để xem scan, filter, aggregate và trao đổi dữ liệu. Trong cấu hình local[2], các task chạy trên một máy; ảnh giao diện không chứng minh hệ thống đã triển khai cụm nhiều máy.')
figure('26-spark-sql.png','Lịch sử thực thi SQL/DataFrame của phiên phân tích')
add('Kết quả kiểm lại là 606.878 dòng raw, 576.595 nội dung đại diện và 13.273 nội dung Kế toán năm 2025. Năm kỹ năng đầu có tần suất lần lượt là phần mềm kế toán 5.859, Excel 5.149, MISA 3.836, giao tiếp 3.308 và tin học văn phòng 3.265. Các con số được dùng để đối chiếu cùng mẫu số với AQL và trang Thị trường; không diễn giải tần suất như yêu cầu bắt buộc ở mọi công việc.')
add('Phiên minh họa đọc lại đầu ra đã chuẩn hóa và không ghi đè raw, manifest hay dữ liệu đang phục vụ. Thời gian hiển thị ở từng job của phiên này không thay cho thời gian chuẩn hóa toàn bộ. Khi kết thúc, spark.stop() và exit() đóng phiên và UI; kết quả đã xuất bản vẫn tiếp tục phục vụ web. Trang Quy trình dữ liệu trình bày receipt của job xuất bản trước đó, tách với phiên phân tích tương tác mới.')
figure('11-quy-trinh.png','Luồng dữ liệu và thông tin lượt xử lý đã công bố trên web')

# Add explicit data limitations and technology tradeoff in analytical chapters.
target=next(p for p in d.paragraphs if p.style.name=='Heading 1' and p.text=='CƠ SỞ LÝ THUYẾT')
target=next(p for p in d.paragraphs if p.style.name=='Heading 2' and p.text=='TRIỂN KHAI, PHỤC HỒI VÀ ĐÁNH GIÁ KẾT QUẢ')
add('Quy mô 606.878 dòng Parquet, khoảng 293 MB, chưa buộc phải dùng nền tảng phân tán; công cụ trên một máy hoặc cơ sở dữ liệu quan hệ vẫn có thể thực hiện nhiều phép phân tích tương đương. Trong đề tài, Spark được sử dụng để xây dựng quy trình theo phân vùng, quản lý các bước biến đổi và chuẩn bị đầu ra có kiểm định. ArangoDB được lựa chọn cho mô hình document kết hợp quan hệ và traversal nhiều bước. Giá trị thực nghiệm nằm ở cách phối hợp và kiểm chứng luồng xử lý; chưa có đo đối chứng để kết luận hai công nghệ này luôn nhanh hơn phương án khác.',before=target)
target=next(p for p in d.paragraphs if p.style.name=='Heading 2' and p.text=='CÁC LUỒNG SỬ DỤNG CHÍNH')
add('Tệp nguồn được cố định theo revision trên Hugging Face và được kiểm tra bằng SHA-256; giá trị đầy đủ được lưu trong hồ sơ nguồn của dự án. Giấy phép được công bố là CC BY-NC 4.0; báo cáo ghi nguồn Tinix AI và sử dụng trong phạm vi học tập, phi thương mại [1]. Bản nguồn chứa thông tin tuyển dụng, không cung cấp danh tính nhân viên hay quan hệ xã hội để tạo mạng giới thiệu thật.',before=target)
target=next(p for p in d.paragraphs if p.style.name=='Heading 2' and p.text=='THỜI GIAN XỬ LÝ VÀ ĐÁNH GIÁ LUỒNG DỮ LIỆU')
add('Lượt rà soát ngày 14/11/2026 chạy lại 42 ca backend được lựa chọn, đạt trong 137,14 giây, cùng các lượt kiểm bố cục và trạng thái đã phân loại trong Bảng 6.2. Bộ 235 test được ghi ngày 12/11 thuộc lượt kiểm khác; báo cáo không cộng các bộ có thể giao nhau thành một tổng mới. Ảnh minh họa ngày 14/11 xác nhận các màn hình và một số thao tác diễn tập, không thay cho đánh giá phù hợp nghề nghiệp bằng dữ liệu có nhãn.',before=target)

# Normalize chapter numbering as literal text so Word/LibreOffice agree.
chapter=section=subsection=0
for p in d.paragraphs:
    if p.style.name=='Heading 1':
        chapter+=1;section=subsection=0;p.text=f'CHƯƠNG {chapter}: {p.text}'
    elif p.style.name=='Heading 2' and chapter:
        section+=1;subsection=0;p.text=f'{chapter}.{section}. {p.text}'
    elif p.style.name=='Heading 3' and chapter:
        subsection+=1;p.text=f'{chapter}.{section}.{subsection}. {p.text}'
    if p.style.name in ('Heading 1','Heading 2','Heading 3'):
        pr=p._p.get_or_add_pPr()
        for old in list(pr.findall(qn('w:numPr'))):pr.remove(old)
        np=OxmlElement('w:numPr');ni=OxmlElement('w:numId');ni.set(qn('w:val'),'0');np.append(ni);pr.append(np)
        p.paragraph_format.first_line_indent=Cm(0)
for p in d.paragraphs:
    if p.style.name=='Report Code':
        p.paragraph_format.first_line_indent=Cm(0);p.paragraph_format.line_spacing=1.05
        p.paragraph_format.keep_together=True
        for r in p.runs:r.font.name='Consolas';r.font.size=Pt(10)
    if p.text.startswith('[') and 'http' in p.text:
        p.paragraph_format.first_line_indent=Cm(0);p.paragraph_format.line_spacing=1.15
        for r in p.runs:r.font.size=Pt(11)
        p.add_run(' (Truy cập ngày 14/11/2026.)')
d.core_properties.title='Hệ thống gợi ý việc làm và đường kết nối giới thiệu'
d.core_properties.subject='Báo cáo đồ án học phần – Nhóm 20'
d.core_properties.author='Nguyễn Thanh Nam; Lê Đông Phước'
d.core_properties.comments='Biên tập từ báo cáo nguồn; bố cục đối chiếu mẫu KLTN. Ảnh và kết quả thực nghiệm ghi phạm vi riêng.'
d.save(DOCX)


# Application presentation: new content, original theme, twenty concise slides.
prs=Presentation(ROOT/'DATA_/Bigdata_DoAn.pptx')
for rid in list(prs.slides._sldIdLst):
    prs.part.drop_rel(rid.rId);prs.slides._sldIdLst.remove(rid)
prs.slide_width=Inches(13.333333);prs.slide_height=Inches(7.5)


def textbox(slide,text,x,y,w,h,size=24,color=INK,bold=False):
    box=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=box.text_frame
    tf.word_wrap=True;tf.margin_left=0;tf.margin_right=0;tf.margin_top=0;tf.margin_bottom=0
    for i,line in enumerate(text.split('\n')):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph();p.text=line
        p.font.name='Arial';p.font.size=PPt(size);p.font.bold=bold;p.font.color.rgb=RGBColor.from_string(color.strip('#'))
        p.space_after=PPt(12)
    return box


def picture(slide,name,x,y,w,h):
    img=ASSETS/name;im=Image.open(img);ratio=im.width/im.height
    ww=min(w,h*ratio);hh=ww/ratio
    slide.shapes.add_picture(str(img),Inches(x+(w-ww)/2),Inches(y+(h-hh)/2),width=Inches(ww),height=Inches(hh))


slides=[
('GỢI Ý VIỆC LÀM\nVÀ ĐƯỜNG KẾT NỐI GIỚI THIỆU',
 'Ứng dụng ArangoDB và Apache Spark\nGVHD: ThS. Ngô Dương Hà\nNguyễn Thanh Nam – 2001230540\nLê Đông Phước – 2001230699',None,
 'Giới thiệu hai câu hỏi chính: công việc nào có kỹ năng liên quan, và có thể tìm người giới thiệu qua những kết nối hợp lệ nào. Đây là nguyên mẫu local. Không trình bày CV như trọng tâm thay thế đề tài.'),
('BÀI TOÁN VÀ PHẠM VI',
 'Tìm công việc và giải thích kỹ năng chung\nTìm đường tới người giới thiệu, tối đa 3 kết nối\nNguồn tuyển dụng lịch sử tách với mạng nghiệp vụ\nCV và đơn nội bộ là chức năng hỗ trợ',None,
 'Người dùng nhận gợi ý qua ngành và kỹ năng đã khai. Tin lịch sử không được coi là đang tuyển. Mạng giới thiệu dùng seed mô phỏng vì tập nguồn không có nhân viên và quan hệ xã hội. Không mô tả thành hệ thống tuyển dụng đã kết nối doanh nghiệp thật.'),
('NGUỒN DỮ LIỆU VÀ QUYỀN SỬ DỤNG',
 'Tinix AI · Vietnamese Job Descriptions\n606.878 dòng · 14 trường · năm nguồn 2022–2026\nParquet ≈ 293 MB · revision và SHA-256 cố định\nCC BY-NC 4.0 · dùng học tập, ghi nguồn',None,
 'Nguồn: https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions. Revision 679c3a17347ff6ce769d9bf510c122a087493cf6. Số lượng là phép đếm file thực tế, khác số làm tròn 607k trên trang. Không dùng năm nguồn làm ngày đăng. Nhãn công ty chưa xác minh pháp nhân.'),
('KIẾN TRÚC TỔNG THỂ','Spark chuẩn bị dữ liệu theo lô; API phục vụ truy vấn tương tác.','33-kien-truc.png',
 'Đi theo mũi tên nguồn → Spark → Parquet và đồ thị xuất → nhập ArangoDB. Thống kê đã tính được xuất bản trước. FastAPI đọc nguồn và xử lý dữ liệu nghiệp vụ ở database riêng. Mở trang không khởi động lại Spark. Ảnh kiến trúc là sơ đồ hiện thực, không phải ảnh chụp kết quả.'),
('VÌ SAO DÙNG SPARK VÀ ARANGODB?',
 'Spark: biến đổi theo phân vùng, nhóm và tổng hợp\nArangoDB: document + cạnh + traversal + AQL\nTập dữ liệu hiện tại vẫn xử lý được bằng công cụ khác\nChưa có đối chứng để kết luận nhanh hơn',None,
 'Nếu được hỏi không dùng hai công nghệ vẫn phân tích được, thừa nhận đúng: quy mô này chưa bắt buộc phân tán. Giá trị đồ án là xây dựng pipeline có kiểm định, khai thác quan hệ và tích hợp kết quả. Spark local[2] không phải cluster; ArangoDB single-server. Cần benchmark cùng workload, tài nguyên và dữ liệu mới kết luận hiệu năng.'),
('TỪ RAW ĐẾN DỮ LIỆU ĐẠI DIỆN',
 '606.878 raw → 576.595 nội dung đại diện\nGộp chính xác 13 trường ngoài ID, có năm nguồn\n30.283 dòng trùng dư vẫn có raw và lineage\n606.878 ánh xạ truy vết được giữ lại',None,
 'Tạo biểu diễn nội dung có thứ tự và null rõ ràng, SHA-256 rồi groupBy. Chọn ID nhỏ nhất làm đại diện; không xóa theo tiêu đề gần giống. Một nội dung có thể có nhiều bản nguồn. 576595 không có nghĩa chỉ chuẩn hóa một phần; đó là tập đại diện sau gộp theo quy tắc.'),
('CHUẨN HÓA VÀ KIỂM CHẤT LƯỢNG',
 'Giữ văn bản gốc và thuộc tính dẫn xuất\nĐịa điểm: tách đoạn “;”, giữ trạng thái mơ hồ\nLương: cận, tiền tệ, kỳ trả; USD giữ nguyên\n420.048 nội dung có kỹ năng khớp từ điển',None,
 'Thiếu không thay bằng 0. 537004/576595 nội dung chưa xác định kỳ trả; không công bố lương tháng trung bình toàn nguồn. contract_type khác work_mode. 72,85% là độ phủ nội dung có kỹ năng nhận diện, không phải accuracy. Kỹ năng nhận diện là mention có bằng chứng, không mặc định bắt buộc.'),
('SPARK THỰC SỰ CHẠY Ở ĐÂU?',
 'Lệnh Python kích hoạt count, groupBy, show\nJobs / Stages / SQL cho thấy thực thi\nlocal[2] · Spark 4.2.0 · một máy','24-spark-jobs.png',
 'Mở scripts/start-spark-demo.ps1, gõ check(); top_skills("accounting",2025).show(5,truncate=False). UI http://localhost:4040 chỉ tồn tại khi phiên còn chạy. Ảnh ngày14/11 là phiên phân tích chỉ đọc, không phải rerun chuẩn hóa. SQL/DataFrame mở kế hoạch scan, filter, aggregate; không gõ Python vào UI.'),
('ĐỒ THỊ DỮ LIỆU TRONG ARANGODB',
 '576.595 công việc · 685.958 đỉnh\n2.798.733 cạnh · 4 nhóm quan hệ nguồn\nMạng người dùng và employment lưu riêng','27-arango-collections.png',
 'tn_jobs nối tn_skills, tn_industries, tn_locations, tn_company_labels. Nạp đỉnh trước cạnh, kiểm count/key/đầu mút, marker validated. Nhãn công ty không tạo người giới thiệu. Nguồn: DB tinix_staging_20261025, graph tinix_network; nghiệp vụ: graph jobReferralGraph.'),
('KIỂM CHỨNG BẰNG AQL',
 'Chọn đúng database nguồn\nĐếm collection và duyệt cạnh thật\nQueries trả document, bảng hoặc graph','28-arango-query.png',
 'Mở http://localhost:8529, dùng tài khoản chỉ đọc đã chuẩn bị và chọn tinix_staging_20261025. RETURN {jobs:LENGTH(tn_jobs),skills:LENGTH(tn_skills)}. Nếu báo collection not found, kiểm DB đang chọn trước. Không chạy bootstrap hay seed vào DB đang dùng. Một query không truy cập xuyên database.'),
('LUỒNG TÌM VÀ LƯU CÔNG VIỆC',
 'Chọn ngành, năm hoặc từ khóa\nMở chi tiết và xem kỹ năng liên quan\nLưu cơ hội → chuẩn bị CV','04-tim-viec.png',
 'Tại http://localhost:5173/jobs, kết quả trả từ AQL/ArangoSearch, không phải danh sách JSON tĩnh hoặc seed thay thế nguồn. Mở opportunities/{id}; tin lịch sử chỉ tham khảo. Việc đã lưu giữ owner và source_version. Ngành/năm bộ lọc phải đi cùng mẫu số.'),
('GỢI Ý TỪ HỒ SƠ HOẶC CV',
 'Kỹ năng lấy đúng nguồn đang chọn\nNgành luôn lấy từ hồ sơ nghề nghiệp\nXếp theo số kỹ năng chung, có giới hạn','06-goi-y-cv.png',
 'Ví dụ Kế toán: Excel; MISA; giao tiếp → ba kỹ năng được nhận diện. CV chọn riêng, không cộng kỹ năng hồ sơ, không NLP giới thiệu. Giới hạn 200–5000 liên kết mỗi kỹ năng, ngân sách 30000; đếm lại overlap đầy đủ trong tập thu thập. Không bảo đảm TopK toàn tập. Không dùng công thức 40/20/15/15/10 của catalog cho nhánh này.'),
('CÔNG VIỆC TƯƠNG ĐỒNG VÀ QUAN HỆ',
 'Công việc → kỹ năng ← công việc\nJaccard = số kỹ năng chung / số kỹ năng hợp\nĐồ thị hiển thị tập quan hệ có giới hạn','12-kham-pha.png',
 'Từ j14803 duyệt các nhãn trực tiếp; tìm tương đồng dựa kỹ năng bằng nhánh khác. Sơ đồ một công việc không phải mạng nhân viên. Jaccard chỉ tính khi đủ cơ sở, tập rỗng không tương đồng hoàn toàn. Không coi kỹ năng chưa khớp là yêu cầu bắt buộc còn thiếu.'),
('THỐNG KÊ SPARK VÀ ĐỐI CHIẾU AQL',
 'Kế toán · năm nguồn 2025 · N = 13.273\nExcel: 5.149 · MISA: 3.836\nCùng phiên bản, bộ lọc và ID phân biệt','10-thi-truong.png',
 'top_skills của Spark trả accounting_software5859/excel5149/misa3836/communication3308/office3265. AQL và web khớp mẫu số/tần suất. Hành chính2025N4351 là cohort đối chiếu khác. Một nội dung có nhiều kỹ năng nên các cột không cộng thành tổng số tin. /market đọc aggregate, /data-process đọc receipt.'),
('ĐƯỜNG TỚI NGƯỜI GIỚI THIỆU',
 'A → B → C: hai kết nối được chấp nhận\nNgười cuối làm tại công ty đích, đã xác minh\nKiểm quyền chia sẻ và chặn ở backend','14-duong-gioi-thieu.png',
 'Dữ liệu mô phỏng, tin Frontend Developer (demo), công ty Demo Tech X. 0,6×0,85+0,4/2=0,71. Công thức điểm đường khác công thức gợi ý việc. Trust là khai báo không phải xác suất. Độ sâu tối đa3, giữ phương án thay thế; không dùng nhãn công ty nguồn suy employment.'),
('GỬI VÀ XỬ LÝ YÊU CẦU',
 'Chờ xử lý → chấp nhận → ghi nhận → hoàn tất\nCó nhánh từ chối, hủy hoặc hết hạn\nKiểm lại đường, revision và chống gửi trùng','21-chap-nhan-gioi-thieu.png',
 'Ứng viên chọn người nhận từ đường hợp lệ và gửi lời nhắn. Người nhận có quyền xử lý theo trạng thái. Transaction giữ nhất quán yêu cầu/lịch sử/thông báo. Không đồng nghĩa hệ thống đã gửi email/ATS. Tin lịch sử không bật ứng tuyển hay giới thiệu ngầm.'),
('HỒ SƠ, CV VÀ PHẠM VI CHIA SẺ',
 'CV cá nhân thuộc chủ sở hữu\nỨng tuyển nội bộ cần đồng ý chia sẻ\nBản CV gửi kèm được lưu độc lập','09-cv.png',
 'resume_documents lưu tối đa5CVowner. application_resumes là snapshot khi nộp cho tin nội bộ. Người quản lý chỉ đọc snapshot đơn của tin mình quản lý. Rút đơn/thu hồi consent xóa bản gửi. UploadCV/PDFparser chưa có; In/PDF là xuất bản từ dữ liệu soạn trên web. CV là đầu vào hỗ trợ chứ không biến đề tài thành hệ thống tuyển dụng toàn diện.'),
('KẾT QUẢ KIỂM THỬ VÀ GIỚI HẠN',
 '14/11: 42 ca backend đạt · 137,14 giây\n28 lượt bố cục + 6 trạng thái + 10 lượt ứng tuyển\nSpark–AQL đối chiếu được cùng phạm vi\nChưa đánh giá relevance, tải đồng thời, cluster',None,
 'Không cộng các lượt bố cục thành44testcase độc lập. Bộ235test12/11 là lượt khác, không cộng với42. Chưa có Precision@K và dữ liệu quan hệ thực. Thời gian market59,594s hoặc nhập590,679s là workload khác, không so trực tiếp. Không lấy testpass làm accuracy hay bằng chứng production.'),
('KỊCH BẢN TRÌNH BÀY TRỰC TIẾP',
 '1. Web: hồ sơ → gợi ý → chi tiết → lưu\n2. Spark: check, top_skills → xem Jobs / SQL\n3. ArangoDB: count và traversal → đối chiếu\n4. Tin nội bộ: đường → yêu cầu → người nhận',None,
 'Chuẩn bị trước, không chạy fullETL trong10phút demo. Web5173,Arango8529,Spark4040; ghi dữ liệu dùng scripts/start-rehearsal.ps1 -ReportMode tại5174/API18002. Password diễn tập ởfileprivate, khôngchiếu. Trước mỗi bước nêu input, thao tác, output. NếuSparkUIđãđóng,mởlạiphiên;khôngnóilàwebhỏng. Kết thúc stoprehearsal vàSpark.'),
('KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN',
 'Có quy trình chuẩn hóa, truy vết và kiểm định\nCó gợi ý theo kỹ năng và đường hợp lệ\nTích hợp kết quả Spark với truy vấn ArangoDB\nTiếp theo: nhãn đánh giá, tải và triển khai mở rộng',None,
 'Kết luận trong phạm vi nguyên mẫu local và dữ liệu đã thử. Nguồn tham khảo chính: TinixAIHF; Spark4.2SQL/WebUI; ArangoDB3.12Graphs/AQL. Báo cáoWord có danh mục đầy đủ. Không khẳng định đã có tin tuyển thời gian thực, MLrecommendation, nhà tuyển dụng thực hoặc cluster. Mời trao đổi về thuật toán, lineage và phân quyền.')
]
for i,(title,body,img,notes) in enumerate(slides,1):
    if i==14:
        notes='Trong nhóm Kế toán năm nguồn 2025, mẫu số là 13.273 nội dung đại diện. Spark trả các tần suất: phần mềm kế toán 5.859, Excel 5.149, MISA 3.836, giao tiếp 3.308 và tin học văn phòng 3.265. AQL và web đối chiếu cùng phiên bản, bộ lọc và nguyên tắc đếm ID phân biệt. Nhóm Hành chính năm 2025 có 4.351 nội dung là phạm vi đối chiếu thứ hai. Các cột kỹ năng có thể cùng chứa một nội dung; không cộng thành tổng số tin hoặc diễn giải là mọi công việc đều bắt buộc có kỹ năng đó.'
    elif i==15:
        notes='Ảnh sử dụng mạng nghiệp vụ mô phỏng cho tin Frontend Developer (demo) ở Demo Tech X. Đường A – B – C có hai kết nối và mức tin cậy khai báo trung bình 0,85, nên điểm bằng 0,6 × 0,85 + 0,4 ÷ 2 = 0,71. Đây là điểm đường, khác điểm kỹ năng dùng gợi ý công việc và không phải xác suất thành công. Backend giới hạn tối đa ba kết nối, kiểm trạng thái quan hệ, quyền chia sẻ và nơi làm việc ở đích; không suy quan hệ làm việc từ nhãn công ty trong bộ dữ liệu.'
    elif i==17:
        notes='Mỗi tài khoản được lưu tối đa năm CV cá nhân. Khi nộp đơn cho tin nội bộ và đồng ý chia sẻ, hệ thống lưu một bản CV độc lập trong application_resumes; người quản lý chỉ đọc bản gửi thuộc đơn của tin mình quản lý. Rút đơn hoặc thu hồi đồng ý chia sẻ sẽ xóa bản gửi kèm. Chức năng In/PDF xuất CV được soạn trên web; tải lên và trích xuất tệp CV chưa triển khai. CV hỗ trợ đầu vào gợi ý, không thay thế trọng tâm của đề tài.'
    elif i==18:
        notes='Lượt ngày 14/11 chạy 42 ca backend được lựa chọn, đạt trong 137,14 giây. Các lượt bố cục, trạng thái gợi ý và ứng tuyển được thống kê theo tình huống và thiết bị; không cộng thành số test case độc lập. Bộ 235 test ngày 12/11 là một lượt khác, có thể giao nhau về phạm vi. Chưa có Precision@K, kiểm tải đồng thời hoặc dữ liệu mạng quan hệ thật. Thời gian tổng hợp thị trường 59,594 giây và nhập đồ thị 590,679 giây thuộc các công đoạn khác nhau, không dùng để kết luận công nghệ nào nhanh hơn.'
    elif i==19:
        notes='Chuẩn bị phiên diễn tập trước khi trình bày; không chạy lại full ETL trong thời gian demo. Web chính ở cổng 5173, ArangoDB ở 8529, Spark UI thường ở 4040. Các thao tác ghi dùng scripts/start-rehearsal.ps1 -ReportMode tại cổng 5174, API 18002, database UUID riêng. Mật khẩu diễn tập chỉ đọc từ tệp riêng và không đưa lên màn chiếu. Trước mỗi thao tác, nêu đầu vào, thành phần xử lý và kết quả dự kiến. Nếu Spark UI đã đóng, mở lại phiên Spark; web vẫn đọc kết quả đã xuất bản. Kết thúc bằng cách dừng môi trường diễn tập và phiên Spark.'
    elif i==20:
        notes='Kết luận trong phạm vi nguyên mẫu cục bộ và dữ liệu đã thử. Nguồn chính gồm Tinix AI trên Hugging Face, tài liệu Spark 4.2.0 về SQL và Web UI, cùng tài liệu ArangoDB 3.12 về graph và AQL; báo cáo Word có danh mục đầy đủ. Chưa triển khai nguồn tin thời gian thực, mô hình gợi ý học máy, kết nối nhà tuyển dụng thực hay cụm nhiều máy. Có thể trao đổi thêm về thuật toán đếm kỹ năng chung, truy vết sau gộp trùng và phân quyền truy cập CV.'
    slide=prs.slides.add_slide(prs.slide_layouts[6])
    slide._element.set('showMasterSp','0')
    slide.background.fill.solid();slide.background.fill.fore_color.rgb=RGBColor(249,250,247)
    # Remove inherited placeholders, retain the source theme only.
    for shape in list(slide.shapes):shape._element.getparent().remove(shape._element)
    bar=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,0,prs.slide_width,Inches(.13));bar.fill.solid();bar.fill.fore_color.rgb=RGBColor.from_string('0D5B52');bar.line.fill.background()
    textbox(slide,'TRƯỜNG ĐẠI HỌC CÔNG THƯƠNG TP. HỒ CHÍ MINH',.5,.3,12,.3,12,color='#60706e')
    textbox(slide,title,.5,.85,12.3,1.15,30 if i==1 else 28,bold=True,color=TEAL)
    if img and i==4:
        picture(slide,img,.5,1.65,12.3,4.95);textbox(slide,body,.6,6.65,11.8,.42,16)
    elif img:
        textbox(slide,body,.55,1.85,3.75,4.9,22)
        picture(slide,img,4.6,1.65,8.15,5.45)
    else:
        textbox(slide,body,.8,2.5 if i==1 else 2.05,11.7,4.2,26 if i!=1 else 25)
    textbox(slide,'NHÓM 20  ·  GỢI Ý VIỆC LÀM VÀ KẾT NỐI GIỚI THIỆU',.5,7.15,11,.22,10,color='#60706e')
    textbox(slide,f'{i:02d} / 20',12.1,7.1,.8,.25,11,color='#60706e')
    slide.notes_slide.notes_text_frame.text=notes
prs.core_properties.title='Gợi ý việc làm và đường kết nối giới thiệu'
prs.core_properties.author='Nguyễn Thanh Nam; Lê Đông Phước'
prs.save(PPTX)
manifest={'source_report':str(SOURCE.relative_to(ROOT)),'source_sha256':source_hash,
          'template':'DATA_/CNTT_KLCN045_NguyenHaiYen.docx','source_slides':'DATA_/Bigdata_DoAn.pptx',
          'date':'2026-11-14','new_figures_chapter_5':fig_no,'slides':len(slides),
          'status':'generated_pending_render_and_review',
          'outputs':[DOCX.name,PPTX.name],
          'screenshots':'Real running application, isolated business fixtures, read-only source; 2026-11-14'}
(BUILD/'generation.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'docx':str(DOCX.relative_to(ROOT)),'pptx':str(PPTX.relative_to(ROOT)),'figures_added':fig_no,'slides':len(slides)}))
