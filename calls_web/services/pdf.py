"""Экспорт карточки звонка в PDF.

PDF собирается на сервере через ReportLab: кириллица, переносы страниц,
таблица с параметрами звонка, теги и расшифровка разговора.
"""
import logging
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Iterable, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlmodel import Session

from calls_web.models import Call
from calls_web.services.calls import fmt_dt, serialize_call
from calls_web.services.speech import SpeechAnalyzerClient, SpeechAnalyzerError

logger = logging.getLogger(__name__)

STATUS_LABELS = {
    "received": "Принятый",
    "answered": "Принятый",
    "lost": "Пропущенный",
    "missed": "Пропущенный",
    "internal_error": "Внутренняя ошибка",
    "no_operation": "Нет операции",
    "no_success_subscriber_call": "Не дозвонились до абонента",
    "no_success_operator_call": "Не дозвонились до сотрудника",
    "operator_busy": "Сотрудник занят",
    "operator_not_responsible": "Сотрудник не отвечает",
}

FONT_DIR = Path(__file__).resolve().parent.parent / "static" / "fonts"
FONT_NAME = "NotoSans"
FONT_BOLD = "NotoSans-Bold"

INK = colors.HexColor("#1F2A44")
MUTED = colors.HexColor("#6B7280")
ACCENT = colors.HexColor("#E6A700")
LIGHT = colors.HexColor("#F3F4F6")
BORDER = colors.HexColor("#E5E7EB")
CLIENT = colors.HexColor("#7C3AED")
OPERATOR = colors.HexColor("#EA580C")
CLIENT_BG = colors.HexColor("#FAF5FF")
OPERATOR_BG = colors.HexColor("#FFF7ED")


def _register_fonts() -> None:
    if FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return
    regular = FONT_DIR / "NotoSans-Regular.ttf"
    bold = FONT_DIR / "NotoSans-Bold.ttf"
    if not regular.exists() or not bold.exists():
        logger.warning("Noto Sans fonts not found in %s; PDF will use Helvetica", FONT_DIR)
        return
    pdfmetrics.registerFont(TTFont(FONT_NAME, str(regular)))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(bold)))
    pdfmetrics.registerFontFamily(
        FONT_NAME,
        normal=FONT_NAME,
        bold=FONT_BOLD,
        italic=FONT_NAME,
        boldItalic=FONT_BOLD,
    )


_register_fonts()
_HAS_FONT = FONT_NAME in pdfmetrics.getRegisteredFontNames()
_REGULAR = FONT_NAME if _HAS_FONT else "Helvetica"
_BOLD = FONT_BOLD if _HAS_FONT else "Helvetica-Bold"


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle(
            "title",
            fontName=_BOLD,
            fontSize=18,
            leading=22,
            textColor=INK,
        ),
        "subtitle": ParagraphStyle(
            "subtitle",
            fontName=_REGULAR,
            fontSize=8.5,
            leading=11,
            textColor=MUTED,
        ),
        "id": ParagraphStyle(
            "id",
            fontName=_BOLD,
            fontSize=12,
            leading=15,
            textColor=INK,
            alignment=TA_RIGHT,
        ),
        "section": ParagraphStyle(
            "section",
            fontName=_BOLD,
            fontSize=11,
            leading=14,
            textColor=INK,
            spaceBefore=10,
            spaceAfter=5,
        ),
        "label": ParagraphStyle(
            "label",
            fontName=_REGULAR,
            fontSize=7.5,
            leading=9,
            textColor=MUTED,
        ),
        "value": ParagraphStyle(
            "value",
            fontName=_REGULAR,
            fontSize=9,
            leading=12,
            textColor=INK,
        ),
        "body": ParagraphStyle(
            "body",
            fontName=_REGULAR,
            fontSize=9,
            leading=12.5,
            textColor=INK,
        ),
        "client": ParagraphStyle(
            "client",
            fontName=_REGULAR,
            fontSize=9,
            leading=13,
            textColor=INK,
            backColor=CLIENT_BG,
            borderColor=colors.HexColor("#EDE9FE"),
            borderWidth=0.5,
            borderPadding=6,
            spaceAfter=5,
        ),
        "operator": ParagraphStyle(
            "operator",
            fontName=_REGULAR,
            fontSize=9,
            leading=13,
            textColor=INK,
            backColor=OPERATOR_BG,
            borderColor=colors.HexColor("#FFEDD5"),
            borderWidth=0.5,
            borderPadding=6,
            spaceAfter=5,
        ),
        "tag": ParagraphStyle(
            "tag",
            fontName=_REGULAR,
            fontSize=8,
            leading=10,
            textColor=INK,
        ),
        "fallback": ParagraphStyle(
            "fallback",
            fontName=_REGULAR,
            fontSize=8.5,
            leading=12,
            textColor=INK,
        ),
    }


