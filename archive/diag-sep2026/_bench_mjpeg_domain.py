"""域名全链路 MJPEG 基准: 本地(公网经Cloudflare隧道)拉流统计帧率/帧间隔, 与局域网基线对比"""
import urllib.request, time, ssl

URL = "https://lab2.chegjiaxi.xyz/api/camera/078fa2e9/mjpeg"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

ctx = ssl.create_default_context()
req = urllib.request.Request(URL, headers={"User-Agent": UA, "Accept": "*/*"})

t0 = time.time(); n = 0; gaps = []; sizes = []; last = None; buf = b""
try:
    with urllib.request.urlopen(req, timeout=40, context=ctx) as r:
        print("HTTP", r.status, "| content-type:", r.headers.get("Content-Type"))
        first_byte = None
        while time.time() - t0 < 20:
            chunk = r.read(4096)
            if first_byte is None and chunk:
                first_byte = time.time()
                print(f"TTFB(首字节): {(first_byte-t0)*1000:.0f}ms")
            if not chunk:
                break
            buf += chunk
            while True:
                i = buf.find(b"\xff\xd8")
                if i < 0:
                    buf = buf[-1:] if len(buf) > 1 else buf
                    break
                j = buf.find(b"\xff\xd9", i + 2)
                if j < 0:
                    buf = buf[i:]
                    break
                now = time.time()
                if last is not None:
                    gaps.append(now - last)
                sizes.append(j + 2 - i)
                buf = buf[j+2:]
                last = now
                n += 1
except Exception as e:
    print("stream err:", repr(e))

dt = time.time() - t0
if gaps:
    g = sorted(gaps)
    stuck = sum(1 for x in g if x > 0.5)
    print(f"[DOMAIN] frames={n} dur={dt:.1f}s avg_fps={n/dt:.2f}")
    print(f"[DOMAIN] gap_p50={g[len(g)//2]*1000:.0f}ms gap_p95={g[int(len(g)*0.95)]*1000:.0f}ms "
          f"gap_max={max(g)*1000:.0f}ms 停顿>500ms次数={stuck}")
    print(f"[DOMAIN] frame_avg={sum(sizes)/len(sizes)/1024:.1f}KB "
          f"带宽≈{sum(sizes)*8/dt/1e6:.1f}Mbps")
else:
    print(f"[DOMAIN] frames={n} dur={dt:.1f}s (无完整帧)")
