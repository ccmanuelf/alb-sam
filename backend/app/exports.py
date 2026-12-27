"""Exports of a front-door answer: CSV, XLSX and PDF. The fourth export, JSON, is the balance file of the same balance
(app/balance_file.py, its route in app/main.py).

An export is a copy of the answer, never a new calculation: every figure is the front door route's own text
(app/front_door.py), so an export and the page never disagree. Each export gives the question, the answer, the people
present and needed, the page's headline (the pieces short a shift and which figure it is worked from: the line
target of the people present when they are fewer than needed, else the proposed balance's forecast), the line target
and its gap, the proposed balance's forecast and its gap and the scenario, then one row per station of
the proposed balance: its steps, allowed minutes, cycle, people, waiting and whether it is past the target line.

For a session that may see rates (app/main.py, may_see_rates), and only for one, the header also gives the cost view of
the same balance (app/costing.py): the rate card's version, or that its rates are placeholders, or that none is saved;
its currency; the volume; the post-balance minutes; each skill level's minutes, rate and cost per piece; and the cost
per piece and for the volume. That balance is the proposed one, priced for the people it needs, not the people
present, so each line worked from it says "(proposed balance)". For any other session those lines are left out, not
left blank.

CSV and XLSX keep each figure with every digit the route gives, written with a decimal point whatever the language; a
spreadsheet set to a decimal comma may need its import set to a point. An XLSX figure is a number cell when the number
reads back as exactly that decimal, else a text cell with every digit; station numbers, people and versions are number
cells. Text a spreadsheet would read as a formula stays text: CSV writes it behind a quote. The PDF shows each figure
as the page shows it, with the decimal mark of its language. Its fonts cover Latin-1 and a few more characters: a
character they lack is drawn as "?", and a line under the table says so; CSV, XLSX and JSON keep it. Headings are in
the language asked for, English or Spanish. The libraries and their versions are the Sequence builder's, the ones the
owner's published calculators export with: openpyxl 3.1.5 and fpdf2 2.9.0. The PDF's fonts are Source Sans 3 (SIL
Open Font License 1.1, its text in app/fonts/), as there.
"""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.fonts import FontFace
from openpyxl import Workbook
from openpyxl.styles import Font

from app.allowances import exact
from app.staffing import figure

EXPORTS = ("csv", "xlsx", "pdf")
LANGS = ("en", "es")
FONTS = Path(__file__).resolve().parent / "fonts"
# A text cell that a spreadsheet would read as a formula starts with one of these, also after spaces or tabs; CSV
# writes it behind a quote.
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
# What the PDF draws in place of a character its fonts lack.
MISSING_MARK = "?"
MEDIA = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}

