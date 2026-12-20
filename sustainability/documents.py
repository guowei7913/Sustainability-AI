"""只擷取文字；所有位置均指向來源內的實際頁面或欄位。"""
from io import BytesIO
from zipfile import ZipFile
import re

from bs4 import BeautifulSoup
from docx import Document
from openpyxl import load_workbook
import pypdfium2 as pdfium

from .public_web import LIMIT


def extract(data, mime=""):
    if len(data) > LIMIT:
        raise ValueError("文件超過 24 MiB")
    rows, warnings = [], []
    size = 0

    def add(loc, value):
        nonlocal size
        value = str(value).strip()
        if value:
            size += len(value)
            if size > 2000000 or len(rows) >= 30000:
                raise ValueError("文字量或位置數超過限制")
            rows.append((loc, value))

    if data.startswith(b"%PDF-"):
        pdf = pdfium.PdfDocument(data)
        if len(pdf) > 500:
            raise ValueError("超過 500 頁")
        for i, page in enumerate(pdf, 1):
            text = page.get_textpage().get_text_bounded()
            if len(re.findall(r"[^\W_]", text)) < 5:
                warnings.append(f"第 {i} 頁可擷取文字不足，請核對原頁或文字層")
            else:
                add(f"第 {i} 頁", text)
            page.close()
        pdf.close()
    elif data.startswith(b"PK"):
        with ZipFile(BytesIO(data)) as z:
            entries = z.infolist()
            if len(entries) > 3000 or sum(e.file_size for e in entries) > 64 * 1024**2:
                raise ValueError("封裝展開量超過限制")
            if any("vbaproject" in e.filename.lower() for e in entries):
                raise ValueError("不接受巨集文件")
            names = set(z.namelist())
        if "word/document.xml" in names:
            doc = Document(BytesIO(data))
            for i, p in enumerate(doc.paragraphs, 1):
                add(f"段落 {i}", p.text)
            for n, table in enumerate(doc.tables, 1):
                for r, row in enumerate(table.rows, 1):
                    for c, cell in enumerate(row.cells, 1):
                        add(f"表 {n} 列 {r} 欄 {c}", cell.text)
        elif "xl/workbook.xml" in names:
            book = load_workbook(BytesIO(data), read_only=True, data_only=True, keep_links=False)
            for sheet in book:
                if (sheet.max_row or 0) * (sheet.max_column or 0) > 300000:
                    raise ValueError("工作表範圍過大")
                for row in sheet.rows:
                    for cell in row:
                        if cell.value is not None:
                            add(f"{sheet.title}!{cell.coordinate}", cell.value)
            book.close()
        else:
            raise ValueError("未知的 Office 格式")
    elif "html" in mime.lower():
        soup = BeautifulSoup(data, "html.parser")
        for tag in soup(["script", "style", "template", "noscript"]):
            tag.decompose()
        for i, line in enumerate(soup.stripped_strings, 1):
            add(f"網頁片段 {i}", line)
    else:
        raise ValueError("不支援此內容格式")
    if not rows:
        raise ValueError("沒有可可靠擷取的文字，請提供文字版或先進行 OCR")
    return rows, warnings
