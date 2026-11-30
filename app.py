
import streamlit as st
from PIL import Image
import fitz
import io
import re
import base64
import base64
import cv2
import numpy as np
from io import BytesIO
from norms import build_normative_prompt

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from pathlib import Path
from google import genai
from google.genai import types

import os

LOGO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")

if os.path.exists(LOGO_PATH):
    with open(LOGO_PATH, "rb") as logo_file:
        logo_base64 = base64.b64encode(logo_file.read()).decode()

    print("Логотип загружен:", len(logo_base64), "символов")
        
else:
    logo_base64 = ""
    print("ЛОГОТИП НЕ НАЙДЕН:", LOGO_PATH)
    

def preprocess_image(image_bytes):
    """Предварительная обработка архитектурного чертежа через OpenCV."""

    image_array = np.frombuffer(image_bytes, np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

    if image is None:
        raise ValueError("Не удалось обработать изображение.")

    # Переводим изображение в оттенки серого
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Уменьшаем шум, сохраняя линии чертежа
    denoised = cv2.fastNlMeansDenoising(
        gray,
        None,
        10,
        7,
        21
    )

    # Улучшаем локальную контрастность
    clahe = cv2.createCLAHE(
        clipLimit=2.0,
        tileGridSize=(8, 8)
    )

    processed = clahe.apply(denoised)

    # Возвращаем изображение в формате PNG
    success, encoded = cv2.imencode(".png", processed)

    if not success:
        raise ValueError("Не удалось сохранить обработанное изображение.")

    return encoded.tobytes()

def create_pdf_report(score, confidence, drawing_type, report_text, image_bytes=None):
    from html import escape

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm
    )

    # Шрифт с поддержкой кириллицы для Windows и Streamlit Cloud
    from pathlib import Path

    font_candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf")
    ]

    bold_font_candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf")
    ]

    font_path = next((p for p in font_candidates if p.exists()), None)
    bold_font_path = next((p for p in bold_font_candidates if p.exists()), None)

    if font_path is None or bold_font_path is None:
        raise FileNotFoundError("Не найдены шрифты для PDF")

    pdfmetrics.registerFont(TTFont("Arial", str(font_path)))
    pdfmetrics.registerFont(TTFont("Arial-Bold", str(bold_font_path)))

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName="Arial-Bold",
        fontSize=22,
        textColor=colors.HexColor("#303A38"),
        alignment=TA_CENTER,
        spaceAfter=8
    )

    normal_style = ParagraphStyle(
        "ReportNormal",
        parent=styles["Normal"],
        fontName="Arial",
        fontSize=10,
        leading=15,
        textColor=colors.HexColor("#303A38"),
        spaceAfter=7
    )

    heading_style = ParagraphStyle(
        "ReportHeading",
        parent=normal_style,
        fontName="Arial-Bold",
        fontSize=13,
        textColor=colors.HexColor("#647D78"),
        spaceBefore=12,
        spaceAfter=7
    )


    from datetime import datetime
    from reportlab.platypus import PageBreak

    story = []

    # ОБЛОЖКА PDF
    cover_title = ParagraphStyle(
        "CoverTitle",
        parent=title_style,
        fontSize=32,
        leading=40,
        textColor=colors.HexColor("#303A38"),
        alignment=TA_CENTER,
        spaceAfter=20
    )

    cover_subtitle = ParagraphStyle(
        "CoverSubtitle",
        parent=normal_style,
        fontSize=14,
        leading=22,
        textColor=colors.HexColor("#647D78"),
        alignment=TA_CENTER
    )

    story.append(Spacer(1, 25 * mm))

    story.append(Paragraph("PLANGUARD AI", cover_title))

    story.append(Paragraph(
        "ИНТЕЛЛЕКТУАЛЬНАЯ СИСТЕМА<br/>"
        "АНАЛИЗА АРХИТЕКТУРНЫХ ПЛАНИРОВОК",
        cover_subtitle
    ))

    story.append(Spacer(1, 15 * mm))

    cover_data = [
        ["ОЦЕНКА ПРОЕКТА", "УВЕРЕННОСТЬ"],
        [f"{score}/100", str(confidence)]
    ]

    cover_table = Table(
        cover_data,
        colWidths=[75 * mm, 75 * mm],
        rowHeights=[15 * mm, 22 * mm]
    )

    cover_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F0F3F1")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#818984")),
        ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#303A38")),
        ("FONTNAME", (0, 0), (-1, 0), "Arial"),
        ("FONTNAME", (0, 1), (-1, 1), "Arial-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("FONTSIZE", (0, 1), (-1, 1), 16),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#DCE3DF")),
        ("INNERGRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#DCE3DF")),
    ]))

    story.append(cover_table)
    story.append(Spacer(1, 20 * mm))

    story.append(Paragraph(
        f"Тип чертежа: {escape(str(drawing_type))}",
        cover_subtitle
    ))

    story.append(Spacer(1, 8 * mm))

    story.append(Paragraph(
        "Дата создания отчёта: " +
        datetime.now().strftime("%d.%m.%Y"),
        cover_subtitle
    ))

    story.append(Spacer(1, 20 * mm))

    story.append(Paragraph(
        "PLANGUARD AI · ARCHITECTURAL ANALYSIS",
        cover_subtitle
    ))

    story.append(PageBreak())

    # ОСНОВНАЯ ЧАСТЬ ОТЧЁТА
    story.append(Paragraph(
        "РЕЗУЛЬТАТЫ АНАЛИЗА",
        heading_style
    ))
    story.append(Spacer(1, 10))


    # Карточки результатов

    card_style = ParagraphStyle(
        "CardText",
        fontName="Arial-Bold",
        fontSize=9,
        leading=12,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#303A38")
    )

    label_style = ParagraphStyle(
        "CardLabel",
        fontName="Arial",
        fontSize=8,
        leading=10,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#818984")
    )

    data = [
        [
            Paragraph("ОЦЕНКА ПРОЕКТА", label_style),
            Paragraph("УВЕРЕННОСТЬ", label_style),
            Paragraph("ТИП ЧЕРТЕЖА", label_style)
        ],
        [
            Paragraph(escape(str(score)), card_style),
            Paragraph(escape(str(confidence)), card_style),
            Paragraph(escape(str(drawing_type)), card_style)
        ]
    ]

    table = Table(
        data,
        colWidths=[50 * mm, 50 * mm, 70 * mm]
    )


    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F0F3F1")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#818984")),
        ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#303A38")),
        ("FONTNAME", (0, 0), (-1, 0), "Arial"),
        ("FONTNAME", (0, 1), (-1, 1), "Arial-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTSIZE", (0, 1), (-1, 1), 10),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#DCE3DF")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#DCE3DF")),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))

    story.append(table)
    story.append(Spacer(1, 20))

    # Изображение загруженного чертежа
    if image_bytes:
        from reportlab.platypus import Image as PDFImage
        from reportlab.lib.utils import ImageReader

        story.append(
            Paragraph("ЗАГРУЖЕННЫЙ ЧЕРТЁЖ", heading_style)
        )

        image_buffer = BytesIO(image_bytes)
        image_reader = ImageReader(image_buffer)

        img_width, img_height = image_reader.getSize()

        max_width = 165 * mm
        max_height = 100 * mm

        scale = min(
            max_width / img_width,
            max_height / img_height
        )

        pdf_image = PDFImage(
            image_buffer,
            width=img_width * scale,
            height=img_height * scale
        )

        story.append(pdf_image)
        story.append(Spacer(1, 15))


    story.append(Paragraph("ПОДРОБНЫЙ РЕЗУЛЬТАТ АНАЛИЗА", heading_style))

    # Добавляем текст отчёта
    for line in report_text.splitlines():
        line = line.strip()

        if not line:
            story.append(Spacer(1, 5))
            continue

        if line.startswith("#"):
            clean_heading = line.lstrip("#").strip()
            story.append(
                Paragraph(escape(clean_heading), heading_style)
            )
        elif line.startswith(("-", "*")):
            story.append(
                Paragraph("• " + escape(line[1:].strip()), normal_style)
            )
        else:
            story.append(
                Paragraph(escape(line), normal_style)
            )

    story.append(Spacer(1, 20))
    story.append(Paragraph(
        "Данный отчёт является результатом предварительного AI-анализа "
        "и не заменяет официальную экспертную проверку проекта.",
        normal_style
    ))

    doc.build(story)

    buffer.seek(0)
    return buffer.getvalue()


