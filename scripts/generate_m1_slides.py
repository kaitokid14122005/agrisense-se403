# -*- coding: utf-8 -*-
"""
generate_m1_slides.py
Tạo file PowerPoint M1 – Architectural Drivers cho đề tài AgriSense SE-403.
Output: docs/AgriSense_M1_Architectural_Drivers.pptx
"""

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Cm
import os

# ─── Màu chủ đạo ────────────────────────────────────────────────────────────
C_GREEN_DARK  = RGBColor(0x1A, 0x6B, 0x3A)   # Xanh lá đậm – thanh tiêu đề
C_GREEN_MID   = RGBColor(0x2E, 0x9E, 0x5B)   # Xanh lá giữa – nhấn mạnh
C_GREEN_LIGHT = RGBColor(0xD6, 0xF0, 0xDE)   # Xanh lá nhạt – nền khối
C_BLUE_DARK   = RGBColor(0x1A, 0x38, 0x6B)   # Xanh dương đậm – nền slide tiêu đề
C_BLUE_MID    = RGBColor(0x2D, 0x5F, 0xB0)   # Xanh dương giữa
C_WHITE       = RGBColor(0xFF, 0xFF, 0xFF)
C_GRAY_LIGHT  = RGBColor(0xF5, 0xF5, 0xF5)
C_GRAY_MED    = RGBColor(0x8A, 0x8A, 0x8A)
C_DARK_TEXT   = RGBColor(0x1C, 0x1C, 0x1C)
C_ORANGE      = RGBColor(0xE0, 0x7B, 0x00)   # Nhấn warning/risk
C_RED_SOFT    = RGBColor(0xC0, 0x39, 0x2B)

W  = Inches(13.33)   # 16:9 width
H  = Inches(7.5)     # 16:9 height

# ─── Helpers ─────────────────────────────────────────────────────────────────
def add_rect(slide, l, t, w, h, fill_color, border_color=None, border_pt=0):
    shape = slide.shapes.add_shape(1, l, t, w, h)   # MSO_SHAPE_TYPE.RECTANGLE = 1
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color and border_pt:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    return shape

def add_text(slide, text, l, t, w, h,
             font_size=18, bold=False, color=C_DARK_TEXT,
             align=PP_ALIGN.LEFT, wrap=True, font_name="Calibri"):
    txb = slide.shapes.add_textbox(l, t, w, h)
    tf  = txb.text_frame
    tf.word_wrap = wrap
    p   = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size    = Pt(font_size)
    run.font.bold    = bold
    run.font.color.rgb = color
    run.font.name    = font_name
    return txb

def add_header_bar(slide, title_text, subtitle_text=""):
    """Thanh màu xanh đậm chạy ngang trên cùng mỗi slide nội dung."""
    add_rect(slide, 0, 0, W, Inches(1.15), C_GREEN_DARK)
    add_text(slide, title_text,
             Inches(0.4), Inches(0.12), Inches(12), Inches(0.65),
             font_size=28, bold=True, color=C_WHITE, align=PP_ALIGN.LEFT)
    if subtitle_text:
        add_text(slide, subtitle_text,
                 Inches(0.4), Inches(0.72), Inches(11), Inches(0.38),
                 font_size=14, bold=False, color=RGBColor(0xB2, 0xDF, 0xC0),
                 align=PP_ALIGN.LEFT)

def add_bullet_box(slide, bullets, l, t, w, h,
                   bg=C_GREEN_LIGHT, label=None, label_color=C_GREEN_DARK):
    """Khối hộp chứa bullet list có nhãn tiêu đề nhỏ."""
    add_rect(slide, l, t, w, h, bg)
    if label:
        add_text(slide, label,
                 l + Inches(0.12), t + Inches(0.08), w - Inches(0.24), Inches(0.3),
                 font_size=11, bold=True, color=label_color)
    txb = slide.shapes.add_textbox(
        l + Inches(0.15), t + (Inches(0.38) if label else Inches(0.1)),
        w - Inches(0.3), h - (Inches(0.48) if label else Inches(0.2)))
    tf = txb.text_frame
    tf.word_wrap = True
    for i, (icon, line) in enumerate(bullets):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_before = Pt(2)
        run = p.add_run()
        run.text = f"{icon}  {line}"
        run.font.size  = Pt(12)
        run.font.color.rgb = C_DARK_TEXT
        run.font.name  = "Calibri"

