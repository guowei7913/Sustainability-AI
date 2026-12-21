"""以短命子程序限制單次下載及解析的總時間，資料透過管線傳遞。"""
import hashlib
import json
import subprocess
from threading import BoundedSemaphore
import sys

from .public_web import fetch


_slots = BoundedSemaphore(2)


def run(mode, source, data=b""):
    if not _slots.acquire(blocking=False):
        raise ValueError("文件處理中，請稍後重試")
    try:
        return _run(mode, source, data)
    finally:
        _slots.release()


def _run(mode, source, data):
    try:
        proc = subprocess.run([sys.executable, "-m", "sustainability.worker",
                               mode, source], input=data, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("處理超過 30 秒，請縮小檔案後重試") from exc
    if proc.returncode:
        raise ValueError("來源無法讀取或格式無效")
    result = json.loads(proc.stdout)
    if "error" in result:
        raise ValueError(result["error"])
    return result


def main():
    if sys.platform.startswith("linux"):
        import os
        import resource
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        limit = 1536 * 1024**2
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        if hard != resource.RLIM_INFINITY:
            limit = min(limit, hard)
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    from .documents import extract
    mode, source = sys.argv[1:]
    if mode == "visual":
        import base64
        from io import BytesIO
        import pypdfium2 as pdfium
        data = sys.stdin.buffer.read(24 * 1024**2 + 1)
        if len(data) > 24 * 1024**2:
            raise ValueError("文件過大")
        doc = pdfium.PdfDocument(data)
        page_no, box = json.loads(source)
        if not 1 <= page_no <= len(doc) or not (len(box)==4 and all(type(n) is int and 0<=n<=1000 for n in box)):
            raise ValueError("圖像位置無效")
        page = doc[page_no-1]
        image = page.render(scale=min(2, 1600/max(page.get_size()))).to_pil().convert("RGB")
        top,left,bottom,right = box
        image = image.crop((left*image.width//1000, top*image.height//1000,
                            right*image.width//1000, bottom*image.height//1000))
        if min(image.size)<12 or image.convert("L").getextrema()[0]>=245:
            raise ValueError("圖像範圍無可核對內容")
        out = BytesIO()
        image.save(out,format="JPEG",quality=86)
        return {"jpeg":base64.b64encode(out.getvalue()).decode("ascii")}
    if mode == "file":
        data, mime = sys.stdin.buffer.read(), ""
    else:
        data, source, mime = fetch(source)
    if mode == "check":
        return {"hash": hashlib.sha256(data).hexdigest(), "source": source}
    coverage = {}
    rows, warnings = extract(data, mime, coverage)
    return {"rows": rows, "warnings": warnings, "source": source, "coverage": coverage}


if __name__ == "__main__":
    try:
        result = main()
    except ValueError as exc:
        result = {"error": str(exc)[:180]}
    except Exception:
        result = {"error": "來源連線失敗或文件無法解析"}
    print(json.dumps(result))
