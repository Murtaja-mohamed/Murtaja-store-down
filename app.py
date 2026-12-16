import ipaddress, shutil, socket, tempfile, time, uuid
from pathlib import Path
from urllib.parse import urlparse
from flask import Flask, request, jsonify, send_file, abort
import yt_dlp

app = Flask(__name__)
ROOT = Path(tempfile.gettempdir()) / "murtaja"
ROOT.mkdir(exist_ok=True)

def is_public(url):
    """يمنع استخدام الخادم للوصول إلى الشبكة الداخلية"""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        return all(ipaddress.ip_address(i[4][0]).is_global
                   for i in socket.getaddrinfo(p.hostname, None))
    except (OSError, ValueError):
        return False

def cleanup():
    for d in ROOT.iterdir():
        if time.time() - d.stat().st_mtime > 3600:
            shutil.rmtree(d, ignore_errors=True)

@app.get("/")
def home():
    return send_file(Path(__file__).parent / "index.html")

@app.get("/manifest.webmanifest")
def manifest():
    r = jsonify(name="المرتجى إستور", short_name="المرتجى", start_url="/", scope="/",
                share_target={"action": "/", "method": "GET",
                              "params": {"title": "title", "text": "text", "url": "url"}},
                display="standalone", lang="ar", dir="rtl",
                background_color="#07112a", theme_color="#07112a",
                icons=[{"src": "/icon.png", "sizes": "512x512", "type": "image/png"}])
    r.mimetype = "application/manifest+json"
    return r

@app.get("/icon.png")
def icon():
    return send_file(Path(__file__).parent / "icon.png")

@app.get("/logo.png")
def logo():
    return send_file(Path(__file__).parent / "logo.png")

@app.post("/api/preview")
def preview():
    url = str((request.get_json(silent=True) or {}).get("url", "")).strip()
    if not is_public(url):
        return jsonify(error="الرابط غير صحيح"), 400
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "noplaylist": True,
                               "extract_flat": "in_playlist"}) as y:
            i = y.extract_info(url, download=False)
    except Exception as e:
        app.logger.warning(e)
        return jsonify(error="تعذّرت المعاينة، ويمكنك تجربة التنزيل"), 422
    thumbs = i.get("thumbnails") or [{}]
    return jsonify(title=i.get("title"), thumbnail=i.get("thumbnail") or thumbs[-1].get("url"),
                   duration=i.get("duration"), uploader=i.get("uploader"))

@app.post("/api/prepare")
def prepare():
    data = request.get_json(silent=True) or {}
    url = str(data.get("url", "")).strip()
    if not is_public(url):
        return jsonify(error="الرابط غير صحيح. انسخه كاملاً ويبدأ بـ https"), 400
    cleanup()
    job = uuid.uuid4().hex
    folder = ROOT / job
    folder.mkdir()
    opts = {"outtmpl": str(folder / "%(title).60B.%(ext)s"), "noplaylist": True,
            "quiet": True, "max_filesize": 500 * 1024 * 1024}
    if data.get("type") == "audio":
        opts.update(format="ba/b", postprocessors=[
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}])
    else:
        # نتجنب نسخة تيك توك ذات العلامة المائية (format_id=download)
        opts.update(format="bv*[format_id!=download]+ba/b[format_id!=download]",
                    format_sort=["vcodec:h264", "res", "ext:mp4:m4a"],
                    merge_output_format="mp4")
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            y.download([url])
        if not any(folder.iterdir()):
            raise ValueError("empty")
    except Exception as e:
        app.logger.warning(e)
        shutil.rmtree(folder, ignore_errors=True)
        return jsonify(error="تعذّر التنزيل. تأكد أن الرابط عام وأن الملف أقل من 500 ميجا"), 422
    return jsonify(file=f"/api/file/{job}")

@app.get("/api/file/<job>")
def get_file(job):
    if not job.isalnum() or not (ROOT / job).is_dir():
        abort(404)
    f = max((ROOT / job).iterdir(), key=lambda x: x.stat().st_size)
    return send_file(f, as_attachment=True, download_name=f.name)

if __name__ == "__main__":
    app.run(port=5000)