def add_tag(slide, text, l, t, bg=C_GREEN_MID, text_color=C_WHITE, font_size=11):
    w = Inches(len(text) * 0.1 + 0.4)
    h = Inches(0.3)
    add_rect(slide, l, t, w, h, bg)
    add_text(slide, text, l + Inches(0.05), t + Inches(0.02),
             w - Inches(0.1), h - Inches(0.04),
             font_size=font_size, bold=True, color=text_color, align=PP_ALIGN.CENTER)
    return w

# ─── Slide 1: Trang bìa ──────────────────────────────────────────────────────
def slide1_cover(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])   # Blank

    # Nền chia đôi: trái xanh đậm, phải xanh nhạt
    add_rect(slide, 0, 0, Inches(7.5), H, C_BLUE_DARK)
    add_rect(slide, Inches(7.5), 0, Inches(5.83), H, C_GREEN_LIGHT)

    # Nhãn môn học
    add_rect(slide, Inches(0.4), Inches(0.4), Inches(2.8), Inches(0.4), C_GREEN_MID)
    add_text(slide, "SE403 – Kiến trúc Phần mềm",
             Inches(0.42), Inches(0.42), Inches(2.76), Inches(0.36),
             font_size=12, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)

    # Tiêu đề lớn
    add_text(slide, "AgriSense",
             Inches(0.4), Inches(1.1), Inches(7.0), Inches(1.3),
             font_size=56, bold=True, color=C_WHITE, align=PP_ALIGN.LEFT)
    add_text(slide, "Nền tảng IoT Giám sát &\nTưới tiêu Thông minh",
             Inches(0.4), Inches(2.3), Inches(7.0), Inches(1.3),
             font_size=22, bold=False, color=RGBColor(0xB2, 0xDF, 0xDB), align=PP_ALIGN.LEFT)

    # Dòng phân cách
    add_rect(slide, Inches(0.4), Inches(3.75), Inches(3.5), Inches(0.05), C_GREEN_MID)

    add_text(slide, "Giai đoạn 1 – Architectural Drivers (M1)",
             Inches(0.4), Inches(3.9), Inches(7.0), Inches(0.5),
             font_size=18, bold=True, color=RGBColor(0x90, 0xCA, 0xF9), align=PP_ALIGN.LEFT)

    # Thành viên (phần phải)
    add_text(slide, "Nhóm thực hiện",
             Inches(7.9), Inches(1.8), Inches(5.0), Inches(0.4),
             font_size=14, bold=True, color=C_GREEN_DARK)
    add_rect(slide, Inches(7.9), Inches(2.2), Inches(4.8), Inches(1.3), C_WHITE)
    add_text(slide, "🎯  Phan Anh Bảo\nLead Architect · Requirements Owner · Documentation Owner",
             Inches(8.0), Inches(2.25), Inches(4.6), Inches(0.6),
             font_size=12, bold=False, color=C_DARK_TEXT)
    add_rect(slide, Inches(7.9), Inches(3.6), Inches(4.8), Inches(1.3), C_WHITE)
    add_text(slide, "🔧  Phan Thanh Hoàng\nPrototype Lead · QA / Test Lead",
             Inches(8.0), Inches(3.65), Inches(4.6), Inches(0.6),
             font_size=12, bold=False, color=C_DARK_TEXT)

    # Context stats
    add_text(slide, "🌾  300 nông hộ   |   📡  5.000 thiết bị   |   📍  HTX Quảng Nam",
             Inches(0.4), Inches(6.4), Inches(7.0), Inches(0.5),
             font_size=13, bold=False, color=RGBColor(0xA5, 0xD6, 0xA7), align=PP_ALIGN.LEFT)

