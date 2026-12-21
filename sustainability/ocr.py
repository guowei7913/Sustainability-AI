"""以有界的頁面影像執行本機 OCR；原件與影像只經過記憶體。"""
from io import BytesIO
import asyncio
import os
import shutil
import subprocess


async def windows_text(data):
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    try:
        writer.write_bytes(data)
        await writer.store_async()
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()
        try:
            engine = OcrEngine.try_create_from_user_profile_languages()
            if not engine:
                return ""
            result = await engine.recognize_async(bitmap)
            return "\n".join(line.text for line in result.lines)
        finally:
            bitmap.close()
    finally:
        writer.detach_stream()
        writer.close()
        stream.close()


def recover(page, allow_ocr):
    width, height = page.get_size()
    if min(width, height) <= 0:
        return "", "未辨識"
    bitmap = page.render(scale=min(2.5, 2200 / max(width, height)))
    try:
        image = bitmap.to_pil().convert("L")
    finally:
        bitmap.close()
    if image.getextrema()[0] >= 250:
        return "", "空白"
    if not allow_ocr:
        return "", "未辨識"
    png = BytesIO()
    image.save(png, format="PNG")
    try:
        if os.name == "nt":
            text = asyncio.run(asyncio.wait_for(windows_text(png.getvalue()), 10))
        elif shutil.which("tesseract"):
            proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "chi_tra+eng", "--psm", "3"],
                                  input=png.getvalue(), capture_output=True, timeout=10)
            text = proc.stdout.decode("utf-8", errors="replace").strip() if proc.returncode == 0 else ""
        else:
            text = ""
    except (ImportError, OSError, subprocess.TimeoutExpired):
        return "", "未辨識"
    return (text, "OCR") if len(text) >= 8 else ("", "未辨識")