def _html(value: Optional[object]) -> str:
    text = "" if value is None else str(value)
    return escape(text).replace("\n", "<br/>")


def _tag_color(value: Optional[str]) -> colors.Color:
    raw = (value or "").strip().lstrip("#")
    if len(raw) == 8:
        raw = raw[:6]
    if len(raw) != 6:
        return colors.HexColor("#E5E7EB")
    try:
        red = int(raw[0:2], 16)
        green = int(raw[2:4], 16)
        blue = int(raw[4:6], 16)
    except ValueError:
        return colors.HexColor("#E5E7EB")
    # Светлый оттенок цвета тега, чтобы текст оставался читаемым.
    return colors.Color(
        red / 255 * 0.18 + 0.82,
        green / 255 * 0.18 + 0.82,
        blue / 255 * 0.18 + 0.82,
    )


def _fmt_duration(seconds: Optional[int]) -> str:
    if not seconds:
        return "—"
    return str(timedelta(seconds=int(seconds)))


def _fmt_time(value: Optional[float]) -> str:
    if value is None:
        return "—"
    seconds = int(value)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def _employee_name(data: dict) -> str:
    employee = data.get("employee") or {}
    user = employee.get("user") or {}
    full_name = f"{user.get('firstname') or ''} {user.get('lastname') or ''}".strip()
    return full_name or employee.get("full_name") or "—"


def _fetch_conversation(call: Call) -> list[dict]:
    if not call.speech_id:
        return []
    try:
        response = SpeechAnalyzerClient().get_conversation(call.speech_id)
    except SpeechAnalyzerError as exc:
        logger.warning("Cannot load conversation for call %s: %s", call.id, exc)
        return []
    if not response.get("success"):
        return []
    return response.get("data") or []