# ─── Slide 2: Bối cảnh & Bài toán khó ──────────────────────────────────────
def slide2_context(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_rect(slide, 0, 0, W, H, C_GRAY_LIGHT)
    add_header_bar(slide, "Bối cảnh Thực tế & Thách thức Kiến trúc",
                   "Điều gì làm AgriSense khó hơn một ứng dụng web CRUD thông thường?")

    # Khối bối cảnh
    add_text(slide, "🌾  Hợp tác xã Quảng Nam: 300 nông hộ · Dưa lưới & Rau sạch trong nhà màng",
             Inches(0.3), Inches(1.25), Inches(12.7), Inches(0.4),
             font_size=14, bold=True, color=C_GREEN_DARK)

    # 3 cột thách thức
    challenges = [
        ("C_BLUE", "🔌  Mất Kết Nối (24h+)",
         C_BLUE_DARK, RGBColor(0xE3, 0xF2, 0xFD),
         ["Mạng 3G/4G chập chờn vùng nông thôn",
          "Dưa lưới thiếu nước 24h → chết cháy toàn vườn",
          "⚑ Hệ thống KHÔNG thể thiết kế kiểu 'mất mạng = ngưng phục vụ'"]),
        ("C_GREEN", "🔄  Xung Đột Trạng Thái",
         C_GREEN_DARK, C_GREEN_LIGHT,
         ["Nông dân bấm van tại chỗ (Edge) lúc mất mạng",
          "Kỹ sư đổi luật tưới trên App (Cloud) cùng lúc",
          "⚑ Khi có mạng: đồng bộ thế nào không gây ngập úng?"]),
        ("C_ORANGE", "⚡  Thundering Herd",
         C_ORANGE, RGBColor(0xFF, 0xF3, 0xE0),
         ["5.000 thiết bị đồng loạt kết nối lại sau cúp điện",
          "Broker và DB I/O sập tức thì nếu không có cơ chế dàn tải",
          "⚑ Thực nghiệm QAS-02A: sập tại 120 msg/s khi fsync sai"]),
    ]
    col_w = Inches(4.1)
    for i, (_, title, title_c, bg_c, bullets) in enumerate(challenges):
        lx = Inches(0.3) + i * (col_w + Inches(0.2))
        ty = Inches(1.75)
        add_rect(slide, lx, ty, col_w, Inches(5.3), bg_c)
        add_rect(slide, lx, ty, col_w, Inches(0.5), title_c)
        add_text(slide, title, lx + Inches(0.1), ty + Inches(0.05),
                 col_w - Inches(0.2), Inches(0.4),
                 font_size=14, bold=True, color=C_WHITE)
        for j, b in enumerate(bullets):
            bold = b.startswith("⚑")
            col = C_RED_SOFT if b.startswith("⚑") else C_DARK_TEXT
            add_text(slide, ("" if b.startswith("⚑") else "▸  ") + b.lstrip("⚑ "),
                     lx + Inches(0.12), ty + Inches(0.6 + j * 1.4),
                     col_w - Inches(0.24), Inches(1.3),
                     font_size=12, bold=bold, color=col)

# ─── Slide 3: Business Goals & Stakeholders ──────────────────────────────────
def slide3_goals(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_rect(slide, 0, 0, W, H, C_GRAY_LIGHT)
    add_header_bar(slide, "Business Goals & Xung đột Stakeholders",
                   "Kết nối mục tiêu kinh doanh với quyết định kỹ thuật")

    # 3 Business Goals
    goals = [
        ("BG-01", "🌿", "Sẵn sàng Tưới 99.9%",
         "Không để chết cây dù mất kết nối Cloud 24 giờ"),
        ("BG-02", "💧", "Tiết kiệm 25–30% Nước",
         "Tưới theo ngưỡng cảm biến độ ẩm đất thực tế"),
        ("BG-03", "📈", "Mở rộng 50.000 Thiết bị",
         "Không phải thiết kế lại khi HTX kết nạp thêm xã viên"),
    ]
    for i, (code, icon, title, desc) in enumerate(goals):
        lx = Inches(0.3) + i * Inches(4.3)
        ty = Inches(1.3)
        add_rect(slide, lx, ty, Inches(4.1), Inches(1.8), C_WHITE)
        add_rect(slide, lx, ty, Inches(0.6), Inches(1.8), C_GREEN_MID)
        add_text(slide, code, lx + Inches(0.02), ty + Inches(0.6),
                 Inches(0.56), Inches(0.5),
                 font_size=10, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
        add_text(slide, icon + "  " + title,
                 lx + Inches(0.65), ty + Inches(0.1),
                 Inches(3.3), Inches(0.6),
                 font_size=14, bold=True, color=C_GREEN_DARK)
        add_text(slide, desc,
                 lx + Inches(0.65), ty + Inches(0.7),
                 Inches(3.3), Inches(0.9),
                 font_size=12, color=C_DARK_TEXT)

    # Phân cách
    add_text(slide, "⚡  Xung đột Stakeholders điển hình (Trade-off)",
             Inches(0.3), Inches(3.25), Inches(12), Inches(0.4),
             font_size=15, bold=True, color=C_BLUE_DARK)

    conflicts = [
        ("👩‍🌾  Nông dân",
         ["Muốn bật van ngay, không xác thực",
          "Mạng 3G yếu – dữ liệu tối thiểu",
          "Giao diện siêu đơn giản"],
         C_GREEN_LIGHT, C_GREEN_DARK),
        ("⚖️  Điểm Xung đột",
         ["Nông dân muốn tự do điều khiển",
          "HTX cần kiểm soát theo quy trình",
          "→ Giải pháp: Rule Priority + Safety Timeout (tự ngắt sau 15 phút)"],
         RGBColor(0xFF, 0xF0, 0xCC), C_ORANGE),
        ("🏢  Kỹ sư HTX",
         ["Yêu cầu tuân thủ quy trình VietGAP",
          "Chống cạn kiệt bể nước chung",
          "Lưu nhật ký truy xuất nguồn gốc"],
         RGBColor(0xE3, 0xF2, 0xFD), C_BLUE_DARK),
    ]
    col_w = Inches(4.1)
    for i, (title, bullets, bg, title_c) in enumerate(conflicts):
        lx = Inches(0.3) + i * (col_w + Inches(0.2))
        ty = Inches(3.75)
        add_rect(slide, lx, ty, col_w, Inches(3.4), bg)
        add_text(slide, title, lx + Inches(0.1), ty + Inches(0.08),
                 col_w - Inches(0.2), Inches(0.4),
                 font_size=13, bold=True, color=title_c)
        for j, b in enumerate(bullets):
            bold = b.startswith("→")
            add_text(slide, b,
                     lx + Inches(0.12), ty + Inches(0.55 + j * 0.9),
                     col_w - Inches(0.24), Inches(0.85),
                     font_size=12, bold=bold,
                     color=C_RED_SOFT if b.startswith("→") else C_DARK_TEXT)

# ─── Slide 4: Constraints vs Requirements ────────────────────────────────────
def slide4_constraints(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_rect(slide, 0, 0, W, H, C_GRAY_LIGHT)
    add_header_bar(slide, "Phân biệt Constraints & Requirements",
                   "Ràng buộc bất biến định hình không gian giải pháp kiến trúc")

    # Định nghĩa 2 cột
    for col, (label, color_h, color_bg, items) in enumerate([
        ("📋  REQUIREMENTS\n(Yêu cầu chức năng – nhóm có quyền chọn cách làm)",
         C_BLUE_DARK, RGBColor(0xE3, 0xF2, 0xFD),
         [("UC-01", "Nông dân bật/tắt van tưới từ app"),
          ("UC-02", "Hệ thống tự tưới khi độ ẩm < 40%"),
          ("UC-03", "Gửi cảnh báo nhiệt độ cao qua Zalo"),
          ("UC-04", "Dashboard hiển thị theo vườn / khu"),
          ("UC-05", "Cập nhật firmware OTA từ xa"),
          ("UC-06", "Xuất nhật ký canh tác cho thu mua")]),
        ("🔒  CONSTRAINTS\n(Bất biến từ thực tế – kiến trúc phải tuân theo)",
         C_RED_SOFT, RGBColor(0xFD, 0xED, 0xED),
         [("CT-01", "Pin/NLMT – Gateway không có điện lưới liên tục"),
          ("CT-02", "3G/4G chập chờn, gói 2 GB/tháng/vườn"),
          ("CT-03", "Nhiệt độ nhà màng 45–50°C → bo mạch cần tản nhiệt"),
          ("CK-01", "Chi phí phần cứng < 3 triệu VNĐ/vườn"),
          ("CK-02", "Nông dân ngại thao tác phức tạp"),
          ("CP-01", "Lưu nhật ký truy xuất nguồn gốc (VietGAP)")])
    ]):
        lx = Inches(0.3) + col * Inches(6.7)
        add_rect(slide, lx, Inches(1.3), Inches(6.4), Inches(5.9), color_bg)
        add_rect(slide, lx, Inches(1.3), Inches(6.4), Inches(0.75), color_h)
        add_text(slide, label,
                 lx + Inches(0.1), Inches(1.32), Inches(6.2), Inches(0.7),
                 font_size=12, bold=True, color=C_WHITE)
        for j, (code, text) in enumerate(items):
            ty = Inches(2.15) + j * Inches(0.82)
            add_rect(slide, lx + Inches(0.1), ty, Inches(0.7), Inches(0.65),
                     color_h if col == 1 else C_BLUE_MID)
            add_text(slide, code,
                     lx + Inches(0.1), ty + Inches(0.1), Inches(0.7), Inches(0.45),
                     font_size=9, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
            add_text(slide, text,
                     lx + Inches(0.9), ty + Inches(0.1), Inches(5.3), Inches(0.55),
                     font_size=12, color=C_DARK_TEXT)

# ─── Slide 5: Quality Attribute Scenarios ────────────────────────────────────
def slide5_scenarios(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_rect(slide, 0, 0, W, H, C_GRAY_LIGHT)
    add_header_bar(slide, "Quality Attribute Scenarios  (Chuẩn SEI 6 phần)",
                   "Kịch bản định lượng – kiểm chứng được bằng Prototype thực nghiệm")

    scenarios = [
        ("S1", "Availability", "BIÊN", C_GREEN_DARK, C_GREEN_LIGHT,
         "Mạng WAN mất 24h", "Van đóng/mở tự động 100% · Lưu ≥ 2.880 bản tin · Đồng bộ bù ≤ 5 phút"),
        ("S2", "Scalability", "INGESTION", C_BLUE_DARK, RGBColor(0xE3, 0xF2, 0xFD),
         "5.000 thiết bị Thundering Herd", "p95 latency ≤ 500 ms · Drop rate = 0%"),
        ("S3", "Performance", "ĐIỀU KHIỂN", C_BLUE_MID, RGBColor(0xE8, 0xF4, 0xF8),
         "Bấm mở van trên App (có mạng)", "Van mở thực tế ≤ 3 giây"),
        ("S4", "Performance", "CẢNH BÁO", C_BLUE_MID, RGBColor(0xE8, 0xF4, 0xF8),
         "Cảm biến nhiệt > 45°C", "Zalo nhận cảnh báo ≤ 60 giây"),
        ("S5", "Security", "TOÀN VẸN", C_RED_SOFT, RGBColor(0xFD, 0xED, 0xED),
         "Phát lại gói MQTT giả mạo lệnh van", "Từ chối 100% · Ghi audit log · Không ảnh hưởng van"),
        ("S7", "Interop.", "ADAPTER", C_ORANGE, RGBColor(0xFF, 0xF3, 0xE0),
         "Thêm cảm biến NPK nhà cung cấp mới", "Chỉ viết 1 Adapter · Không sửa code lõi"),
    ]

    # Header hàng
    for cx, header in enumerate(["Mã", "QA", "Loại", "Kích thích (Stimulus)", "Response Measure"]):
        lx = [Inches(0.3), Inches(0.72), Inches(1.4), Inches(2.45), Inches(7.2)][cx]
        ww = [Inches(0.42), Inches(0.68), Inches(1.05), Inches(4.75), Inches(5.8)][cx]
        add_rect(slide, lx, Inches(1.3), ww, Inches(0.38), C_DARK_TEXT)
        add_text(slide, header, lx + Inches(0.05), Inches(1.32), ww - Inches(0.1), Inches(0.34),
                 font_size=11, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)

    for i, (code, qa, typ, color_h, color_bg, stimulus, measure) in enumerate(scenarios):
        ty = Inches(1.68) + i * Inches(0.95)
        bg = C_WHITE if i % 2 == 0 else C_GRAY_LIGHT

        # Mã
        add_rect(slide, Inches(0.3), ty, Inches(0.42), Inches(0.9), color_h)
        add_text(slide, code, Inches(0.3), ty + Inches(0.2), Inches(0.42), Inches(0.5),
                 font_size=12, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
        # QA
        add_rect(slide, Inches(0.72), ty, Inches(0.68), Inches(0.9), color_bg)
        add_text(slide, qa, Inches(0.74), ty + Inches(0.2), Inches(0.64), Inches(0.5),
                 font_size=10, color=color_h, align=PP_ALIGN.CENTER)
        # Type
        add_rect(slide, Inches(1.4), ty, Inches(1.05), Inches(0.9), color_bg)
        add_text(slide, typ, Inches(1.42), ty + Inches(0.2), Inches(1.01), Inches(0.5),
                 font_size=10, bold=True, color=color_h, align=PP_ALIGN.CENTER)
        # Stimulus
        add_rect(slide, Inches(2.45), ty, Inches(4.75), Inches(0.9), bg)
        add_text(slide, stimulus, Inches(2.5), ty + Inches(0.15), Inches(4.65), Inches(0.7),
                 font_size=11, color=C_DARK_TEXT)
        # Measure
        add_rect(slide, Inches(7.2), ty, Inches(5.8), Inches(0.9), bg)
        add_text(slide, measure, Inches(7.25), ty + Inches(0.1), Inches(5.7), Inches(0.75),
                 font_size=11, bold=True, color=color_h)

# ─── Slide 6: Utility Tree & ASRs ────────────────────────────────────────────
def slide6_utility_tree(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_rect(slide, 0, 0, W, H, C_GRAY_LIGHT)
    add_header_bar(slide, "Utility Tree & 3 ASR Cốt Lõi",
                   "Chỉ những kịch bản (H, H) mới xứng đáng được đầu tư kiến trúc và Prototype thực nghiệm")

    # Tiêu đề ma trận
    add_text(slide, "Ma trận Đánh giá  (Business Importance, Technical Risk)",
             Inches(0.3), Inches(1.25), Inches(12.5), Inches(0.4),
             font_size=14, bold=True, color=C_DARK_TEXT)

    # Bảng xếp hạng
    rows = [
        ("S1", "Availability – Mất mạng 24h tại vườn", "H", "H", "ASR ✔", C_GREEN_DARK),
        ("S2", "Scalability – Thundering Herd 5.000 thiết bị", "H", "H", "ASR ✔", C_GREEN_DARK),
        ("S5", "Security – Giả mạo lệnh điều khiển van", "H", "H", "ASR ✔", C_GREEN_DARK),
        ("S3", "Performance – Bấm van ≤ 3s (khi có mạng)", "H", "L", "Thứ yếu", C_GRAY_MED),
        ("S6", "Security – Cập nhật OTA cho 10% thiết bị", "M", "M", "Thứ yếu", C_GRAY_MED),
        ("S7", "Interoperability – Thêm cảm biến mới", "M", "L", "Thứ yếu", C_GRAY_MED),
        ("S4", "Performance – Cảnh báo nhiệt ≤ 1 phút", "M", "L", "Thứ yếu", C_GRAY_MED),
    ]
    headers = ["Mã", "Kịch bản", "Business\nImportance", "Technical\nRisk", "Phân loại"]
    col_ws = [Inches(0.5), Inches(5.8), Inches(1.4), Inches(1.4), Inches(1.5)]
    col_xs = [Inches(0.3)]
    for w in col_ws[:-1]:
        col_xs.append(col_xs[-1] + w + Inches(0.05))

    # Header
    for cx, h in enumerate(headers):
        add_rect(slide, col_xs[cx], Inches(1.75), col_ws[cx], Inches(0.5), C_DARK_TEXT)
        add_text(slide, h, col_xs[cx] + Inches(0.05), Inches(1.75),
                 col_ws[cx] - Inches(0.1), Inches(0.5),
                 font_size=11, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)

    for i, (code, name, bi, tr, cls, cls_c) in enumerate(rows):
        ty = Inches(2.25) + i * Inches(0.65)
        is_asr = cls == "ASR ✔"
        bg = C_GREEN_LIGHT if is_asr else C_WHITE if i % 2 == 0 else C_GRAY_LIGHT

        vals = [code, name, bi, tr, cls]
        for cx, (val, cw, cx2) in enumerate(zip(vals, col_ws, col_xs)):
            add_rect(slide, cx2, ty, cw, Inches(0.6), bg)
            fc = C_GREEN_DARK if is_asr and cx == 4 else (C_RED_SOFT if val in ("H",) and cx in (2,3) else C_DARK_TEXT)
            add_text(slide, val, cx2 + Inches(0.05), ty + Inches(0.08),
                     cw - Inches(0.1), Inches(0.44),
                     font_size=12, bold=(is_asr or cx == 4),
                     color=fc, align=PP_ALIGN.CENTER if cx != 1 else PP_ALIGN.LEFT)

    # Lập luận vì sao S1 (H,H) còn S3 (H,L)
    add_rect(slide, Inches(0.3), Inches(6.85), Inches(12.73), Inches(0.5), RGBColor(0xFF, 0xF9, 0xC4))
    add_text(slide,
             "⚑  Vì sao S1 là (H,H) còn S3 chỉ (H,L)?  "
             "S3 Business=H nhưng Technical=L vì MQTT RTT ≈ 50–150 ms khi có 4G (rủi ro gần bằng 0). "
             "S1 đụng trần CAP theorem – phải chuyển dịch tính toán xuống Edge + xử lý xung đột đồng bộ 2 chiều → Technical Risk rất cao.",
             Inches(0.4), Inches(6.87), Inches(12.5), Inches(0.46),
             font_size=10.5, bold=False, color=C_DARK_TEXT)

# ─── Slide 7: AI-Log & Cam kết ───────────────────────────────────────────────
def slide7_ailog(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_rect(slide, 0, 0, W, H, C_BLUE_DARK)
    # Dải sáng dưới
    add_rect(slide, 0, Inches(5.5), W, Inches(2.0), C_GREEN_DARK)

    add_text(slide, "Cam kết Làm chủ Thiết kế",
             Inches(0.5), Inches(0.4), Inches(12), Inches(0.8),
             font_size=34, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
    add_text(slide, "AI là trợ lý – nhóm là tác giả và chịu trách nhiệm mọi dòng trong bài nộp",
             Inches(0.5), Inches(1.1), Inches(12), Inches(0.5),
             font_size=15, color=RGBColor(0xB2, 0xDF, 0xDB), align=PP_ALIGN.CENTER)

    items = [
        ("📝", "AI-Log minh bạch",
         "Ghi đầy đủ: Ngày · Thành viên · Công cụ · Mục đích · AI đề xuất gì · Nhóm giữ/sửa/bỏ gì và vì sao"),
        ("🧠", "Phản biện chủ động",
         "Loại bỏ Kubernetes/Kafka do AI gợi ý (quá nặng cho HTX 5.000 thiết bị), chọn Docker Compose + Mosquitto + Worker Pool tinh gọn hơn"),
        ("🔬", "Số liệu thực nghiệm",
         "Mọi con số lấy từ file JSONL/CSV thực tế – tuyệt đối không dùng số AI ước tính (benchmark QAS-02A đã thực hiện)"),
    ]
    for i, (icon, title, desc) in enumerate(items):
        lx = Inches(0.4) + i * Inches(4.3)
        ty = Inches(1.8)
        add_rect(slide, lx, ty, Inches(4.1), Inches(3.4), RGBColor(0x0D, 0x2B, 0x55))
        add_text(slide, icon, lx + Inches(1.5), ty + Inches(0.15), Inches(1.1), Inches(0.8),
                 font_size=32, align=PP_ALIGN.CENTER, color=C_WHITE)
        add_text(slide, title, lx + Inches(0.1), ty + Inches(0.95),
                 Inches(3.9), Inches(0.45),
                 font_size=14, bold=True, color=RGBColor(0xA5, 0xD6, 0xA7), align=PP_ALIGN.CENTER)
        add_text(slide, desc, lx + Inches(0.12), ty + Inches(1.45),
                 Inches(3.86), Inches(1.8),
                 font_size=11.5, color=RGBColor(0xCF, 0xD8, 0xDC), align=PP_ALIGN.CENTER)

    add_text(slide, "🚀  Sẵn sàng Giai đoạn 2: Thiết kế Kiến trúc (M2) & Prototype Thực nghiệm (M4)",
             Inches(0.5), Inches(5.65), Inches(12.3), Inches(0.6),
             font_size=16, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
    add_text(slide, "Prototype đã chạy: Docker Compose · Mosquitto MQTT · Cloud Ingestion · Edge Gateway · Device Shadow · Grafana Dashboard",
             Inches(0.5), Inches(6.25), Inches(12.3), Inches(0.5),
             font_size=12, color=RGBColor(0xA5, 0xD6, 0xA7), align=PP_ALIGN.CENTER)

# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    prs = Presentation()
    prs.slide_width  = W
    prs.slide_height = H

    slide1_cover(prs)
    slide2_context(prs)
    slide3_goals(prs)
    slide4_constraints(prs)
    slide5_scenarios(prs)
    slide6_utility_tree(prs)
    slide7_ailog(prs)

    out_dir = os.path.join(os.path.dirname(__file__), "..", "..", "docs")
    out_path = os.path.join(out_dir, "AgriSense_M1_Architectural_Drivers.pptx")
    out_path = os.path.normpath(out_path)
    prs.save(out_path)
    print(f"[OK] File saved: {out_path}")
    print(f"      Slides: {len(prs.slides)}")

if __name__ == "__main__":
    main()
