"""Bilingual statements. The CSV retains numeric values as signed decimals."""

import csv
import datetime as dt
import io
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import arabic_reshaper  # type: ignore[import-untyped]
from bidi.algorithm import get_display  # type: ignore[import-untyped]
from reportlab.pdfbase import pdfmetrics  # type: ignore[import-untyped]
from reportlab.pdfbase.ttfonts import TTFont  # type: ignore[import-untyped]
from reportlab.pdfgen.canvas import Canvas  # type: ignore[import-untyped]

pdfmetrics.registerFont(TTFont("Amiri", str(Path(__file__).with_name("Amiri-Regular.ttf"))))

AR = {
    "account": "الحساب",
    "holder": "صاحب الحساب",
    "currency": "العملة",
    "basis": "مصدر الرصيد",
    "opening": "الافتتاحي",
    "closing": "الختامي",
    "credits": "الدائن",
    "debits": "المدين",
    "period_count": "عدد قيود الفترة",
    "count": "القيود المعروضة",
    "start": "من",
    "end": "حتى",
    "timezone": "التوقيت",
    "direction": "اتجاه العرض",
    "generated": "وقت الإصدار",
    "document": "رقم الكشف",
    "posted_at": "تاريخ القيد",
    "type": "العملية",
    "reference": "المرجع",
    "amount": "المبلغ",
    "balance": "الرصيد",
    "ledger_tx_id": "رقم القيد",
    "TRANSFER": "تحويل",
    "REVERSAL": "عكس قيد",
    "DEPOSIT": "إيداع",
    "WITHDRAWAL": "سحب",
    "incoming": "وارد",
    "outgoing": "صادر",
    "all": "الكل",
    "OPENING": "افتتاحي",
}
fields = ("posted_at", "reference", "type", "amount", "balance", "ledger_tx_id")
summary = (
    "account",
    "holder",
    "currency",
    "opening",
    "credits",
    "debits",
    "closing",
    "basis",
    "start",
    "end",
    "timezone",
    "direction",
    "count",
    "period_count",
    "generated",
    "document",
)


def safe(value: str) -> str:
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def export(
    data: dict[str, Any], kind: str, locale: str = "en", holder: str = "", reference: str = ""
) -> bytes:
    zone = ZoneInfo(data["timezone"])
    ar = locale == "ar"

    def label(key: str) -> str:
        return AR.get(key, key) if ar else key

    info = {
        **data,
        "account": data["account_number"],
        "holder": holder,
        "generated": dt.datetime.now(zone).isoformat(timespec="seconds"),
        "document": reference,
        "direction": label(data["direction"] or "all"),
        "basis": label(data["basis"]),
    }
    rows = [
        {
            **r,
            "posted_at": dt.datetime.fromisoformat(r["posted_at"])
            .astimezone(zone)
            .isoformat(sep=" ", timespec="seconds"),
            "type": label(r["type"]),
        }
        for r in data["rows"]
    ]
    if kind == "csv":
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(map(label, summary))
        writer.writerow(
            safe(str(info[k] or "")) if k in ("holder", "currency", "basis", "account") else info[k]
            for k in summary
        )
        writer.writerow(map(label, fields))
        for row in rows:
            writer.writerow(safe(str(row[k] or "")) if k in ("type", "reference") else row[k] for k in fields)
        return stream.getvalue().encode("utf-8-sig")

    out = io.BytesIO()
    pdf = Canvas(out, pagesize=(842, 595))
    pdf.setTitle("SADA | " + reference)

    def line(x: int, y: int, value: str, width: int, size: int = 10) -> None:
        arabic = any("\u0600" <= ch <= "\u06ff" for ch in value)
        if arabic:
            value = get_display(arabic_reshaper.reshape(value))
        font = "Amiri" if arabic else "Helvetica"
        scale = min(
            float(size + 2 if arabic else size), width / pdfmetrics.stringWidth(value or " ", font, 1)
        )
        pdf.setFont(font, scale)
        if ar:
            pdf.drawRightString(842 - x, y, value)
        else:
            pdf.drawString(x, y, value)

    per = 20
    pages = max(1, (len(rows) + per - 1) // per)
    for page in range(pages):
        pdf.setFillColorRGB(0.05, 0.20, 0.24)
        pdf.rect(0, 541, 842, 54, fill=1, stroke=0)
        pdf.setFillColorRGB(1, 1, 1)
        line(26, 562, "SADA", 90, 19)
        line(120, 562, "كشف الحساب" if ar else "Account statement", 205, 16)
        line(376, 562, reference, 298)
        line(740, 562, f"{page + 1} / {pages}", 73)
        pdf.setFillColorRGB(0.05, 0.20, 0.24)
        line(26, 515, holder or "-", 225, 13)
        line(270, 515, info["account"] + "   " + info["currency"], 242, 12)
        line(535, 515, info["generated"], 265)
        line(26, 494, f"{data['start'] or '…'}  /  {data['end'] or '…'}   {data['timezone']}", 290)
        line(345, 494, label("basis") + "  " + info["basis"], 160)
        line(510, 494, label("direction") + "  " + info["direction"], 158)
        line(680, 494, f"{len(rows)} / {info['period_count']}", 120)
        pdf.setFillColorRGB(0.91, 0.97, 0.96)
        pdf.rect(23, 438, 796, 42, fill=1, stroke=0)
        pdf.setFillColorRGB(0.05, 0.27, 0.29)
        for j, key in enumerate(("opening", "credits", "debits", "closing")):
            line(34 + j * 198, 465, label(key), 170)
            line(34 + j * 198, 447, data[key], 175, 13)
        for i, r in enumerate(
            [dict(zip(fields, map(label, fields), strict=True)), *rows[page * per : (page + 1) * per]]
        ):
            y = 419 - i * 18
            pdf.setStrokeColorRGB(0.82, 0.88, 0.89)
            pdf.line(25, y - 5, 817, y - 5)
            for key, x, w in zip(
                fields, (26, 165, 316, 410, 519, 625), (133, 143, 88, 103, 100, 190), strict=True
            ):
                line(x, y, str(r[key] or "-"), w, 9)
        line(
            26,
            25,
            "الأرصدة تشمل كل القيود المرحلة في الفترة. الحجز المؤقت يؤثر في الرصيد المتاح فقط."
            if ar
            else "Balances include all posted entries in the period. Temporary holds affect available funds only.",
            780,
        )
        pdf.showPage()
    pdf.save()
    return out.getvalue()
