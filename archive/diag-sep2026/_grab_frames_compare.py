"""画质链路取证: 从域名/IP各拉 snapshot 与 MJPEG 帧各一, 解析分辨率/大小, 判定隧道是否压缩图像"""
import urllib.request, ssl, io, struct, hashlib

CID = "078fa2e9"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
ctx = ssl.create_default_context()

def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.read()

def jpeg_size(data):
    """解析 JPEG SOF 段取分辨率"""
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1; continue
        marker = data[i+1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3):
            h, w = struct.unpack(">HH", data[i+5:i+9])
            return w, h
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2; continue
        seglen = struct.unpack(">H", data[i+2:i+4])[0]
        i += 2 + seglen
    return None, None

def grab_mjpeg_frame(url, timeout=15):
    """从 MJPEG multipart 流抓第一个完整 JPEG 帧"""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        buf = b""
        end = time_budget = None
        import time
        t0 = time.time()
        while time.time() - t0 < 10:
            chunk = r.read(8192)
            if not chunk: break
            buf += chunk
            i = buf.find(b"\xff\xd8")
            if i < 0: continue
            j = buf.find(b"\xff\xd9", i + 2)
            if j < 0: continue
            return buf[i:j+2]
        return None

targets = [
    ("snapshot", f"https://lab2.chegjiaxi.xyz/api/camera/{CID}/snapshot", "dom_snap.jpg"),
    ("snapshot", f"http://192.168.10.36/api/camera/{CID}/snapshot", "ip_snap.jpg"),
    ("mjpeg-frame", f"https://lab2.chegjiaxi.xyz/api/camera/{CID}/mjpeg", "dom_mjpeg.jpg"),
    ("mjpeg-frame", f"http://192.168.10.36/api/camera/{CID}/mjpeg", "ip_mjpeg.jpg"),
]

print(f"{'来源':<14}{'分辨率':<12}{'大小':<10}{'MD5前8':<10}")
for kind, url, fname in targets:
    try:
        data = grab_mjpeg_frame(url) if kind == "mjpeg-frame" else fetch(url)
        if not data:
            print(f"{fname:<14} 抓取失败"); continue
        w, h = jpeg_size(data)
        md5 = hashlib.md5(data).hexdigest()[:8]
        open(rf"artifacts\tmp\{fname}", "wb").write(data)
        print(f"{fname:<14}{str(w)+'x'+str(h):<12}{len(data)//1024}KB{'':<4}{md5:<10}")
    except Exception as e:
        print(f"{fname:<14} ERR: {repr(e)[:80]}")