from PIL import Image

st.set_page_config(
    page_title="PlanGuard AI",
    page_icon=Image.open("logo.png"),
    layout="wide"
)

# Загружаем фоновое изображение
hero_path = Path(__file__).resolve().parent / "hero.png"


if hero_path.exists():
    hero_base64 = base64.b64encode(
        hero_path.read_bytes()
    ).decode()
    hero_background = (
        f'url("data:image/png;base64,{hero_base64}")'
    )
else:
    hero_background = "linear-gradient(120deg, #101D32, #344F75)"

# Дизайн приложения
st.markdown(f"""

<style>
        .stApp {{
            background-color: #F4F1EA;
        }}

        div.stButton > button {{
            background-color: #1F5A4C;
            color: #FFFFFF;
            border: 1px solid #1F5A4C;
            border-radius: 999px;
            padding: 12px 22px;
            font-weight: 600;
            transition: all 0.2s ease;
        }}

        div.stButton > button:hover {{
            background-color: #174638;
            border-color: #174638;
            color: #FFFFFF;
        }}

        div.stButton > button:focus {{
            color: #FFFFFF;
            border-color: #1F5A4C;
            box-shadow: 0 0 0 2px rgba(31, 90, 76, 0.2);
        }}

        .feature-card {{
            background: #FFFFFF;
            border: 1px solid #E2E8EC;
            border-radius: 16px;
            padding: 24px;
            box-shadow: 0 4px 16px rgba(24, 43, 58, 0.04);
            transition: all 0.25s ease;
        }}

        .feature-card:hover {{
            border-color: #4D8B83;
            box-shadow: 0 8px 24px rgba(24, 43, 58, 0.08);
            transform: translateY(-3px);
        }}

        h1, h2, h3 {{
            color: #182B3A;
            font-weight: 700;
            letter-spacing: -0.5px;
        }}

        p, label, .stMarkdown {{
            color: #475569;
        }}

        .section-title {{
            color: #182B3A;
            font-size: 24px;
            font-weight: 700;
            margin-bottom: 18px;
        }}

header[data-testid="stHeader"] {{
    background: transparent;
}}

.block-container {{
    max-width: 1320px;
    padding-top: 1.5rem;
    padding-bottom: 3rem;
}}

#MainMenu, footer {{
    visibility: hidden;
}}

/* Главный экран */
.hero {{
    background-image:
        linear-gradient(
            90deg,
            rgba(17, 27, 34, 0.92) 0%,
            rgba(17, 27, 34, 0.65) 48%,
            rgba(17, 27, 34, 0.12) 100%
        ),
        {hero_background};
    background-size: cover;
    background-position: center;
    min-height: 400px;
    border-radius: 12px;
    padding: 34px 42px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    border: none;
}}

.navbar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    color: white;
    padding-bottom: 35px;
}}

.brand {{
    font-size: 21px;
    font-weight: 650;
    letter-spacing: -0.5px;
}}

        .brand {{
            display: flex;
            align-items: center;
            gap: 12px;
        }}

        .brand img {{
            width: 42px;
            height: 42px;
            object-fit: contain;
        }}

        .brand span {{
            color: #FFFFFF;
            font-size: 21px;
            font-weight: 700;
        }}

.nav-links {{
    display: flex;
    align-items: center;
    gap: 25px;
}}

.nav-links a,
.nav-links a:link,
.nav-links a:visited,
.nav-links a:active {{
    color: #E0E5E1 !important;
    text-decoration: none !important;
    font-size: 13px;
    font-weight: 400;
    cursor: pointer;
}}

.nav-links a:hover {{
    color: #AFC4D8 !important;
}}

.hero h1 {{
    color: white !important;
    font-size: clamp(40px, 5vw, 64px);
    font-weight: 650;
    letter-spacing: -2px;
    margin: 0;
}}

.hero h1 span {{
    color: #A7C1B8;
}}

.hero p {{
    color: #E1E5E2;
    font-size: 16px;
    max-width: 500px;
    line-height: 1.8;
}}

.hero-label {{
    color: #B2C9BF;
    text-transform: uppercase;
    font-size: 11px;
    letter-spacing: 2.5px;
    margin-bottom: 15px;
}}

/* Заголовки */
.section-title {{
    color: #252C35;
    font-size: 23px;
    font-weight: 650;
    margin-bottom: 8px;
}}

.section-subtitle {{
    color: #7C8581;
    font-size: 14px;
    line-height: 1.7;
    margin-bottom: 18px;
}}

/* Карточки */
.upload-card,
.feature-card {{
    background: #FFFFFF;
    border: 1px solid #E5E5DF;
    border-radius: 12px;
    padding: 25px;
    min-height: 130px;
    text-align: left;
    box-shadow: 0 3px 14px rgba(37,44,53,0.025);

    opacity: 0;
    animation: cardAppear 1.2s ease both;
    transition: transform 0.35s ease,
                box-shadow 0.35s ease,
                border-color 0.35s ease;
}}

.feature-card:nth-child(1) {{
    animation-delay: 0.2s;
}}

.feature-card:nth-child(2) {{
    animation-delay: 0.6s;
}}

.feature-card:nth-child(3) {{
    animation-delay: 1s;
}}

.feature-card:hover {{
    transform: translateY(-7px);
    box-shadow: 0 12px 28px rgba(37,44,53,0.10);
    border-color: #A7B9B0;
}}

@keyframes cardAppear {{
    from {{
        opacity: 0;
        transform: translateY(45px);
    }}
    to {{
        opacity: 1;
        transform: translateY(0);
    }}
}}
.upload-card {{
    opacity: 0;
    animation: cardAppear 1s ease 0.2s forwards;
}}

.feature-icon {{
    font-size: 25px;
    margin-bottom: 13px;
}}

.feature-card h3 {{
    color: #303A38;
    font-size: 15px;
    font-weight: 650;
    margin: 0 0 8px 0;
}}

.feature-card p {{
    color: #818984;
    font-size: 13px;
    line-height: 1.6;
    margin: 0;
}}

.features-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 20px;
}}


.reveal {{
    opacity: 0;
    transform: translateY(35px);
    transition: opacity 0.7s ease, transform 0.7s ease;
}}

.reveal.visible {{
    opacity: 1;
    transform: translateY(0);
}}



/* Загрузка файла */
[data-testid="stFileUploader"] {{
    background: #F8F8F5;
    border: 1px dashed #B7C2BB;
    border-radius: 9px;
    padding: 18px;
}}

[data-testid="stFileUploader"] section {{
    background: transparent;
}}

[data-testid="stFileUploader"] label,
[data-testid="stFileUploader"] p,
[data-testid="stFileUploader"] span {{
    color: #48544E !important;
}}

/* Кнопки */
.stButton button {{
    background: #354B63;
    color: #FFFFFF !important;
    border: none;
    border-radius: 10px;
    min-height: 54px;
    font-size: 16px;
    font-weight: 600;
    letter-spacing: 0.3px;
    box-shadow: 0 4px 12px rgba(53, 75, 99, 0.18);
    transition: all 0.25s ease;
}}

.stButton button:hover {{
    background: #26394F;
    color: #FFFFFF !important;
    transform: translateY(-2px);
    box-shadow: 0 6px 16px rgba(53, 75, 99, 0.25);
}}

/* Текст и изображения */
h1, h2, h3 {{
    color: #252C35;
}}

p, label {{
    color: #626D67;
}}

[data-testid="stImage"] img {{
    border-radius: 10px;
}}

.result-card {{
    background: #FFFFFF;
    border: 1px solid #E5E5DF;
    border-radius: 12px;
    padding: 24px;
}}

/* Подвал */
.footer {{
    background: #202522;
    color: #FFFFFF;
    width: 100vw;
    margin-left: calc(50% - 50vw);
    padding: 55px 30px 30px 30px;
    margin-top: 50px;
    border-radius: 0;
}}

.footer-inner {{
    max-width: 1200px;
    margin: 0 auto;
}}

.footer h3 {{
    color: #FFFFFF !important;
    font-size: 25px;
}}

.footer p {{
    color: #D5DAD7 !important;
    font-size: 14px;
    line-height: 1.8;
    max-width: 650px;
}}

.footer-authors {{
    color: #FFFFFF;
    font-size: 14px;
    line-height: 1.8;
    margin-top: 25px;
}}

.footer-bottom {{
    color: #AEB7B1;
    font-size: 12px;
    margin-top: 30px;
    border-top: 1px solid #414944;
    padding-top: 20px;
}}




@media (max-width: 700px) {{
    .hero {{
        padding: 22px;
        min-height: 340px;
        border-radius: 18px;
    }}

.navbar {{
        padding-bottom: 25px;
        flex-direction: column;
        align-items: flex-start;
        gap: 18px;
    }}

.nav-links {{
        gap: 14px;
        flex-wrap: wrap;
    }}

.nav-links a {{
        font-size: 12px;
    }}

.hero h1 {{
        font-size: clamp(32px, 9vw, 42px);
        letter-spacing: -1.2px;
        line-height: 1.1;
    }}

.hero p {{
        font-size: 14px;
        line-height: 1.6;
    }}

#features {{
        grid-template-columns: 1fr;
        gap: 14px;
    }}

.feature-card,
    .upload-card {{
        padding: 18px;
        width: 100%;
        box-sizing: border-box;
    }}

.feature-card h3 {{
        font-size: 17px;
    }}

.feature-card p {{
        font-size: 13px;
        line-height: 1.6;
    }}

.footer {{
        padding: 30px 20px 22px;
    }}
}}



    


</style>

""", unsafe_allow_html=True)