WORDS: dict[str, dict[str, Any]] = {
    "en": {
        "app": "ALB-SAM", "title": "Can my line make it today?", "product": "Product", "key": "Sequence key",
        "version": "Version", "question": "Question", "question_text": "Can my line make {n} pieces today with {p} people?",
        "answer": "Answer", "answer_word": {"yes": "Yes", "no": "No", None: "No rule applies"},
        "present": "People present", "needed": "People needed (proposed balance)", "short_people": "People short",
        "headline_gap": "Pieces short a shift (the page's headline)", "headline_basis": "Headline worked from",
        "basis": {"present": "Line target of the people present", "balance": "Forecast of the proposed balance"},
        "target": "Line target of the people present, pieces per shift", "target_100": "Line target at 100%, pieces per shift",
        "gap": "Pieces the line target falls short of the demand",
        "forecast": "Forecast of the proposed balance, pieces per shift",
        "forecast_gap": "Pieces short of the demand (proposed balance)",
        "bottleneck": "Slowest station", "shift": "Shift, min", "breaks": "Breaks, min",
        "downtime": "Planned downtime, min", "available": "Available time, min", "demand": "Demand, pieces",
        "efficiency": "Planned efficiency, %", "bundle": "Bundle size, pieces", "takt": "Takt, min",
        "target_cycle": "Target cycle, min", "none": "None",
        "columns": ["Station", "Steps", "Allowed minutes", "Cycle, min", "People", "Waiting, min",
                    "Past the target line"],
        "yes_no": {True: "Yes", False: "No"},
        "footer": "ALB-SAM · Made by Manuel Campos · Page {n}",
        "sheet": "Front door", "decimal": ".",
        "card": "Rate card", "card_version": "Version {n}", "card_placeholder": "Placeholder rates, not real figures",
        "card_none": "None saved", "currency": "Currency", "currency_none": "None", "volume": "Volume, pieces",
        "post_balance": "Post-balance minutes per piece (proposed balance)", "no_grade": "no grade",
        "level_min": "Minutes per piece at {level} (proposed balance)", "level_rate": "Rate per hour at {level}",
        "level_cost": "Cost per piece at {level} (proposed balance)", "cost_piece": "Cost per piece (proposed balance)",
        "cost_volume": "Cost for the volume (proposed balance)",
        "cost_reason": {"no_rate_card": "No rate card saved", "missing_rates": "No rate for {levels}",
                        "no_station_time": "No station has time to work: no rule applies"},
        "missing_note": "Some characters could not be shown in this PDF and appear as ?; the CSV, XLSX and JSON "
                        "exports keep them.",
    },
    "es": {
        "app": "ALB-SAM", "title": "¿Mi línea lo puede hacer hoy?", "product": "Producto", "key": "Clave de la secuencia",
        "version": "Versión", "question": "Pregunta",
        "question_text": "¿Mi línea puede hacer {n} piezas hoy con {p} personas?",
        "answer": "Respuesta", "answer_word": {"yes": "Sí", "no": "No", None: "No aplica ninguna regla"},
        "present": "Personas presentes", "needed": "Personas necesarias (balanceo propuesto)",
        "short_people": "Personas que faltan",
        "headline_gap": "Piezas que faltan por turno (el titular de la página)", "headline_basis": "Titular calculado con",
        "basis": {"present": "Meta de línea de las personas presentes", "balance": "Pronóstico del balanceo propuesto"},
        "target": "Meta de línea de las personas presentes, piezas por turno",
        "target_100": "Meta de línea al 100%, piezas por turno",
        "gap": "Piezas que le faltan a la meta de línea para la demanda",
        "forecast": "Pronóstico del balanceo propuesto, piezas por turno",
        "forecast_gap": "Piezas que faltan para la demanda (balanceo propuesto)", "bottleneck": "Estación más lenta",
        "shift": "Turno, min", "breaks": "Descansos, min", "downtime": "Paro planeado, min",
        "available": "Tiempo disponible, min", "demand": "Demanda, piezas", "efficiency": "Eficiencia planeada, %",
        "bundle": "Tamaño de bulto, piezas", "takt": "Takt, min", "target_cycle": "Ciclo objetivo, min",
        "none": "Ninguno",
        "columns": ["Estación", "Pasos", "Minutos permitidos", "Ciclo, min", "Personas", "Espera, min",
                    "Más allá de la línea objetivo"],
        "yes_no": {True: "Sí", False: "No"},
        "footer": "ALB-SAM · Hecho por Manuel Campos · Página {n}",
        "sheet": "Inicio", "decimal": ",",
        "card": "Tarjeta de tarifas", "card_version": "Versión {n}",
        "card_placeholder": "Tarifas de ejemplo, no cifras reales", "card_none": "Ninguna guardada",
        "currency": "Moneda", "currency_none": "Ninguna", "volume": "Volumen, piezas",
        "post_balance": "Minutos después del balanceo por pieza (balanceo propuesto)", "no_grade": "sin grado",
        "level_min": "Minutos por pieza en {level} (balanceo propuesto)", "level_rate": "Tarifa por hora en {level}",
        "level_cost": "Costo por pieza en {level} (balanceo propuesto)", "cost_piece": "Costo por pieza (balanceo propuesto)",
        "cost_volume": "Costo del volumen (balanceo propuesto)",
        "cost_reason": {"no_rate_card": "No hay tarjeta de tarifas guardada", "missing_rates": "Sin tarifa para {levels}",
                        "no_station_time": "Ninguna estación tiene tiempo de trabajo: no aplica ninguna regla"},
        "missing_note": "Algunos caracteres no se pudieron mostrar en este PDF y aparecen como ?; las exportaciones "
                        "CSV, XLSX y JSON los conservan.",
    },
}

# The station table's columns that hold figures, and those that hold whole numbers, by position.
FIGURE_COLUMNS = (2, 3, 5)
COUNT_COLUMNS = (0, 4)


class Figure(str):
    """A figure from the front door route: decimal text, written with a point."""


class Count(str):
    """A whole number (a station, people, a version): an XLSX number cell, the same text elsewhere."""


def _number(value: float | int) -> Figure:
    """A scenario figure the route gives as a number, as decimal text: the one it worked with, never rounded again."""
    return Figure(figure(Fraction(exact(value))))