def _info_table(rows: Iterable[tuple[str, str, str, str]], styles: dict) -> Table:
    data = []
    for left_label, left_value, right_label, right_value in rows:
        data.append([
            Paragraph(_html(left_label), styles["label"]),
            Paragraph(_html(left_value or "—"), styles["value"]),
            Paragraph(_html(right_label), styles["label"]),
            Paragraph(_html(right_value or "—"), styles["value"]),
        ])
    table = Table(data, colWidths=[25 * mm, 60 * mm, 27 * mm, 58 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT),
        ("BACKGROUND", (2, 0), (2, -1), LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def _tags_table(tags: list[dict], styles: dict) -> Table:
    if not tags:
        return Table(
            [[Paragraph("Теги не проставлены", styles["value"])]],
            colWidths=[170 * mm],
            style=TableStyle([
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]),
        )

    columns = 4
    rows: list[list[Paragraph]] = []
    current: list[Paragraph] = []
    for tag in tags:
        current.append(Paragraph(_html(tag.get("dictionary_name") or "—"), styles["tag"]))
        if len(current) == columns:
            rows.append(current)
            current = []
    if current:
        while len(current) < columns:
            current.append(Paragraph("", styles["tag"]))
        rows.append(current)

    table = Table(rows, colWidths=[170 * mm / columns] * columns)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("INNERGRID", (0, 0), (-1, -1), 3, colors.white),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
    ]
    index = 0
    for row in range((len(tags) + columns - 1) // columns):
        for column in range(columns):
            if index >= len(tags):
                break
            tag = tags[index]
            style.append(("BACKGROUND", (column, row), (column, row), _tag_color(tag.get("dictionary_color"))))
            index += 1
    table.setStyle(TableStyle(style))
    return table


def _conversation_story(utterances: list[dict], call: Call, styles: dict) -> list:
    if not utterances:
        fallback = call.conversation or "Расшифровка недоступна"
        return [Paragraph(_html(fallback), styles["fallback"])]

    story = []
    for item in utterances:
        speaker = "Клиент" if item.get("speaker") == "client" else "Оператор"
        color = "#7C3AED" if item.get("speaker") == "client" else "#EA580C"
        analysis = item.get("analysis") or {}
        text = analysis.get("corrected_text") or item.get("text") or ""
        time_label = f"{_fmt_time(item.get('start_time'))}–{_fmt_time(item.get('end_time'))}"

        header = (
            f'<font color="{color}"><b>{speaker}</b></font> '
            f'<font color="#6B7280" size="8">{time_label}</font>'
        )
        body = f"{header}<br/>{_html(text)}"

        corrections = analysis.get("corrections") or []
        if corrections:
            notes = "; ".join(
                f"«{_html(correction.get('alias'))}» исправлено на «{_html(correction.get('canonical'))}»"
                for correction in corrections
            )
            body += f'<br/><font color="#6B7280" size="7.5">Распознано: {notes}</font>'

        style_name = "client" if item.get("speaker") == "client" else "operator"
        story.append(Paragraph(body, styles[style_name]))

    return story


def _page_footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(18 * mm, 13 * mm, A4[0] - 18 * mm, 13 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont(_REGULAR, 7.5)
    canvas.drawString(18 * mm, 9 * mm, f"Сформировано: {datetime.now().strftime('%d.%m.%Y %H:%M')}")
    canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Стр. {doc.page}")
    canvas.restoreState()


def build_call_pdf(session: Session, call: Call) -> bytes:
    data = serialize_call(session, call, include_related=False)
    styles = _styles()
    stream = BytesIO()

    document = SimpleDocTemplate(
        stream,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"Карточка звонка #{call.id}",
        author="Calls",
    )

    title_table = Table(
        [[
            Paragraph("Карточка звонка", styles["title"]),
            Paragraph(f"#{call.id}", styles["id"]),
        ]],
        colWidths=[120 * mm, 50 * mm],
    )
    title_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, 0), (-1, 0), 2, ACCENT),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
    ]))

    operation = (data.get("operation") or {}).get("name") or data.get("last_scenario_operation_name") or "—"
    direction = "Входящий" if call.direction == "in" else "Исходящий"
    duration = _fmt_duration(call.call_record_duration or call.talk_time_duration)

    story = [
        title_table,
        Spacer(1, 4 * mm),
        Paragraph(
            f"Сессия {_html(call.call_session_id)} · {_html(fmt_dt(call.start_time))}",
            styles["subtitle"],
        ),
        Spacer(1, 5 * mm),
        _info_table([
            ("Дата и время", fmt_dt(call.start_time) or "—", "Направление", direction),
            (
                "Клиент",
                call.contact_phone_number or "—",
                "Статус",
                STATUS_LABELS.get(call.call_status or "", call.call_status or "—"),
            ),
            ("Оператор", _employee_name(data), "Виртуальный номер", (data.get("virtual_number") or {}).get("number") or "—"),
            ("Длительность", duration, "Источник", call.call_source or "—"),
            ("Сценарий", operation, "Запись", "есть" if call.call_record_file else "нет"),
        ], styles),
        Paragraph("Теги", styles["section"]),
        _tags_table(data.get("tags") or [], styles),
        Paragraph("Расшифровка разговора", styles["section"]),
    ]

    story.extend(_conversation_story(_fetch_conversation(call), call, styles))

    document.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    return stream.getvalue()