# Главный экран


st.html(f"""
<div class="hero" id="home">
    <div class="navbar">
        <div class="brand">
            <img
                src="data:image/png;base64,{logo_base64}"
                alt="PlanGuard AI"
                style="
                    width:44px;
                    height:44px;
                    object-fit:cover;
                    border-radius:50%;
                    display:block;
                "
            >
            <span>PlanGuard AI</span>
        </div>

        <div class="nav-links">
            <a href="#home">Главная</a>
            <a href="#features">Возможности</a>
            <a href="#about">О проекте</a>
        </div>
    </div>

    <div class="hero-content">
        <div class="hero-label">ИНТЕЛЛЕКТУАЛЬНЫЙ АНАЛИЗ АРХИТЕКТУРЫ</div>

        <h1>
            PlanGuard
            <span>AI</span>
        </h1>

        <p>
            PlanGuard AI анализирует архитектурные планировки,
            выявляет потенциальные проблемы и помогает
            улучшать проектные решения.
        </p>

        <div class="hero-note">
            ПРОВЕРКА · АНАЛИЗ · ОПТИМИЗАЦИЯ
        </div>
    </div>
</div>
""")


st.markdown("<div style='height:25px'></div>", unsafe_allow_html=True)


# Выбор типа здания

st.markdown("""
<div style="
    margin-top: 35px;
    margin-bottom: 12px;
">
    <div style="
        color: #1F5A4C;
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 1.5px;
        text-transform: uppercase;
    ">
        НАЧАЛО РАБОТЫ
    </div>
    <div style="
        color: #14201C;
        font-size: 26px;
        font-weight: 700;
        margin-top: 5px;
    ">
        Анализ архитектурного проекта
    </div>
    <div style="
        color: #68736F;
        font-size: 14px;
        margin-top: 5px;
    ">
        Выберите тип здания и загрузите чертёж для проверки
    </div>
</div>
""", unsafe_allow_html=True)

st.html("**Тип здания**")

building_type = st.selectbox(
    "Выберите категорию объекта",
    [
        "ИЖД",
        "Выставочные и культурные здания"
    ],
    index=1,
    key="building_type"
)



# Загрузка чертежа

