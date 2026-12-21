"""依同一份分析快照輸出中文 PDF 與可篩選的 Excel，僅使用記憶體。"""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path
import re
from threading import BoundedSemaphore
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

LIMITATION = "本報告供教學及初審使用。證據不足需回查原件；未涵蓋的要求、ISO 授權全文及法律適用仍須專業審閱。不同地區、來源、方法或 GWP 的小計不可視為一致基準總量。自訂係數未經官方驗證。"
_slots = BoundedSemaphore(1)


def snapshot(document, profile, findings, carbon, totals, consolidated=()):
    if len(carbon) > 500:
        raise ValueError("請將清冊分為每份不超過 500 列再匯出")
    return {"文件": document[0], "分類": document[1], "日期": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "規則集": "V0.4-B2", "分析方式":dict(consolidated).get("分析方式","本機規則與 Python 驗算"), "企業條件": profile, "解析提示":document[3], "查核": findings,
            "排放": carbon, "小計": totals, "整合分析": list(consolidated)}


def clean(value):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value))


def sheets(report):
    wb = Workbook()
    wb.remove(wb.active)

    def table(name, headers, rows):
        ws = wb.create_sheet(name)
        ws.append(headers)
        for row in rows:
            ws.append([clean(v) if isinstance(v,str) else v for v in row])
            for c in ws[ws.max_row]:
                if isinstance(c.value,str):
                    c.data_type = "s"
                c.alignment = Alignment(wrap_text=True,vertical="top")
        for c in ws[1]:
            c.font = Font(color="FFFFFF",bold=True)
            c.fill = PatternFill("solid",fgColor="17554F")
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
        for i,h in enumerate(headers,1):
            ws.column_dimensions[get_column_letter(i)].width = 58 if h in ("原文","原因","改善與證據要求","官方來源","值","算式") else 22
        return ws

    table("摘要", ["欄位","值"], [(k,report[k]) for k in ("文件","分類","日期","規則集","分析方式")] +
          list(report["企業條件"].items()) + [("解析提示","、".join(report["解析提示"])),("限制",LIMITATION)])
    fields = ("ID","規範","版本","生效","條文","查核項目","狀態","適用性說明","原因","改善與證據要求","官方來源","證據程度","比較","比較來源")
    if report.get("整合分析"):
        table("整合分析", ["欄位","值"], report["整合分析"])
        fields += ("義務性質","來源核對日")
    if report.get("圖像"):
        from openpyxl.drawing.image import Image
        ws = table("原頁圖像",["觀察","原頁","圖像"],[(t,p,"") for t,p,_ in report["圖像"]])
        for row, (_,_,jpeg) in enumerate(report["圖像"],2):
            image = Image(BytesIO(jpeg))
            ratio = min(1,580/image.width,360/image.height)
            image.width, image.height = int(image.width*ratio), int(image.height*ratio)
            ws.row_dimensions[row].height = max(48,image.height*.75+5)
            ws.add_image(image, f"C{row}")
    table("查核結果",fields,([f[k] for k in fields] for f in report["查核"]))
    table("引文",["ID","位置","原文"],((f["ID"],loc,q) for f in report["查核"] for loc,q in f["引文"]))
    fields = list(dict.fromkeys(k for row in report["排放"] for k in row)) or ["位置","狀態"]
    numeric = {"重算 tCO2e","差異 tCO2e","加總 tCO2e","CO2 kg","CH4 kg","N2O kg"}
    table("排放明細",fields,([Decimal(str(row[k])) if k in numeric and row.get(k) is not None else row.get(k)
                           for k in fields] for row in report["排放"]))
    table("分組小計",["邊界／年度／Scope／方法","公噸 CO₂e"],((k,Decimal(v)) for k,v in report["小計"].items()))
    reconciled = []
    for row in report["排放"]:
        if row.get("差異 tCO2e") is not None:
            reported = Decimal(row["原報值"]) / (1000 if row["原報單位"]=="kgCO2e" else 1)
            reconciled.append([row["位置"], Decimal(row["重算 tCO2e"]), reported, None])
    checks = table("差異公式", ["位置","Python 重算 tCO2e","原報 tCO2e","重算減原報 tCO2e"], reconciled)
    for i in range(2, checks.max_row+1):
        checks.cell(i,4,f"=B{i}-C{i}")
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def pdf(report):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph
    if "SustainTC" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("SustainTC",str(Path(__file__).resolve().parents[1]/"assets/fonts/NotoSansTC.ttf")))
    out = BytesIO()
    doc = SimpleDocTemplate(out,pagesize=A4,leftMargin=42,rightMargin=42,topMargin=44,bottomMargin=45,
                            title="Sustainability AI 分析報告")
    story = []
    def line(value, heading=False):
        style = ParagraphStyle("文字",fontName="SustainTC",fontSize=14 if heading else 10,
                               leading=21 if heading else 15,wordWrap="CJK",spaceAfter=5,
                               keepWithNext=heading,textColor=colors.HexColor("#145447" if heading else "#243732"))
        markup = escape(clean(value)).replace("\n","<br/>")
        for digit, symbol in enumerate("₀₁₂₃₄₅₆₇₈₉"):
            markup = markup.replace(symbol, f"<sub>{digit}</sub>")
        story.append(Paragraph(markup,style))
    line("Sustainability AI｜永續與碳管理分析報告",True)
    for label,value in report.get("整合分析", ()):
        line(label,True)
        line(value)
    for title,page,jpeg in report.get("圖像", ()):
        from reportlab.platypus import Image
        line(title+"｜"+page+" 原頁圖像",True)
        image = Image(BytesIO(jpeg))
        image._restrictSize(doc.width, 340)
        story.append(image)
    for k in ("文件","分類","日期","規則集","分析方式"):
        line(f"{k}　{report[k]}")
    line("企業條件與資料限制",True)
    for k,v in report["企業條件"].items():
        line(f"{k}　{v or '待確認'}")
    line(LIMITATION)
    for msg in report["解析提示"]:
        line(msg)
    if not report["查核"]:
        line("本次未執行規範查核。")
    if report["查核"]:
        line("查核摘要",True)
        line("　".join(f"{key} {count} 項" for key,count in Counter(r["狀態"] for r in report["查核"]).items()))
    for r in report["查核"]:
        line(f"{r['ID']}　{r['查核項目']}｜{r['狀態']}",True)
        for k in ("規範","版本","生效","條文","適用性說明","原因","改善與證據要求","官方來源","證據程度","比較","比較來源"):
            line(f"{k}　{r[k] or '未指定／待核'}")
        for loc,quote in r["引文"]:
            line(f"{loc}　{quote}")
        if "來源核對日" in r:
            line(f"{r['義務性質']}　來源核對：{r['來源核對日']}")
    line("碳盤查驗算",True)
    if not report["排放"]:
        line("沒有可供驗算的原始活動量或可核對的小計。")
    for row in report["排放"]:
        line(f"{row['位置']}　{row.get('排放源',row.get('年度',''))}",True)
        for fields in (("組織邊界","地區","年度","Scope","方法"), ("活動數據","活動單位","排放係數代碼","GWP版本"),
                       ("CO2 kg","CH4 kg","N2O kg"), ("原報值","原報單位","重算 tCO2e","差異 tCO2e"),
                       ("Scope 1","Scope 2 市場法","揭露小計","加總 tCO2e","差異"),
                       ("算式","係數驗證","狀態"), ("來源",)):
            content = "　".join(f"{k}：{row[k]}" for k in fields if row.get(k) is not None and row[k]!="")
            if content:
                line(content)
    for k,v in report["小計"].items():
        line(f"{k}　{v} tCO₂e")
    def footer(canvas, doc):
        canvas.setFont("SustainTC",9)
        canvas.drawRightString(A4[0]-42,24,f"Sustainability AI　｜　第 {doc.page} 頁")
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()


def export(report):
    if not _slots.acquire(blocking=False):
        raise ValueError("報告產生中，請稍後重試")
    try:
        return pdf(report), sheets(report)
    finally:
        _slots.release()
