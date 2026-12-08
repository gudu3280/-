#!/bin/bash
# Step2: ONVIF SET 子码流(minor) FrameRateLimit=25 超频实验 (失败自动还原15)
# 用独立cv2连接实测摄像头真实产出, 不受后端现有RTSP连接影响
cd /home/mic-711on/shi_yan_shi_an_qun1/backend
./venv/bin/python - <<'PY'
import hashlib, base64, os, datetime, urllib.request, urllib.error, re, time

MEDIA = "http://192.168.10.17:2020/onvif/service"
USER, PWD = "admin", "Ss3280972048"
RTSP = "rtsp://admin:Ss3280972048@192.168.10.17:554/stream2"

def wsse():
    nonce = os.urandom(16)
    created = datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')
    dig = base64.b64encode(hashlib.sha1(nonce + created.encode() + PWD.encode()).digest()).decode()
    nb = base64.b64encode(nonce).decode()
    return ('<wsse:Security xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd" '
            'xmlns:wsu="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd" SOAP-ENV:mustUnderstand="1">'
            '<wsse:UsernameToken>'
            f'<wsse:Username>{USER}</wsse:Username>'
            '<wsse:Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest">'
            f'{dig}</wsse:Password>'
            '<wsse:Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary">'
            f'{nb}</wsse:Nonce><wsu:Created>{created}</wsu:Created></wsse:UsernameToken></wsse:Security>')

def soap(body):
    env = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:trt="http://www.onvif.org/ver10/media/wsdl" xmlns:tt="http://www.onvif.org/ver10/schema">'
           f'<SOAP-ENV:Header>{wsse()}</SOAP-ENV:Header><SOAP-ENV:Body>{body}</SOAP-ENV:Body></SOAP-ENV:Envelope>')
    req = urllib.request.Request(MEDIA, data=env.encode(), headers={"Content-Type": 'application/soap+xml; charset=utf-8'})
    try:
        return urllib.request.urlopen(req, timeout=8).read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return f"HTTPError{e.code}:" + e.read().decode(errors="replace")
    except Exception as e:
        return f"ERR:{e}"

def set_fps(fps, bitrate=512):
    cfg = ('<trt:Configuration token="minor"><tt:Name>VideoEncoder_2</tt:Name><tt:UseCount>1</tt:UseCount>'
           '<tt:Encoding>H264</tt:Encoding><tt:Resolution><tt:Width>640</tt:Width><tt:Height>480</tt:Height></tt:Resolution>'
           f'<tt:Quality>3</tt:Quality><tt:RateControl><tt:FrameRateLimit>{fps}</tt:FrameRateLimit>'
           f'<tt:EncodingInterval>1</tt:EncodingInterval><tt:BitrateLimit>{bitrate}</tt:BitrateLimit></tt:RateControl>'
           '<tt:H264><tt:GovLength>25</tt:GovLength><tt:H264Profile>Main</tt:H264Profile></tt:H264>'
           '<tt:Multicast><tt:Address><tt:Type>IPv4</tt:Type><tt:IPv4Address>0.0.0.0</tt:IPv4Address></tt:Address>'
           '<tt:Port>0</tt:Port><tt:TTL>0</tt:TTL><tt:AutoStart>false</tt:AutoStart></tt:Multicast>'
           '<tt:SessionTimeout>PT0H1M5S</tt:SessionTimeout></trt:Configuration>')
    return soap(f'<trt:SetVideoEncoderConfiguration>{cfg}<trt:ForcePersistence>true</trt:ForcePersistence></trt:SetVideoEncoderConfiguration>')

def get_frl():
    r = soap('<trt:GetVideoEncoderConfiguration><trt:ConfigurationToken>minor</trt:ConfigurationToken></trt:GetVideoEncoderConfiguration>')
    m = re.search(r'<tt:FrameRateLimit>([^<]+)', r)
    j = re.search(r'"frame_rate":"([^"]+)"', r)
    return (m.group(1) if m else "?", j.group(1) if j else "?")

def measure(sec=6):
    import cv2
    cap = cv2.VideoCapture(RTSP, cv2.CAP_FFMPEG)
    if not cap.isOpened(): return -1
    n = 0; t0 = time.time()
    while time.time() - t0 < sec:
        ok, _ = cap.read()
        if ok: n += 1
    dt = time.time() - t0; cap.release()
    return n / dt if dt else -1

def is_fault(r):
    return ("Fault" in r) or ("HTTPError" in r) or ("ERR:" in r)

print("=== 实验前 ===")
print("  当前FrameRateLimit, frame_rate(json) =", get_frl())
print(f"  实测fps = {measure(5):.1f}")

print("\n=== SET FrameRateLimit=25 ===")
resp = set_fps(25)
if is_fault(resp):
    print("  SET被拒绝(FAULT):", re.sub(r'\s+', ' ', resp)[:500])
else:
    print("  SET响应OK(无fault)")
time.sleep(4)
after = get_frl()
print("  SET后 FrameRateLimit, frame_rate =", after)
fps25 = measure(6)
print(f"  SET后实测fps = {fps25:.1f}")

frl_num = int(after[0]) if after[0].isdigit() else 0
success = (frl_num >= 20) and (fps25 >= 19.0)
if success:
    print(f"\nRESULT: 超频成功! FrameRateLimit={after[0]} 实测={fps25:.1f}fps -> 需重启后端接管新帧率")
else:
    print("\n=== 未达预期(被钳制/无提升), 还原为15fps ===")
    r2 = set_fps(15)
    print("  还原SET:", "FAULT" if is_fault(r2) else "OK")
    time.sleep(4)
    print("  还原后 FrameRateLimit, frame_rate =", get_frl())
    print(f"  还原后实测fps = {measure(5):.1f}")
    print("RESULT: 摄像头硬上限15fps, ONVIF超频无效, 已还原为15")
print("=== SETFPS_DONE ===")
PY
