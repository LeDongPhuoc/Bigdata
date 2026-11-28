"""Reproducible SVG and PNG engineering diagrams for the Tinix report."""

# ruff: noqa: E501
# SVG elements and Vietnamese diagram labels stay on one line for review.

import html
import json
import os
import subprocess
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = ImageDraw = ImageFont = None

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/assets/tinix"
INK, GREEN, BLUE, GREY = "#183348", "#126e63", "#245b94", "#64748b"


class Canvas:
    def __init__(self, width, height):
        self.image = Image.new("RGB", (width, height), "white") if Image else None
        self.draw = ImageDraw.Draw(self.image) if self.image else None
        self.svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<rect width="100%" height="100%" fill="white"/>',
        ]

    def text(self, x, y, text, size=30, color=INK, bold=False):
        if self.draw:
            font = ImageFont.truetype(
                "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf", size
            )
            self.draw.text((x, y), text, font=font, fill=color)
        self.svg.append(
            f'<text x="{x}" y="{y + size}" font-family="Arial, sans-serif" font-size="{size}" fill="{color}" font-weight="{"bold" if bold else "normal"}">{html.escape(text)}</text>'
        )

    def box(self, x, y, w, h, title, lines, future=False, color=GREEN):
        fill = "#f4f6f8" if future else "#eef7f5"
        if self.draw:
            self.draw.rounded_rectangle((x, y, x + w, y + h), 12, fill=fill, outline=color, width=3)
        dash = ' stroke-dasharray="12 8"' if future else ""
        self.svg.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{color}" stroke-width="3"{dash}/>'
        )
        if future:
            # Raster status is explicit text; SVG also has dashed outlines.
            self.text(x + 18, y + 12, "KẾ HOẠCH", 20, GREY, True)
        title_y = y + 42 if future else y + 18
        title_size = 32
        while title_size > 20:
            length = len(title) * title_size * 0.56
            if self.draw:
                font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", title_size)
                length = self.draw.textlength(title, font=font)
            if length <= w - 36:
                break
            title_size -= 1
        self.text(x + 18, title_y, title, title_size, color, True)
        for i, line in enumerate(lines):
            size = 27
            while size > 20:
                length = len(line) * size * 0.53
                if self.draw:
                    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", size)
                    length = self.draw.textlength(line, font=font)
                if length <= w - 36:
                    break
                size -= 1
            self.text(x + 18, title_y + 49 + i * 37, line, size)

    def arrow(self, points, color=GREEN):
        if self.draw:
            self.draw.line(points, fill=color, width=3)
        coords = " ".join(f"{x},{y}" for x, y in points)
        self.svg.append(
            f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="3"/>'
        )
        x, y = points[-1]
        px, py = points[-2]
        if abs(x - px) >= abs(y - py):
            d = 1 if x > px else -1
            triangle = [(x, y), (x - d * 17, y - 10), (x - d * 17, y + 10)]
        else:
            d = 1 if y > py else -1
            triangle = [(x, y), (x - 10, y - d * 17), (x + 10, y - d * 17)]
        if self.draw:
            self.draw.polygon(triangle, fill=color)
        self.svg.append(
            f'<polygon points="{" ".join(f"{a},{b}" for a, b in triangle)}" fill="{color}"/>'
        )

    def save(self, name):
        OUT.mkdir(parents=True, exist_ok=True)
        if self.image:
            self.image.save(OUT / f"{name}.png", dpi=(220, 220))
        (OUT / f"{name}.svg").write_text("\n".join(self.svg) + "\n</svg>\n", encoding="utf-8")