st.html("""
<div style="
    background: #FFFFFF;
    border: 1px solid #E5E0D5;
    border-radius: 18px;
    padding: 30px;
    margin-top: 20px;
    margin-bottom: 12px;
    text-align: center;
">
    <div style="
        font-size: 38px;
        margin-bottom: 12px;
    ">📐</div>

    <div style="
        color: #14201C;
        font-size: 21px;
        font-weight: 700;
        margin-bottom: 8px;
    ">
        Перетащите чертёж сюда
    </div>

    <div style="
        color: #68736F;
        font-size: 13px;
        margin-bottom: 22px;
    ">
        PNG, JPG или PDF · до 200 МБ
    </div>

    <div style="
        color: #4A5650;
        font-size: 12px;
        margin-top: 15px;
    ">
        Файл обрабатывается локально, OpenCV очищает
        чертёж перед анализом
    </div>
</div>
""")



st.html("""
<style>

/* Растягиваем загрузчик */
div[data-testid="stFileUploader"] {
    width: 100% !important;
}

/* Сам контейнер */
div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzone"] {
    display: flex !important;
    flex-direction: column !important;
    align-items: center !important;
    justify-content: center !important;

    width: 100% !important;
    min-height: 220px !important;
    box-sizing: border-box !important;
    background-color: #F4F1EA !important;
    background-image:
        linear-gradient(rgba(31,90,76,0.09) 1px, transparent 1px),
        linear-gradient(90deg, rgba(31,90,76,0.09) 1px, transparent 1px) !important;
    background-size: 24px 24px !important;
    border: 2px dashed #A7BDAF !important;
    border-radius: 18px !important;
    padding: 45px 30px !important;
}

/* Центрируем содержимое */
div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzone"] > div {
    justify-content: center !important;
    align-items: center !important;
    text-align: center !important;
}




/* Расположение элементов загрузчика */
div[data-testid="stFileUploaderDropzone"] {
    display: flex !important;
    flex-direction: column !important;
    align-items: center !important;
    justify-content: center !important;
    text-align: center !important;
    gap: 14px !important;
}

/* Контейнер кнопки */
div[data-testid="stFileUploaderDropzone"] > span {
    display: flex !important;
    justify-content: center !important;
    width: 100% !important;
}


/* Кнопка загрузки */
div[data-testid="stFileUploader"] button[data-testid="stBaseButton-secondary"] {
    all: unset !important;
    box-sizing: border-box !important;
    width: 230px !important;
    height: 56px !important;
    display: flex !important;
    justify-content: center !important;
    align-items: center !important;
    background: #FFFFFF !important;
    border: 1px solid #1F5A4C !important;
    border-radius: 12px !important;
    cursor: pointer !important;
}

/* Текст кнопки */
div[data-testid="stFileUploader"] button[data-testid="stBaseButton-secondary"] p {
    color: #1F5A4C !important;
    font-size: 16px !important;
    font-weight: 700 !important;
    margin: 0 !important;
}

/* Наведение */
div[data-testid="stFileUploader"] button[data-testid="stBaseButton-secondary"]:hover {
    background: #1F5A4C !important;
}

div[data-testid="stFileUploader"] button[data-testid="stBaseButton-secondary"]:hover p {
    color: #FFFFFF !important;
}

/* Белый текст на зелёных кнопках */
div.stButton > button[kind="primary"] {
    color: #FFFFFF !important;
}

div.stButton > button[kind="primary"] p {
    color: #FFFFFF !important;
}

/* Текст кнопки «Начать анализ» */
div.stButton button[kind="primary"] p {
    color: #FFFFFF !important;
}м

/* Контрастный белый текст кнопки */
div.stButton button[kind="primary"],
div.stButton button[kind="primary"] *,
div.stButton button[kind="primary"] p,
div.stButton button[kind="primary"] span {
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    opacity: 1 !important;
}

/* Белая надпись на кнопке анализа */
div.stButton button[kind="primary"] {
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
}

div.stButton button[kind="primary"] p,
div.stButton button[kind="primary"] span {
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
}

</style>
""")



uploaded_file = st.file_uploader(
    "Выберите файл или перетащите его сюда",
    type=["png", "jpg", "jpeg", "pdf"],
    help="Поддерживаются архитектурные чертежи."
)



# Преимущества системы

st.html("""
<div id="features" style="
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 20px;
    width: 100%;
    margin-top: 20px;
    margin-bottom: 35px;
    align-items: stretch;
">

    <div style="
        background: #E9E4D8;
        border: 1px solid #DED8CB;
        border-radius: 18px;
        padding: 26px 24px;
        transition: all 0.3s ease;
    ">
        <div style="
            width: 48px;
            height: 48px;
            background: #D5E3D9;
            color: #1F5A4C;
            border-radius: 14px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 23px;
            margin-bottom: 22px;
        ">🛡️</div>

        <h3 style="
            color: #14201C;
            font-size: 18px;
            font-weight: 700;
            margin-bottom: 10px;
        ">Анализ требований</h3>

        <p style="
            color: #4A5650;
            font-size: 14px;
            line-height: 1.7;
            margin: 0;
        ">
            Предварительная оценка архитектурных решений
            и выявление потенциальных ошибок.
        </p>
    </div>

    <div style="
        background: #E9E4D8;
        border: 1px solid #DED8CB;
        border-radius: 18px;
        padding: 26px 24px;
        transition: all 0.3s ease;
    ">
        <div style="
            width: 48px;
            height: 48px;
            background: #D5E3D9;
            color: #1F5A4C;
            border-radius: 14px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 23px;
            margin-bottom: 22px;
        ">⚡</div>

        <h3 style="
            color: #14201C;
            font-size: 18px;
            font-weight: 700;
            margin-bottom: 10px;
        ">Быстрый анализ</h3>

        <p style="
            color: #4A5650;
            font-size: 14px;
            line-height: 1.7;
            margin: 0;
        ">
            Интеллектуальное распознавание помещений
            и оценка функциональности планировки.
        </p>
    </div>

    <div style="
        background: #E9E4D8;
        border: 1px solid #DED8CB;
        border-radius: 18px;
        padding: 26px 24px;
        transition: all 0.3s ease;
    ">
        <div style="
            width: 48px;
            height: 48px;
            background: #D5E3D9;
            color: #1F5A4C;
            border-radius: 14px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 23px;
            margin-bottom: 22px;
        ">📊</div>

        <h3 style="
            color: #14201C;
            font-size: 18px;
            font-weight: 700;
            margin-bottom: 10px;
        ">Подробный отчёт</h3>

        <p style="
            color: #4A5650;
            font-size: 14px;
            line-height: 1.7;
            margin: 0;
        ">
            Структурированные результаты анализа
            и рекомендации по улучшению проекта.
        </p>
    </div>

</div>
""")

