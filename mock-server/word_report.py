"""Render the case's reconciled metrics and the workflow model's text into editable Word."""

from io import BytesIO
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


def fonts(style, size, bold=False):
    style.font.name = "PingFang SC"
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)
    fonts = style.element.get_or_add_rPr().rFonts
    fonts.set(qn("w:eastAsia"), "PingFang SC")
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme"):
        fonts.attrib.pop(qn(attr), None)


def make_doc(data, model, report_id):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(1.85), Cm(1.75)
    sec.header_distance, sec.footer_distance = Cm(0.7), Cm(0.8)
    for name, size, bold in [
        ("Normal", 10.5, False),
        ("Heading 1", 15, True),
        ("Heading 2", 12, True),
        ("Title", 23, True),
    ]:
        style = doc.styles[name]
        fonts(style, size, bold)
        style.paragraph_format.space_after = Pt(4)
        if name.startswith("Heading"):
            style.paragraph_format.space_before = Pt(8)
        if name == "Normal":
            style.paragraph_format.line_spacing = 1.2
    title = (
        "华南退货率上升原因分析报告"
        if data["evidence_ready"]
        else "华南退货率上升阶段报告"
    )
    doc.core_properties.title = title
    doc.core_properties.author = "零售经营分析 · 合成试验"
    doc.add_paragraph(title, "Title")
    doc.add_paragraph(
        f'{report_id}　|　数据快照 {data["as_of"]}　|　收件人　华南区域经理、售后负责人'
    )
    baseline, current = data["periods"]["baseline"], data["periods"]["current"]
    doc.add_heading("例会问题与本次结论", 1)
    doc.add_paragraph(
        "对比 11 月 9 日和 11 月 16 日开始的两个自然周。华南退货率由 36/600（6.00%）升至 66/660（10.00%），增加 4.00 个百分点。"
    )
    doc.add_paragraph(model["finding"])
    doc.add_heading("退货主原因对涨幅的贡献", 1)
    table = doc.add_table(rows=0, cols=4)
    table.style = "Table Grid"
    table.autofit = False
    widths = [4.0, 4.3, 4.3, 4.0]
    for c, w in zip(table.columns, widths):
        c.width = Cm(w)
    edges = OxmlElement("w:tblBorders")
    for axis in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement("w:" + axis)
        for k, v in [("val", "single"), ("sz", "4"), ("color", "D9D9D9")]:
            el.set(qn("w:" + k), v)
        edges.append(el)
    table._tbl.tblPr.append(edges)
    rows = [
        [
            "主原因",
            f'基线周 {baseline["orders"]} 单',
            f'本周 {current["orders"]} 单',
            "贡献（百分点）",
        ]
    ]
    for row in data["reason_rate_pp"]:
        rows.append(
            [
                row["reason"],
                str(row["baseline_count"]),
                str(row["current_count"]),
                f'{row["delta_pp"]:+.2f}',
            ]
        )
    rows.append(
        [
            "全部退货",
            str(baseline["returns"]),
            str(current["returns"]),
            f'{data["delta_pp"]:+.2f}',
        ]
    )
    for idx, line in enumerate(rows):
        cells = table.add_row().cells
        for j, (cell, label) in enumerate(zip(cells, line)):
            cell.width = Cm(widths[j])
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.alignment = (
                WD_ALIGN_PARAGRAPH.LEFT if not j else WD_ALIGN_PARAGRAPH.RIGHT
            )
            run = p.add_run(label)
            run.bold = idx in (0, len(rows) - 1)
            if idx == 0:
                fill = OxmlElement("w:shd")
                fill.set(qn("w:fill"), "DCEAF1")
                cell._tc.get_or_add_tcPr().append(fill)
    doc.add_paragraph(
        f'基线周编码覆盖率 {baseline["coded_pct"]:.2f}%，本周 {current["coded_pct"]:.2f}%。每单只计一个主原因。单类贡献为该类本周退货数÷660 减去基线周退货数÷600，再乘 100。分类值四舍五入至两位小数。'
    )
    doc.add_heading("调查解释与边界", 1)
    doc.add_paragraph(model["explanation"])
    doc.add_paragraph(model["caveat"])
    doc.add_paragraph(
        "例会走访提到尺码问题，现有登记和复测尚不能量化这一线索。商品功能分类覆盖多种问题，工单抽样和门店复测只支持对应批次存在具体异常现象。"
    )
    if data["evidence_ready"]:
        doc.add_page_break()
        doc.add_heading("核对原始记录", 1)
        doc.add_paragraph(
            "以下为本次模型引用的 CRM 工单与门店现场记录。可按编号回查来源，核实受影响商品及适用范围。"
        )
        by_id = {s["id"]: s for s in data["sources"]}
        for key in model["evidence_ids"]:
            row = by_id[key]
            p = doc.add_paragraph()
            p.add_run(key + "　" + row["kind"] + "　").bold = True
            p.add_run(row["text"])
    else:
        doc.add_paragraph(
            "本次可查来源　"
            + "、".join(s["id"] for s in data["sources"])
            + "。独立门店复测尚未入库。"
        )
    doc.add_heading("下一步验证", 1)
    doc.add_paragraph(model["next_step"])
    doc.add_paragraph(
        "口径依据　零售退货原因分析口径，编号 RET-ANALYSIS-2026-V1。分析使用合成经营和售后资料。"
    )
    foot = sec.footer.paragraphs[0]
    foot.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    foot.add_run(report_id + "　|　")
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    foot._p.append(fld)
    b = BytesIO()
    doc.save(b)
    return b.getvalue()
