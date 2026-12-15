from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen.canvas import Canvas

from .pictograms import draw_icon, pictograms


def generate_card(approved_plan: dict) -> bytes:
    """Render one pictogram-only sheet from the pharmacist's approved plan."""
    assets = pictograms()
    badges = {entry["identity_id"]: entry["badge_svg"] for entry in assets["identities"]}
    medicines = approved_plan["medicines"]
    identities = [med["identity_id"] for med in medicines]
    if not medicines or len(identities) != len(set(identities)) or not set(identities) <= badges.keys():
        raise ValueError("The card requires unique, recognized medicine identities")
    slot_names = ["morning", "afternoon", "night"]
    if any(slot["time_slot"] == "bedtime" for row in medicines for slot in row["slots"]):
        slot_names.append("bedtime")

    output = BytesIO()
    width, height = landscape(A4)
    pdf = Canvas(output, pagesize=(width, height), invariant=True)
    left, bottom, top, id_width = 40, 42, height - 48, 100
    column_width = (width - 2 * left - id_width) / len(slot_names)
    row_height = (top - bottom - 66) / len(medicines)
    pdf.setStrokeColor(colors.HexColor("#B4BEC6"))
    pdf.rect(left, bottom, width - 2 * left, top - bottom)
    draw_icon(pdf, assets["ui_states"]["pharmacist_help"], left + id_width / 2, top - 33, 42)
    for index, name in enumerate(slot_names):
        start = left + id_width + index * column_width
        pdf.line(start, bottom, start, top)
        draw_icon(pdf, assets["time_slots"][name], start + column_width / 2, top - 33, 46)

    for index, medicine in enumerate(medicines):
        line_y = top - 66 - index * row_height
        center_y = line_y - row_height / 2
        pdf.line(left, line_y, width - left, line_y)
        draw_icon(pdf, badges[medicine["identity_id"]], left + id_width / 2, center_y, 58)
        form = assets["forms"].get(medicine["form"])
        doses = {slot["time_slot"]: slot for slot in medicine["slots"]}
        if not form or not doses or len(doses) != len(medicine["slots"]) or not doses.keys() <= set(slot_names):
            raise ValueError("The card requires supported forms and unique time slots")
        for column, name in enumerate(slot_names):
            if name not in doses:
                continue
            dose = doses[name]
            quantity = dose["quantity"]
            food_icon = assets["food_rules"].get(dose["food_rule"])
            if type(quantity) is not int or quantity not in (1, 2) or food_icon is None:
                raise ValueError("The card supports one or two pills and a recognized food rule per slot")
            x = left + id_width + (column + 0.5) * column_width
            for pill in range(quantity):
                draw_icon(pdf, form, x - 24 + (pill - (quantity - 1) / 2) * 25, center_y, 36)
            draw_icon(pdf, food_icon, x + 33, center_y, 37)
    pdf.save()
    return output.getvalue()
