#!/bin/bash
# 192.168.10.11 第二轮只读探测: GetVideoEncoderConfigurations(列表) + Options(帧率允许范围) + 设备信息原文
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
DB=$RROOT/backend/data/detection.db
CAM=192.168.10.11

CRED=$(python3 -c "
import sqlite3
c = sqlite3.connect('$DB')
r = c.execute(\"SELECT rtsp_url FROM camera_configs WHERE rtsp_url LIKE '%$CAM%'\").fetchone()
print(r[0] if r else '')
" | sed -nE 's#rtsp://([^@]+)@.*#\1#p')
CAMUSER=$(echo "$CRED" | cut -d: -f1)
CAMPWD=$(echo "$CRED" | cut -d: -f2-)

$RROOT/backend/venv/bin/python - "$CAMUSER" "$CAMPWD" "$CAM" <<'PYEOF'
import sys, os, re, hashlib, base64, datetime, urllib.request, urllib.error
user, pwd, host = sys.argv[1], sys.argv[2], sys.argv[3]
DEV = f"http://{host}/onvif/device_service"
MEDIA = f"http://{host}:2020/onvif/service"

def wsse():
    nonce = os.urandom(16)
    created = datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')
    dig = base64.b64encode(hashlib.sha1(nonce + created.encode() + pwd.encode()).digest()).decode()
    nb = base64.b64encode(nonce).decode()
    return ('<wsse:Security xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd" '
            'xmlns:wsu="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd">'
            f'<wsse:UsernameToken><wsse:Username>{user}</wsse:Username>'
            '<wsse:Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest">'
            f'{dig}</wsse:Password>'
            f'<wsse:Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary">{nb}</wsse:Nonce>'
            f'<wsu:Created>{created}</wsu:Created></wsse:UsernameToken></wsse:Security>')

def soap(url, body):
    env = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:tds="http://www.onvif.org/ver10/device/wsdl" '
           'xmlns:trt="http://www.onvif.org/ver10/media/wsdl" '
           'xmlns:tt="http://www.onvif.org/ver10/schema">'
           f'<SOAP-ENV:Header>{wsse()}</SOAP-ENV:Header>'
           f'<SOAP-ENV:Body>{body}</SOAP-ENV:Body></SOAP-ENV:Envelope>')
    req = urllib.request.Request(url, data=env.encode(),
        headers={"Content-Type": "application/soap+xml; charset=utf-8"})
    try:
        return urllib.request.urlopen(req, timeout=8).read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return f"__HTTP{e.code}__ " + e.read().decode(errors="replace")
    except Exception as e:
        return f"__ERR__ {e}"

NS = r"(?:[\w]+:)?"  # 命名空间前缀无关

def body(r):
    return r.split("Envelope", 1)[-1] if "Envelope" in r else r

print("=== A. GetDeviceInformation 关键字段 ===")
r = soap(DEV, '<tds:GetDeviceInformation/>')
open('/tmp/_devinfo.xml','w').write(r)
b = re.sub(r"\s+", " ", body(r))
print(b[:900])
print("")

print("=== B. GetVideoEncoderConfigurations (全部编码器配置) ===")
r = soap(MEDIA, '<trt:GetVideoEncoderConfigurations/>')
open('/tmp/_veccfgs.xml','w').write(r)
cfgs = re.findall(rf"<{NS}VideoEncoderConfiguration\b[^>]*>(.*?)</{NS}VideoEncoderConfiguration>", r, re.S)
print(f"共 {len(cfgs)} 个配置")
if not cfgs:
    print("[dump body 前1200字符]", re.sub(r"\s+", " ", body(r))[:1200])
for i, c in enumerate(cfgs):
    tok = re.search(rf'<{NS}token>([^<]*)|token="([^"]*)"', c)
    tok = (tok.group(1) or tok.group(2)) if tok else '?'
    enc = re.search(rf"<{NS}Encoding>([^<]*)", c)
    w = re.search(rf"<{NS}Width>(\d+)", c); h = re.search(rf"<{NS}Height>(\d+)", c)
    fr = re.search(rf"<{NS}FrameRateLimit>([\d.]+)", c)
    ql = re.search(rf"<{NS}Quality>([\d.]+)", c)
    print(f"  [{i}] token={tok} enc={enc.group(1) if enc else '?'} "
          f"res={w.group(1) if w else '?'}x{h.group(1) if h else '?'} "
          f"FrameRateLimit={fr.group(1) if fr else '?'} quality={ql.group(1) if ql else '?'}")
print("")

print("=== C. 每个配置的 GetVideoEncoderConfigurationOptions ===")
for i, c in enumerate(cfgs):
    tok = re.search(rf'<{NS}token>([^<]*)|token="([^"]*)"', c)
    tok = (tok.group(1) or tok.group(2)) if tok else None
    if not tok: continue
    r2 = soap(MEDIA,
        f'<trt:GetVideoEncoderConfigurationOptions>'
        f'<trt:ConfigurationToken>{tok}</trt:ConfigurationToken>'
        f'</trt:GetVideoEncoderConfigurationOptions>')
    open(f'/tmp/_opts_{i}.xml','w').write(r2)
    print(f"--- options for token={tok} ---")
    if r2.startswith("__"):
        print("  ", re.sub(r"\s+", " ", r2)[:300]); continue
    frmax = re.search(rf"<{NS}FrameRateMax>([\d.]+)", r2)
    frmin = re.search(rf"<{NS}FrameRateMin>([\d.]+)", r2)
    print(f"  FrameRateMin={frmin.group(1) if frmin else '-'}  FrameRateMax={frmax.group(1) if frmax else '-'}")
    res = re.findall(rf"<{NS}ResolutionsAvailable>\s*<{NS}Width>(\d+)</{NS}Width>\s*<{NS}Height>(\d+)</{NS}Height>", r2)
    if res: print("  可选分辨率:", res)
    m = re.search(rf"(.{{80}}FrameRate.{{200}})", r2, re.S)
    if m: print("  帧率上下文:", re.sub(r"\s+", " ", m.group(1)))
PYEOF
echo ""
echo "=== done ==="
