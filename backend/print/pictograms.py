import json
from functools import lru_cache
from pathlib import Path

from reportlab.graphics import renderPDF
from svglib.svglib import svg2rlg


ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def pictograms() -> dict:
    return json.loads((ROOT / "shared/catalog/identity_and_pictograms.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=25)
def drawing(name: str):
    vector = svg2rlg(str(ROOT / "frontend/public/pictograms" / name))
    if vector is None or vector.width <= 0 or vector.height <= 0:
        raise ValueError(f"Invalid pictogram: {name}")
    return vector


def draw_icon(canvas, name: str, center_x: float, center_y: float, size: float):
    vector = drawing(name)
    scale = size / max(vector.width, vector.height)
    canvas.saveState()
    canvas.translate(center_x - vector.width * scale / 2, center_y - vector.height * scale / 2)
    canvas.scale(scale, scale)
    renderPDF.draw(vector, canvas, 0, 0)
    canvas.restoreState()
