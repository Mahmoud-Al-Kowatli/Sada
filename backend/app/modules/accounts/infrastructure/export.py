import csv
import io
from typing import Any

from reportlab.pdfgen.canvas import Canvas  # type: ignore[import-untyped]


def export(data: dict[str, Any], kind: str) -> bytes:
    fields = ("posted_at", "reference", "type", "amount", "balance", "ledger_tx_id")
    rows = data["rows"]
    if kind == "csv":
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(["account", "currency", "opening", "closing", "basis"])
        writer.writerow([data[k] for k in ("account_number", "currency", "opening", "closing", "basis")])
        writer.writerow(fields)
        writer.writerows([r[k] for k in fields] for r in rows)
        return stream.getvalue().encode("utf-8-sig")
    buffer = io.BytesIO()
    pdf = Canvas(buffer, pagesize=(842, 595))
    for index in range(0, max(1, len(rows)), 24):
        pdf.setFont("Helvetica-Bold", 15)
        pdf.drawString(
            30,
            555,
            f"SADA   |   {data['account_number']}   {data['currency']}   |   Statement   {1 + index // 24}",
        )
        pdf.setFont("Helvetica", 10)
        pdf.drawString(
            30,
            530,
            f"Opening {data['opening']}   Closing {data['closing']}   Basis {data['basis']}   All times UTC",
        )
        pdf.setFont("Courier", 8)
        for line, row in enumerate([dict(zip(fields, fields, strict=True)), *rows[index : index + 24]]):
            for name, x in zip(fields, (30, 155, 282, 355, 465, 595), strict=True):
                value = str(row[name] or "-")
                pdf.drawString(x, 502 - line * 19, value[:19] if name == "posted_at" else value)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()