def cost_lines(priced: dict[str, Any], words: dict[str, Any]) -> list[tuple[str, str]]:
    """The cost view's lines (app/costing.py), every figure its own text."""
    def level(name: str | None) -> str:
        return words["no_grade"] if name is None else name

    shown = priced["card"]
    if shown is None:
        card = words["card_none"]
    elif shown["placeholder"]:
        card = words["card_placeholder"]
    else:
        card = words["card_version"].format(n=shown["version"])
    lines: list[tuple[str, str]] = [(words["card"], card)]
    if shown is not None:
        lines.append((words["currency"], shown["currency"] or words["currency_none"]))
    lines.append((words["volume"], Figure(priced["volume_pieces"])))
    if priced["line"] is not None:
        lines.append((words["post_balance"], Figure(priced["line"]["post_balance_min"])))
    for row in priced["levels"]:
        lines.append((words["level_min"].format(level=level(row["level"])), Figure(row["min"])))
        if row["per_hour"] is not None:
            lines.append((words["level_rate"].format(level=level(row["level"])), Figure(row["per_hour"])))
            lines.append((words["level_cost"].format(level=level(row["level"])), Figure(row["cost_per_piece"])))
    if priced["reason"] is not None:
        missing = ", ".join(level(name) for name in priced["missing"])
        lines.append((words["cost_piece"], words["cost_reason"][priced["reason"]].format(levels=missing)))
    else:
        lines.append((words["cost_piece"], Figure(priced["cost_per_piece"])))
        lines.append((words["cost_volume"], Figure(priced["cost_for_volume"])))
    return lines


def view(answer: dict[str, Any], lang: str, priced: dict[str, Any] | None = None) -> dict[str, Any]:
    """What every export shows, in the language asked for: header lines and the station table, and the cost view's
    lines when `priced` holds one (given only to a session that may see rates)."""
    words = WORDS[lang]
    balance = answer["balance"]
    takt = balance["takt"]
    inputs = takt["inputs"]
    target, forecast, headline = answer["target"], answer["forecast"], answer["headline"]
    none = words["none"]
    demand = _number(inputs["demand_pieces"])
    header = [
        (words["product"], answer["sequence"]["product_name"]),
        (words["key"], answer["sequence"]["key"]),
        (words["version"], Count(answer["sequence"]["version"])),
        (words["question"], words["question_text"].format(n=demand.replace(".", words["decimal"]),
                                                          p=answer["people_present"])),
        (words["answer"], words["answer_word"][answer["answer"]]),
        (words["present"], Count(answer["people_present"])),
        (words["needed"], Count(answer["people_needed"])),
        (words["short_people"], Count(answer["people_short"])),
        (words["headline_gap"], Figure(headline["gap_per_shift"]) if headline else none),
        (words["headline_basis"], words["basis"][headline["basis"]] if headline else none),
        (words["target"], Figure(target["per_shift"]) if target else none),
        (words["target_100"], Figure(target["per_shift_100"]) if target else none),
        (words["gap"], Figure(target["gap_per_shift"]) if target else none),
        (words["forecast"], Figure(forecast["forecast_per_shift"]) if forecast else none),
        (words["forecast_gap"], Figure(forecast["gap_per_shift"]) if forecast else none),
        (words["bottleneck"], Count(forecast["bottleneck"]) if forecast else none),
        (words["shift"], _number(inputs["shift_min"])),
        (words["breaks"], _number(inputs["breaks_min"])),
        (words["downtime"], _number(inputs["downtime_min"])),
        (words["available"], _number(takt["available_min"])),
        (words["demand"], demand),
        (words["efficiency"], _number(inputs["efficiency_pct"])),
        (words["bundle"], Count(inputs["bundle_pieces"])),
        (words["takt"], _number(takt["takt_min"])),
        (words["target_cycle"], _number(takt["target_cycle_min"])),
    ]
    if priced is not None:
        header += cost_lines(priced, words)
    rows = [[Count(station["number"]), ", ".join(station["op_ids"]), Figure(station["allowed_min"]),
             Figure(station["cycle_min"]), Count(station["people"]), Figure(station["waiting_min"]),
             words["yes_no"][station["over_target"]]] for station in balance["stations"]]
    return {"title": answer["sequence"]["product_name"], "header": header, "columns": words["columns"], "rows": rows,
            "words": words}


def _reads_as_formula(value: str) -> bool:
    return value.startswith(FORMULA_STARTS) or value.lstrip(" \t").startswith(FORMULA_STARTS)


def _csv_cell(value: str) -> str:
    return "'" + value if not isinstance(value, (Figure, Count)) and _reads_as_formula(value) else value


