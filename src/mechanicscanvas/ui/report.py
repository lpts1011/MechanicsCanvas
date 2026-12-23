"""Export the picture as PNG, and the worked solution as a PDF."""

from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QUrl
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QTextDocument,
)
from PySide6.QtWidgets import QGraphicsScene

from mechanicscanvas.study.worked import WorkedSolution

from .free_body import DIAGRAM_HEIGHT, free_body_image
from .solution_html import answers_html, steps_html
from .theme import FONT, SURFACE


def render_scene(scene: QGraphicsScene, scale: float = 2.5) -> QImage:
    """The whole problem as a picture."""
    source = scene.itemsBoundingRect().adjusted(-24, -24, 24, 24)
    width, height = round(source.width() * scale), round(source.height() * scale)
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(scale)
    image.fill(QColor(SURFACE))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    scene.render(painter, QRectF(0, 0, width / scale, height / scale), source)
    painter.end()
    return image


def export_png(path: str | Path, scene: QGraphicsScene) -> None:
    if not render_scene(scene).save(str(path), b"PNG"):
        raise OSError(f"{path} could not be written")


def export_pdf(
    path: str | Path, scene: QGraphicsScene, solution: WorkedSolution, *, title: str, typed: str
) -> None:
    writer = QPdfWriter(str(path))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(16, 14, 16, 14), QPageLayout.Unit.Millimeter)
    writer.setTitle(title)
    writer.setCreator("MechanicsCanvas")
    writer.setResolution(96)

    document = QTextDocument()
    font = QFont(FONT)
    font.setStyleHint(QFont.StyleHint.TypeWriter)
    font.setPixelSize(12)
    document.setDefaultFont(font)
    page = writer.pageLayout().paintRectPixels(writer.resolution())
    document.setPageSize(page.size().toSizeF())
    image_kind = QTextDocument.ResourceType.ImageResource
    picture = render_scene(scene)
    document.addResource(image_kind, QUrl("picture"), picture)
    # Large enough to read, but never so tall that it takes the page from the answers.
    width = min(page.width() - 10, page.height() * 0.36 * picture.width() / picture.height())

    analysis = solution.analysis
    cells = []
    across = (page.width() - 24) / 2
    for index in range(len(analysis.problem.blocks)):
        document.addResource(image_kind, QUrl(f"block{index}"), free_body_image(analysis, index))
        cells.append(
            f'<td><img src="block{index}" width="{int(across)}" '
            f'height="{int(across / 340 * DIAGRAM_HEIGHT)}"></td>'
        )
    rows = "".join(f"<tr>{''.join(cells[n : n + 2])}</tr>" for n in range(0, len(cells), 2))
    document.setHtml(
        f"<h2>{escape(title)}</h2><p>{escape(typed)}</p>"
        f'<p align="center"><img src="picture" width="{int(width)}"></p>'
        f"<h3>Answers</h3>{answers_html(solution, headline=True)}"
        f"<h3>Solution steps</h3>{steps_html(solution, links=False)}"
        f"<h3>Free-body diagrams</h3><table>{rows}</table>"
    )
    document.print_(writer)
    if not Path(path).exists() or Path(path).stat().st_size == 0:
        raise OSError(f"{path} could not be written")