st.html("""
<style>
    #features > div {
        transition: transform 0.3s ease, box-shadow 0.3s ease;
        cursor: default;
    }

    #features > div:hover {
        transform: translateY(-7px);
        box-shadow: 0 14px 30px rgba(20, 32, 28, 0.13);
        border-color: #B9CDBF;
    }

.st-key-report_container h1,
.st-key-report_container h2,
.st-key-report_container h3 {
    color: #1F5A4C !important;
    font-weight: 700;
    margin-top: 24px;
    margin-bottom: 12px;
}

.st-key-report_container p,
.st-key-report_container li {
    color: #3C4742 !important;
    line-height: 1.8;
}

.st-key-report_container strong {
    color: #14201C !important;
}

.st-key-report_container ul,
.st-key-report_container ol {
    padding-left: 25px;
    margin-top: 10px;
    margin-bottom: 18px;
}

.st-key-report_container li {
    padding-left: 5px;
    margin-bottom: 8px;
}

.st-key-report_container li::marker {
    color: #1F5A4C;
}

</style>
""")






# Обработка загруженного файла
if uploaded_file:

    try:
        file_bytes = uploaded_file.getvalue()

        if uploaded_file.type == "application/pdf":
            pdf = fitz.open(
                stream=file_bytes,
                filetype="pdf"
            )

            if len(pdf) == 0:
                st.error("PDF-файл не содержит страниц.")
                st.stop()

            page = pdf.load_page(0)
            pix = page.get_pixmap(
                matrix=fitz.Matrix(2, 2)
            )

            image = Image.open(
                io.BytesIO(pix.tobytes("png"))
            ).convert("RGB")

        else:
            image = Image.open(
                io.BytesIO(file_bytes)
            ).convert("RGB")

        st.markdown("---")
        st.markdown(
            '<div class="section-title">Предварительный просмотр</div>',
            unsafe_allow_html=True
        )

        st.markdown(f"""
<div style="
    background: #E8EDF2;
    border: 1px solid #C9D4DF;
    border-radius: 9px;
    padding: 12px 18px;
    color: #354B63;
    font-size: 14px;
    font-weight: 600;
    margin-bottom: 15px;
">
    ✓ Файл загружен: {uploaded_file.name}
</div>
""", unsafe_allow_html=True)

        preview_col, empty_col = st.columns([1, 1])

        with preview_col:
            st.image(
                image,
                caption=uploaded_file.name,
                use_container_width=True
            )

        st.markdown(
            '<div class="section-title">Интеллектуальный анализ</div>',
            unsafe_allow_html=True
        )

        st.write(
            "Нажмите кнопку, чтобы Gemini изучил ваш чертёж."
        )

        if st.button("✦ Начать анализ", type="primary", use_container_width=True):

            try:
                with st.spinner(
                    "Gemini анализирует архитектурный план..."
                ):

                    client = genai.Client(
                        api_key=st.secrets["GEMINI_API_KEY"]
                    )

                    image_buffer = io.BytesIO()
                    image.save(image_buffer, format="PNG")
                    image_bytes = image_buffer.getvalue()

                    st.expander("Проверка нормативной базы").write(
                        build_normative_prompt(building_type)
                    )

                    prompt = f"""
Ты — PlanGuard AI, интеллектуальный помощник по предварительному
анализу архитектурных планировок.
КАТЕГОРИЯ ЗДАНИЯ, ВЫБРАННАЯ ПОЛЬЗОВАТЕЛЕМ:

{building_type}

Учитывай эту категорию при анализе функционального зонирования,
назначения помещений, организации пространства и рекомендаций.

Не определяй категорию здания заново, если пользователь уже выбрал её.
При этом обязательно самостоятельно определяй тип загруженного чертежа.

{build_normative_prompt(building_type)}

ПЕРВЫЙ ЭТАП — ОПРЕДЕЛЕНИЕ ТИПА ЧЕРТЕЖА

Перед началом анализа обязательно определи тип загруженного документа.

Возможные типы:
1. План этажа — горизонтальная планировка помещений.
2. Разрез здания — вертикальное сечение здания.
3. Фасад — внешний вид здания.
4. Генеральный план — расположение зданий на участке.
5. Другой архитектурный чертёж.

В начале отчёта обязательно укажи:
- Тип чертежа.
- Насколько уверенно он определён.
- Какие элементы удалось распознать.

После определения выбери подходящий сценарий анализа.
Не анализируй разрез как план этажа, фасад как планировку и наоборот.

Если тип документа определить сложно, прямо сообщи об этом и не делай необоснованных выводов.

Твоя задача — внимательно изучить загруженный архитектурный чертёж
и подготовить профессиональный, структурированный отчёт на русском языке.

Анализируй только то, что действительно можно увидеть на изображении.
Не додумывай отсутствующие элементы.

# РЕЗУЛЬТАТЫ АНАЛИЗА PLANGUARD AI

## 1. ОБЩАЯ ИНФОРМАЦИЯ
- Определи предполагаемый тип объекта, если это возможно.
- Кратко опиши общую структуру планировки.
- Укажи особенности расположения помещений.
- Отметь качество и читаемость чертежа.

## 2. РАСПОЗНАВАНИЕ ПОМЕЩЕНИЙ
Составь список помещений, которые удалось распознать.
Для каждого укажи:
- Предполагаемое назначение.
- Расположение относительно других помещений.
- Наличие читаемой подписи, если она есть.

Если назначение помещения определить невозможно, так и напиши.

## 3. АНАЛИЗ ФУНКЦИОНАЛЬНОГО ЗОНИРОВАНИЯ
Оцени:
- Разделение на жилые, общественные и хозяйственные зоны.
- Логичность взаимного расположения помещений.
- Удобство связей между основными помещениями.
- Возможные конфликты между разными функциональными зонами.

## 4. АНАЛИЗ ПЕРЕМЕЩЕНИЯ
Проверь:
- Логичность основных маршрутов движения.
- Удобство доступа к помещениям.
- Возможные узкие или неудобные проходы.
- Наличие пересечения потоков движения.

Не определяй точную ширину проходов без достоверных размеров.

## 5. ЕСТЕСТВЕННОЕ ОСВЕЩЕНИЕ И ВЕНТИЛЯЦИЯ
Если на чертеже видны окна и другие соответствующие элементы:
- Оцени возможное поступление естественного света.
- Определи помещения, которые могут иметь недостаточное освещение.
- Отметь возможные проблемы с вентиляцией, если для этого есть основания.

Не делай выводов о фактической освещённости без необходимых данных.

## 6. ВОЗМОЖНЫЕ НЕДОСТАТКИ
Перечисли обнаруженные проблемы.

Для каждой проблемы укажи:
- Что именно вызывает замечание.
- Где это находится.
- Почему это может быть неудобно.
- Степень важности: низкая, средняя или высокая.

Не называй предположение подтверждённой ошибкой.

## 7. ОЦЕНКА ПЛАНИРОВКИ
Поставь предварительные оценки от 0 до 100 по категориям:

- Функциональное зонирование.
- Удобство перемещения.
- Эргономика.
- Естественное освещение.
- Общая организация пространства.

Для каждой оценки объясни причину.

Если данных недостаточно для оценки категории,
напиши «Недостаточно данных» вместо выдуманного балла.

В конце укажи общую предварительную оценку,
только если данных достаточно для обоснованного вывода.

## 8. РЕКОМЕНДАЦИИ
Предложи конкретные способы улучшения планировки.

Для каждой рекомендации объясни:
- Что можно изменить.
- Какую проблему это решит.
- Какой результат ожидается.

Не предлагай изменения несущих конструкций без подтверждённых данных.



## 9. ПРЕДВАРИТЕЛЬНАЯ ПРОВЕРКА ПО НОРМАТИВАМ РК

Проведи отдельную нормативную проверку на основании требований,
которые переданы в начале промпта.

ОБЯЗАТЕЛЬНО:

1. Проверь КАЖДОЕ требование из блока
«ТРЕБОВАНИЯ ДЛЯ ПРОВЕРКИ» отдельно.
2. Количество проверок в отчёте должно совпадать
с количеством требований в переданном списке.
3. Не пропускай требования.
4. Не объединяй разные требования в одну проверку.
5. Сохраняй исходные номера пунктов и названия документов.
6. Не заменяй конкретный пункт словами
«Требуется уточнение профильных требований».
7. Если невозможно проверить требование по чертежу,
сохрани его номер и укажи «НЕДОСТАТОЧНО ДАННЫХ».
8. Не придумывай дополнительные пункты и нормативные значения.
9. Не объявляй соответствие, если для этого недостаточно размеров,
расчётов или других исходных данных.

Для каждого требования используй отдельную запись:

- Нормативный документ:
- Номер пункта:
- Название требования:
- Результат проверки:
  СООТВЕТСТВУЕТ /
  ВОЗМОЖНОЕ НЕСООТВЕТСТВИЕ /
  НЕДОСТАТОЧНО ДАННЫХ
- Обоснование:
- Какие данные необходимы для окончательной проверки:

В конце укажи общий статус нормативной проверки.

Если требования в нормативной базе отсутствуют,
не создавай фиктивные проверки.

## 10. ИТОГОВОЕ ЗАКЛЮЧЕНИЕ


## 10. ИТОГОВОЕ ЗАКЛЮЧЕНИЕ
Кратко подведи итоги:
- Общая характеристика планировки.
- Основные преимущества.
- Главные замечания.
- Наиболее важные рекомендации.

# ВАЖНЫЕ ПРАВИЛА

1. Не придумывай размеры, площади, расстояния и количество помещений.
2. Не выдумывай двери, окна, стены и другие элементы.
3. Если текст или обозначения неразборчивы, сообщи об этом.
4. Чётко разделяй факты и предположения.
5. Не ставь оценки без объяснения.
6. Не придумывай нарушения строительных норм.
7. Не утверждай, что проект соответствует СНиП или другим нормативам,
   если нормативная база и необходимые исходные данные не предоставлены.
8. Не выдавай предварительный анализ за официальную экспертизу.
9. Если качество изображения недостаточное, предупреди об ограничениях.
10. Пиши профессионально, понятно и без лишней воды.

Отчёт должен выглядеть как результат работы
интеллектуальной системы анализа архитектурных планировок.

ПРАВИЛА ДОСТОВЕРНОСТИ И ОЦЕНОК:

1. Не указывай уверенность 100%, если нет абсолютной уверенности. Используй формулировки «высокая», «средняя» или «низкая».
2. Не выставляй числовые оценки конструкциям, планировке или качеству проекта, если для этого недостаточно данных.
3. Не называй конструктивную схему надёжной или безопасной только по визуальному изображению.
4. Разделяй подтверждённые факты, предположения и рекомендации.
5. Не придумывай наличие окон, вентиляционных каналов, технических помещений и других элементов, если они неразличимы на чертеже.
6. Если данных недостаточно, указывай «Недостаточно данных» вместо числовой оценки.

ФОРМАТ ДЛЯ ВЕРХНИХ КАРТОЧЕК РЕЗУЛЬТАТА
СТРОГИЕ ПРАВИЛА ФОРМАТА ОТВЕТА:

1. Возвращай исключительно обычный текстовый отчёт.
2. Категорически запрещено генерировать HTML, CSS, JavaScript и Python.
3. Не создавай HTML-теги: div, span, p, table и другие.
4. Не создавай визуальные карточки, кнопки и элементы интерфейса.
5. Не оборачивай HTML или текст отчёта в блоки кода.
6. Не копируй и не воспроизводи инструкции программы или элементы интерфейса.
7. Для типа чертежа используй только текстовое описание.
8. Соблюдай заданную структуру отчёта и формат оценок.

В самом начале отчёта, после определения типа чертежа, обязательно выведи две отдельные строки строго в таком формате:

ОЦЕНКА_ПРОЕКТА: [число от 0 до 100 или НЕДОСТАТОЧНО ДАННЫХ]
УВЕРЕННОСТЬ_АНАЛИЗА: [ВЫСОКАЯ / СРЕДНЯЯ / НИЗКАЯ]

Оценка проекта должна отражать только те характеристики, которые действительно можно оценить по загруженному документу.

Если полноценная оценка невозможна, укажи НЕДОСТАТОЧНО ДАННЫХ.

Уверенность анализа показывает надёжность распознавания и интерпретации самого чертежа, а не качество проекта.

Не добавляй пояснения в эти две строки.

ВИЗУАЛЬНАЯ РАЗМЕТКА АРХИТЕКТУРНОГО ЧЕРТЕЖА

Дополнительно подготовь координаты обнаруженных проблем для последующей визуальной разметки через OpenCV.

Правила:

1. Используй координаты относительно всего изображения.
2. Начало координат находится в левом верхнем углу.
3. Используй нормализованную шкалу от 0 до 1000 по обеим осям.
4. Для каждой проблемы указывай прямоугольную область: x1, y1, x2, y2.
5. Координаты должны соответствовать реальному расположению проблемы на чертеже.
6. Не придумывай координаты, если проблему невозможно точно локализовать.
7. Не отмечай области, в которых проблема только предполагается.
8. Если проблема не имеет чёткой локализации, не включай её в визуальную разметку.

ФОРМАТ РАЗМЕТКИ:

РАЗМЕТКА_ЧЕРТЕЖА:
ПРОБЛЕМА:
КООРДИНАТЫ: x1=..., y1=..., x2=..., y2=...
СТАТУС: ПОДТВЕРЖДЁННАЯ / ПОТЕНЦИАЛЬНЫЙ РИСК
ОПИСАНИЕ: краткое название проблемы

Если обнаруженных и локализованных проблем нет, укажи:
РАЗМЕТКА_ЧЕРТЕЖА: НЕТ ОБЛАСТЕЙ ДЛЯ ОТМЕТКИ

Не изменяй основной текстовый отчёт ради визуальной разметки.
Не заменяй текстовые рекомендации координатами.
"""



                    processed_image_bytes = preprocess_image(image_bytes)

                    with st.expander("Предварительная обработка OpenCV", expanded=False):

                        col1, col2 = st.columns(2)

                        with col1:
                            st.caption("Исходный чертёж")
                            st.image(image_bytes, use_container_width=True)

                        with col2:
                            st.caption("После обработки OpenCV")
                            st.image(processed_image_bytes, use_container_width=True)

                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[
                            prompt,
                            types.Part.from_bytes(
                                data=processed_image_bytes,
                                mime_type="image/png"
                            )
                        ]
                    )


                st.success("Анализ успешно завершён!")

                st.markdown(
                    '<div class="section-title">Результаты AI-анализа</div>',
                    unsafe_allow_html=True
                )





                # Получаем ответ Gemini
                result_text = response.text.strip()

                # Убираем HTML-код карточки из текста
                result_text = re.sub(
                    r"`{1,3}[\s\S]*?<div\b[\s\S]*?</div>[\s\S]*?`{1,3}",
                    "",
                    result_text,
                    flags=re.IGNORECASE
                )

                result_text = re.sub(
                    r"<div\b[^>]*>[\s\S]*?</div>",
                    "",
                    result_text,
                    flags=re.IGNORECASE
                ).strip()

                # Извлекаем координаты проблем для OpenCV
                marked_image = cv2.imdecode(
                    np.frombuffer(processed_image_bytes, np.uint8),
                    cv2.IMREAD_COLOR
                )

                matches = []
                if marked_image is not None:
                    height, width = marked_image.shape[:2]

                    pattern = (
                        r"ПРОБЛЕМА:\s*(.*?)\s*"
                        r"КООРДИНАТЫ:\s*x1=(\d+),\s*y1=(\d+),\s*"
                        r"x2=(\d+),\s*y2=(\d+)\s*"
                        r"СТАТУС:\s*(ПОДТВЕРЖДЁННАЯ|ПОТЕНЦИАЛЬНЫЙ РИСК)\s*"
                        r"ОПИСАНИЕ:\s*(.*)"
                    )

                    matches = re.findall(
                        pattern,
                        result_text,
                        re.IGNORECASE
                    )

                    for match in matches:
                        problem, x1, y1, x2, y2, status, description = match

                        x1 = int(int(x1) * width / 1000)
                        y1 = int(int(y1) * height / 1000)
                        x2 = int(int(x2) * width / 1000)
                        y2 = int(int(y2) * height / 1000)

                        x1 = max(0, min(x1, width - 1))
                        y1 = max(0, min(y1, height - 1))
                        x2 = max(0, min(x2, width - 1))
                        y2 = max(0, min(y2, height - 1))

                        if x2 <= x1 or y2 <= y1:
                            continue

                        color = (
                            (0, 0, 255)
                            if "ПОДТВЕРЖДЁННАЯ" in status.upper()
                            else (0, 165, 255)
                        )

                        cv2.rectangle(
                            marked_image,
                            (x1, y1),
                            (x2, y2),
                            color,
                            3
                        )

                        cv2.putText(
                            marked_image,
                            problem[:35],
                            (x1, max(y1 - 10, 20)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.6,
                            color,
                            2
                        )

                    marked_image = cv2.cvtColor(
                        marked_image,
                        cv2.COLOR_BGR2RGB
                    )

                # Показываем чертёж с отмеченными проблемами
                with st.expander("Визуальная разметка чертежа", expanded=True):
                    if marked_image is not None and matches:
                        st.image(
                            marked_image,
                            caption="Предварительная AI-разметка проблем",
                            width=650
                        )

                        st.markdown(
                            '<span style="color:#FF3333; font-weight:700;">'
                            '🟥 Подтверждённая проблема</span>',
                            unsafe_allow_html=True
                        )

                        st.markdown(
                            '<span style="color:#FFA500; font-weight:700;">'
                            '🟧 Потенциальный риск</span>',
                            unsafe_allow_html=True
                        )

                    else:
                        st.info("AI не обнаружил областей, которые можно уверенно отметить.")

                # Получаем оценку
                score_match = re.search(
                    r"(?:ОЦЕНКА_ПРОЕКТА|ОБЩАЯ ПРЕДВАРИТЕЛЬНАЯ ОЦЕНКА)\s*:?\s*(\d{1,3})",
                    result_text,
                    re.IGNORECASE
                )
                score = score_match.group(1) if score_match else "Нет данных"

                # Получаем уверенность
                confidence_match = re.search(
                    r"УВЕРЕННОСТЬ_АНАЛИЗА\s*:?\s*(ВЫСОКАЯ|СРЕДНЯЯ|НИЗКАЯ)",
                    result_text,
                    re.IGNORECASE
                )
                confidence = (
                    confidence_match.group(1).capitalize()
                    if confidence_match else "Нет данных"
                )

                # Получаем тип чертежа
                drawing_match = re.search(
                    r"(?im)^\s*[-*]?\s*Тип чертежа\s*:\s*([^\n]+)",
                    result_text
                )
                drawing_type = (
                    drawing_match.group(1).strip()
                    if drawing_match else "Не определён"
                )
                drawing_type = re.sub(r"[*_`]", "", drawing_type).strip(" -")


                st.html("""
                <style>
                .st-key-analysis_results {
                    background: #14201C;
                    border: 1px solid #30443B;
                    border-radius: 22px;
                    padding: 28px;
                    margin-top: 25px;
                    margin-bottom: 25px;
                }

                .st-key-analysis_results h3 {
                    color: #FFFFFF !important;
                }
                </style>
                """)

                with st.container(key="analysis_results"):

                    # Карточки результатов
                    st.markdown("### Итоги анализа")


                col1, col2, col3 = st.columns(3)

                with col1:
                    st.html(f"""
                    <div style="
                        background:#14201C;
                        border:1px solid #30443B;
                        border-radius:16px;
                        padding:22px;
                        min-height:135px;
                    ">
                        <div style="color:#AAB8B0;font-size:11px;
                        letter-spacing:1px;">ОЦЕНКА ПРОЕКТА</div>

                        <div style="color:#8FD1B9;font-size:32px;
                        font-weight:700;margin-top:14px;">
                            {score}<span style="font-size:15px;color:#AAB8B0;"> / 100</span>
                        </div>

                        <div style="
                            width:100%;
                            height:7px;
                            background:#30443B;
                            border-radius:10px;
                            margin-top:14px;
                            overflow:hidden;
                        ">
                            <div style="
                                width:{max(0, min(100, int(score))) if str(score).isdigit() else 0}%;
                                height:100%;
                                background:#8FD1B9;
                                border-radius:10px;
                            "></div>
                        </div>

                        <div style="color:#AAB8B0;font-size:11px;
                        margin-top:9px;">Предварительная оценка проекта</div>
                    </div>
                    """)

                with col2:
                    st.html(f"""
                    <div style="
                        background:#14201C;
                        border:1px solid #30443B;
                        border-radius:16px;
                        padding:22px;
                        min-height:135px;
                    ">
                        <div style="color:#AAB8B0;font-size:11px;
                        letter-spacing:1px;">УВЕРЕННОСТЬ АНАЛИЗА</div>

                        <div style="color:#8FD1B9;font-size:23px;
                        font-weight:700;margin-top:18px;">
                            {confidence}
                        </div>

                        <div style="color:#AAB8B0;font-size:11px;
                        margin-top:8px;">Надёжность распознавания</div>
                    </div>
                    """)

                with col3:
                    st.html(f"""
                    <div style="
                        background:#14201C;
                        border:1px solid #30443B;
                        border-radius:16px;
                        padding:22px;
                        min-height:135px;
                        overflow:hidden;
                    ">
                        <div style="color:#AAB8B0;font-size:11px;
                        letter-spacing:1px;">ТИП ЧЕРТЕЖА</div>

                        <div style="color:#FFFFFF;font-size:16px;
                        font-weight:700;margin-top:18px;line-height:1.4;">
                            {drawing_type}
                        </div>

                        <div style="color:#AAB8B0;font-size:11px;
                        margin-top:8px;">Определён AI</div>
                    </div>
                    """)

                # Подробный отчёт
                st.markdown("### Результаты анализа")

                report_text = re.sub(
                    r"ОЦЕНКА_ПРОЕКТА\s*:.*|УВЕРЕННОСТЬ_АНАЛИЗА\s*:.*",
                    "",
                    result_text,
                    flags=re.IGNORECASE
                )

                report_text = re.sub(
                    r"^#{1,6}\s*РЕЗУЛЬТАТЫ АНАЛИЗА PLANGUARD AI\s*$",
                    "",
                    report_text,
                    flags=re.IGNORECASE | re.MULTILINE
                )

                report_text = re.sub(
                    r"\n{3,}",
                    "\n\n",
                    report_text
                ).strip()

                st.html("""
                <style>
                    .report-heading {
                        color: #1F5A4C;
                        font-size: 14px;
                        font-weight: 700;
                        letter-spacing: 1.5px;
                        margin: 28px 0 12px 0;
                        text-transform: uppercase;
                    }

                    .analysis-text {
                        width: 100% !important;
                        max-width: none !important;
                        box-sizing: border-box !important;
                        background: #F4F1EA;
                        border: 1px solid #DED8CB;
                        border-radius: 18px;
                        padding: 28px;
                        color: #26342E;
                        line-height: 1.8;
                        font-size: 14px;
                    }

                    .analysis-text h1,
                    .analysis-text h2,
                    .analysis-text h3 {
                        color: #1F5A4C;
                        font-weight: 700;
                        margin-top: 28px;
                        margin-bottom: 12px;
                    }

                    .analysis-text strong {
                        color: #14201C;
                    }

                    .analysis-text ul,
                    .analysis-text ol {
                        padding-left: 24px;
                    }

                    .analysis-text li {
                        margin-bottom: 8px;
                    }

                    .analysis-text hr {
                        border: none;
                        border-top: 1px solid #DED8CB;
                        margin: 24px 0;
                    }

                    @media (max-width: 700px) {
                        .analysis-text {
                            padding: 17px;
                            font-size: 13px;
                        }
                    }
                </style>
                """)

                st.markdown(
                    f'<div class="analysis-text">{report_text}</div>',
                    unsafe_allow_html=True
                )

                st.html("""
                <div style="
                    display: flex;
                    gap: 14px;
                    align-items: flex-start;
                    background: #F4F1EA;
                    border: 1px solid #DED8CB;
                    border-left: 4px solid #E0661F;
                    border-radius: 12px;
                    padding: 16px 20px;
                    margin-top: 20px;
                    margin-bottom: 25px;
                ">
                    <div style="
                        color: #E0661F;
                        font-size: 21px;
                        font-weight: 700;
                    ">!</div>

                    <div>
                        <div style="
                            color: #14201C;
                            font-weight: 700;
                            margin-bottom: 5px;
                        ">Важно учитывать</div>

                        <div style="
                            color: #4A5650;
                            font-size: 14px;
                            line-height: 1.6;
                        ">
                            Результат является предварительным анализом
                            и не заменяет официальную проверку проекта
                            квалифицированным специалистом.
                        </div>
                    </div>
                </div>
                """)

                # Создание PDF-отчёта

                pdf_file = create_pdf_report(
                    score,
                    confidence,
                    drawing_type,
                    report_text,
                    image_bytes
                )

                st.download_button(
                    label="📄 Скачать PDF-отчёт",
                    data=pdf_file,
                    file_name="PlanGuard_AI_Report.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )







 

            except Exception as e:
                st.error(f"Ошибка при анализе: {e}")

    except Exception as e:
        st.error(f"Не удалось обработать файл: {e}")

else:
    st.markdown("""
    <div style="
        background: #EAECE8;
        border: 1px solid #DDE2DC;
        border-radius: 10px;
        padding: 16px 22px;
        margin-top: 20px;
        color: #56635D;
        font-size: 14px;
        text-align: center;
    ">
        Выберите архитектурный чертёж выше, чтобы начать анализ.
    </div>
    """, unsafe_allow_html=True)





st.markdown('<div id="about"></div>', unsafe_allow_html=True)


# Подвал сайта

st.html("""
<div class="footer">
    <div class="footer-inner">

        <div style="
            color:#A7C1B8;
            font-size:11px;
            letter-spacing:2px;
            margin-bottom:15px;
        ">
            ABOUT THE PROJECT
        </div>

        <h3>PlanGuard AI</h3>

        <p>
            Интеллектуальный помощник для архитекторов и студентов.
            Система анализирует архитектурные чертежи, выявляет
            потенциальные недостатки и предлагает рекомендации
            для улучшения проектных решений.
        </p>

        <div class="footer-authors">
            <b>Команда проекта</b>
            <br><br>
            Үсіпбай Амина<br>
            Бегимкулова Балжан<br>
            Самиғулла Алихан
        </div>

        <div class="footer-bottom">
            PlanGuard AI © 2026
            <br><br>
            Инструмент предварительного анализа архитектурных планировок
        </div>

    </div>
</div>
""")