def to_csv(shown: dict[str, Any]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for label, value in shown["header"]:
        writer.writerow([_csv_cell(label), _csv_cell(value)])
    writer.writerow([])
    writer.writerow([_csv_cell(c) for c in shown["columns"]])
    for row in shown["rows"]:
        writer.writerow([_csv_cell(v) for v in row])
    # With a byte-order mark, so a spreadsheet opens the file as UTF-8.
    return buffer.getvalue().encode("utf-8-sig")


def _xlsx_value(value: str) -> tuple[Any, bool]:
    """A cell's value, and whether it is text. A count is a whole number. A figure is a number when that number reads
    back as exactly its decimal text, else text with every digit."""
    if isinstance(value, Count):
        return int(value), False
    if isinstance(value, Figure):
        number = float(value)
        if Decimal(repr(number)) == Decimal(value):
            return (int(number) if number.is_integer() else number), False
    return str(value), True


def to_xlsx(shown: dict[str, Any]) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = shown["words"]["sheet"]
    bold = Font(bold=True)

    def put(row: int, column: int, value: str, strong: bool = False) -> None:
        cell = sheet.cell(row=row, column=column)
        cell.value, is_text = _xlsx_value(value)
        if is_text:
            # Text stays text: openpyxl would take "=..." for a formula.
            cell.data_type = "s"
        if strong:
            cell.font = bold

    line = 1
    for label, value in shown["header"]:
        put(line, 1, label, strong=True)
        put(line, 2, value)
        line += 1
    line += 1
    for column, heading in enumerate(shown["columns"], start=1):
        put(line, column, heading, strong=True)
    sheet.freeze_panes = sheet.cell(row=line + 1, column=1)
    for row in shown["rows"]:
        line += 1
        for column, value in enumerate(row, start=1):
            put(line, column, value)
    for column, width in zip("ABCDEFG", (52, 40, 16, 14, 12, 14, 22), strict=True):
        sheet.column_dimensions[column].width = width
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


class _Pdf(FPDF):
    def __init__(self, footer: str):
        super().__init__(orientation="L", unit="mm", format="Letter")
        self.footer_text = footer
        self.add_font("Sans", "", str(FONTS / "SourceSans3-Regular.ttf"))
        self.add_font("Sans", "B", str(FONTS / "SourceSans3-SemiBold.ttf"))
        self.set_auto_page_break(True, margin=16)
        self.set_margins(14, 14, 14)
        # The characters both fonts draw; any other is drawn as MISSING_MARK (to_pdf).
        self.covered = set(self.fonts["sans"].cmap) & set(self.fonts["sansB"].cmap)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Sans", "", 8)
        self.set_text_color(79, 87, 103)
        self.cell(0, 5, self.footer_text.format(n=self.page_no()), align="R")


def to_pdf(shown: dict[str, Any]) -> bytes:
    words = shown["words"]

    pdf = _Pdf(words["footer"])
    missing = False

    def text(value: str) -> str:
        # A figure as the page shows it: only the decimal mark changes. A character the fonts lack would be dropped
        # without a word, so it is drawn as MISSING_MARK and the line under the table says so.
        nonlocal missing
        if isinstance(value, Figure):
            return value.replace(".", words["decimal"])
        drawn = "".join(ch if ord(ch) in pdf.covered or ch == "\n" else MISSING_MARK for ch in value)
        missing = missing or drawn != value
        return drawn

    pdf.set_title(f"{shown['title']} · {words['app']}")
    pdf.add_page()
    pdf.set_text_color(21, 26, 36)
    pdf.set_font("Sans", "B", 16)
    pdf.multi_cell(0, 8, text(words["title"]), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    for label, value in shown["header"]:
        pdf.set_font("Sans", "", 9.5)
        pdf.cell(95, 5.5, text(label))
        pdf.set_font("Sans", "B", 9.5)
        pdf.multi_cell(0, 5.5, text(value), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Sans", "", 8.5)
    align = tuple("RIGHT" if i in FIGURE_COLUMNS or i in COUNT_COLUMNS else "LEFT"
                  for i in range(len(shown["columns"])))
    strong = FontFace(emphasis="BOLD")
    with pdf.table(col_widths=(14, 70, 22, 18, 14, 18, 30), text_align=align, line_height=5,
                   headings_style=strong) as table:
        table.row([text(column) for column in shown["columns"]])
        for row in shown["rows"]:
            table.row([text(value) for value in row])
    if missing:
        pdf.ln(2)
        pdf.multi_cell(0, 5, words["missing_note"], new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def export(kind: str, answer: dict[str, Any], lang: str, priced: dict[str, Any] | None = None) -> bytes:
    shown = view(answer, lang, priced)
    return {"csv": to_csv, "xlsx": to_xlsx, "pdf": to_pdf}[kind](shown)
