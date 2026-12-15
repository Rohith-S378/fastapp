from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from .pictograms import draw_icon, pictograms


def generate_stickers(approved_plan: dict, labels: dict[str, tuple[str, str]]) -> bytes:
    """Render identity stickers with catalogue name and strength on the backing band."""
    identities = {entry["identity_id"]: entry for entry in pictograms()["identities"]}
    medicines = approved_plan["medicines"]
    used = [med["identity_id"] for med in medicines]
    if not used or len(used) != len(set(used)) or not set(used) <= identities.keys():
        raise ValueError("The stickers require unique, recognized medicine identities")
    output = BytesIO()
    width, height = A4
    pdf = Canvas(output, pagesize=A4, invariant=True)
    margin, gap, row_height, backing_height = 42, 16, 108, 24
    row_width = width - 2 * margin
    for index, medicine in enumerate(medicines):
        label = labels.get(medicine["med_id"])
        if not label or not all(value.strip() and value.isprintable() for value in label):
            raise ValueError("The backing requires a verified catalogue name and strength for each medicine")
        name, strength = label
        entry = identities[medicine["identity_id"]]
        top = height - margin - index * (row_height + gap)
        bottom = top - row_height
        divider = bottom + backing_height
        pdf.setStrokeColor(colors.HexColor("#B4BEC6"))
        pdf.roundRect(margin, bottom, row_width, row_height, 8)
        pdf.setDash(3, 3)
        pdf.line(margin, divider, width - margin, divider)
        pdf.setDash()
        segment_width = row_width / 4
        for sticker in range(4):
            draw_icon(pdf, entry["strip_svg"], margin + (sticker + 0.5) * segment_width, (top + divider) / 2, 99)
            if sticker:
                x = margin + sticker * segment_width
                pdf.line(x, divider, x, top)
        text = f"{name}  {strength}"
        size = 11
        while pdf.stringWidth(text, "Helvetica", size) > row_width - 22 and size > 7:
            size -= 1
        if pdf.stringWidth(text, "Helvetica", size) > row_width - 22:
            raise ValueError("Sticker backing label is too long")
        pdf.setFillColor(colors.HexColor("#263340"))
        pdf.setFont("Helvetica", size)
        pdf.drawString(margin + 11, bottom + 8, text)
    pdf.save()
    return output.getvalue()