def architecture():
    c = Canvas(2220, 1460)
    c.text(45, 25, "KIẾN TRÚC XỬ LÝ DỮ LIỆU VÀ KHAI THÁC VIỆC LÀM", 43, GREEN, True)
    c.text(
        45,
        92,
        "BATCH OFFLINE — kết quả theo phiên bản; Spark không chạy lại khi mở trang",
        28,
        GREEN,
        True,
    )
    c.box(
        45,
        150,
        350,
        190,
        "Tinix Parquet",
        ["Raw bất biến", "Revision + SHA-256", "606.878 dòng nguồn"],
    )
    c.box(
        480,
        150,
        350,
        190,
        "Apache Spark",
        ["Text • exact dedup", "Lương • địa điểm • ngành", "Nullable + quality flags"],
    )
    c.box(
        915,
        150,
        350,
        190,
        "Silver-core",
        ["jobs.parquet/ (parts)", "lineage.parquet/", "quality + manifest"],
    )
    c.box(
        1350,
        150,
        350,
        210,
        "Graph exports / Importer",
        ["Kỹ năng có bằng chứng", "Nạp đỉnh rồi cạnh theo lô", "Kiểm count và đầu mút"],
    )
    c.box(
        1785,
        150,
        390,
        210,
        "ArangoDB nguồn",
        ["AQL • ArangoSearch • graph", "576.595 nội dung đại diện", "API chỉ đọc nguồn"],
    )
    for x1, x2 in [(395, 480), (830, 915), (1265, 1350), (1700, 1785)]:
        c.arrow([(x1, 245), (x2, 245)])
    c.box(480, 435, 350, 145, "Kiểm định", ["Counts • hash • lineage", "USD giữ nguyên"])
    c.arrow([(655, 340), (655, 435)])
    c.box(
        915,
        435,
        350,
        145,
        "Thống kê Spark",
        ["Ngành / năm / kỹ năng", "Cặp kỹ năng đồng xuất hiện"],
    )
    c.arrow([(1525, 360), (1525, 405), (1090, 405), (1090, 435)])
    c.arrow([(1265, 507), (1730, 507), (1730, 400), (1830, 400), (1830, 360)])
    c.text(1310, 455, "Kiểm phiên bản / xuất bản", 24, GREEN)
    c.text(45, 650, "TRUY VẤN ONLINE — FastAPI kiểm quyền, phiên bản và policy", 30, GREEN, True)
    c.box(
        45,
        755,
        490,
        195,
        "React / TypeScript",
        [
            "Tìm / lưu việc • soạn CV",
            "Gợi ý • graph • thị trường",
            "Ứng tuyển tin hệ thống quản lý",
        ],
        color=BLUE,
    )
    c.box(
        825,
        730,
        570,
        260,
        "FastAPI: truy vấn và xếp hạng",
        [
            "ArangoSearch • AQL • traversal",
            "Gợi ý theo kỹ năng và ngành",
            "Kiểm quyền, nguồn và phiên bản",
            "Thống kê đọc aggregate Spark",
        ],
        color=BLUE,
    )
    c.arrow([(535, 825), (825, 825)], BLUE)
    c.arrow([(825, 925), (535, 925)], BLUE)
    c.text(570, 780, "Yêu cầu", 26, BLUE)
    c.text(570, 937, "Kết quả", 26, BLUE)
    c.box(
        1660,
        745,
        515,
        195,
        "Hồ sơ / CV ứng viên",
        [
            "Kỹ năng: hồ sơ hoặc CV đã lưu",
            "Ngành: lấy từ hồ sơ",
            "Thông tin tự khai, chưa xác minh",
        ],
        color=BLUE,
    )
    c.arrow([(1660, 845), (1395, 845)], BLUE)
    c.text(1420, 800, "Tiêu chí khai báo", 25, BLUE)
    c.box(
        1660,
        1020,
        515,
        175,
        "ArangoDB nghiệp vụ",
        [
            "Tài khoản • hồ sơ • CV",
            "Kết nối • giới thiệu • đơn nội bộ",
            "Quan hệ do ứng dụng quản lý",
        ],
        color=BLUE,
    )
    c.arrow([(1395, 935), (1510, 935), (1510, 1085), (1660, 1085)], BLUE)
    c.arrow([(1980, 360), (1980, 620), (1130, 620), (1130, 730)], GREY)
    c.text(1450, 650, "Truy vấn dataset đã publish", 25, GREY)
    c.box(
        45,
        1250,
        2130,
        135,
        "Phạm vi dữ liệu và quan hệ",
        [
            "Tin lịch sử dùng tra cứu và gợi ý; mạng giới thiệu độc lập. Không suy nhân viên hoặc trạng thái đang tuyển từ dữ liệu nguồn."
        ],
        color=GREY,
    )
    c.text(
        45,
        1415,
        "Mô hình hiện thực 05/11/2026 • Spark local[2] • ArangoDB single server • Xử lý batch và phục vụ truy vấn tương tác",
        24,
        GREY,
    )
    c.save("kien-truc-he-thong-tinix")


def spark_flow():
    c = Canvas(2220, 1050)
    c.text(45, 25, "SPARK HOẠT ĐỘNG TRONG LƯỢT CHUẨN HÓA LOCAL[2]", 41, GREEN, True)
    c.text(
        45,
        95,
        "Một máy Windows • Driver/JVM + Python workers • Không phải cluster nhiều máy",
        29,
        GREY,
    )
    c.box(
        45,
        180,
        490,
        190,
        "1. Driver / SparkSession",
        [
            "Đọc schema và khai báo DataFrame",
            "Tạo kế hoạch select / join / UDF",
            "Transformation chưa tự chạy",
        ],
    )
    c.box(
        855,
        180,
        540,
        190,
        "2. Spark SQL execution",
        [
            "Action kích hoạt các stage / task",
            "Exact hash + groupBy / join",
            "Shuffle theo fingerprint / ID",
        ],
    )
    c.arrow([(535, 275), (855, 275)])
    c.text(590, 225, "count / export", 27, GREEN)
    c.box(
        1720,
        180,
        450,
        190,
        "3. Local[2]",
        ["JVM thực thi task", "Tối đa 2 slot đồng thời", "Dữ liệu chia partition"],
    )
    c.arrow([(1395, 275), (1720, 275)])
    c.box(
        1720,
        470,
        450,
        205,
        "Python workers",
        ["UDF: parsers + skills", "Lương / ngành / địa điểm", "Evidence từ văn bản nguồn"],
    )
    c.arrow([(1945, 370), (1945, 470)])
    c.box(
        855,
        500,
        540,
        205,
        "4. DataFrame kết quả",
        [
            "Representative + lineage",
            "Raw giữ nguyên; unknown có cờ",
            "Skills mentions có evidence",
        ],
    )
    c.arrow([(1720, 575), (1395, 575)])
    c.box(
        45,
        500,
        490,
        205,
        "5. Worker ghi Parquet",
        ["PyArrow ghi 500 dòng/lô", "Driver chỉ nhận metadata", "Attempt riêng → commit"],
    )
    c.arrow([(855, 590), (535, 590)])
    c.box(
        45,
        805,
        2130,
        150,
        "6. Spark đọc lại đầu ra và kiểm định",
        [
            "Số dòng / ID distinct / mọi ID raw có representative / hash raw trước–sau / thống kê quality / manifest; lỗi → không publish"
        ],
    )
    c.arrow([(290, 705), (290, 805)])
    c.text(
        45,
        995,
        "Spark thực hiện biến đổi, dedup, join và tổng hợp; PyArrow ghi từng partition, driver chỉ nhận metadata.",
        27,
        GREY,
    )
    c.save("spark-chuan-hoa-tinix")


if __name__ == "__main__":
    architecture()
    spark_flow()
    if Image is None:
        # Use the installed browser renderer when the local Pillow ABI is unavailable.
        figures = ["kien-truc-he-thong-tinix", "spark-chuan-hoa-tinix"]
        specifications = [
            {"url": (OUT / f"{n}.svg").as_uri(), "output": str(OUT / f"{n}.png")} for n in figures
        ]
        javascript = """
import { chromium } from '@playwright/test';
const browser = await chromium.launch({headless:true,channel:process.env.JRN_E2E_BROWSER || 'msedge'});
try {const page = await browser.newPage({viewport:{width:2220,height:1460}});
for (const item of FIGURES) {await page.goto(item.url);await page.locator('svg').screenshot({path:item.output});}
} finally {await browser.close();}
""".replace("FIGURES", json.dumps(specifications))
        scratch = ROOT / "build/tinix-normalization"
        scratch.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["node", "--input-type=module", "-"],
            input=javascript,
            text=True,
            check=True,
            cwd=ROOT / "frontend",
            env={**os.environ, "TEMP": str(scratch), "TMP": str(scratch)},
        )
    print(OUT)
