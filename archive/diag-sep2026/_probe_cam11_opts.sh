#!/bin/bash
# 192.168.10.11 第三轮只读探测: GetVideoEncoderConfigurationOptions(token=main/minor) 拿帧率允许范围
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

def soap(body):
    env = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:trt="http://www.onvif.org/ver10/media/wsdl" '
           'xmlns:tt="http://www.onvif.org/ver10/schema">'
           f'<SOAP-ENV:Header>{wsse()}</SOAP-ENV:Header>'
           f'<SOAP-ENV:Body>{body}</SOAP-ENV:Body></SOAP-ENV:Envelope>')
    req = urllib.request.Request(MEDIA, data=env.encode(),
        headers={"Content-Type": "application/soap+xml; charset=utf-8"})
    try:
        return urllib.request.urlopen(req, timeout=8).read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return f"__HTTP{e.code}__ " + e.read().decode(errors="replace")
    except Exception as e:
        return f"__ERR__ {e}"

for tok in ("main", "minor"):
    print(f"===== Options(token={tok}) =====")
    r = soap(f'<trt:GetVideoEncoderConfigurationOptions>'
             f'<trt:ConfigurationToken>{tok}</trt:ConfigurationToken>'
             f'</trt:GetVideoEncoderConfigurationOptions>')
    open(f'/tmp/_cam11_opts_{tok}.xml', 'w').write(r)
    if r.startswith("__"):
        print("  ", re.sub(r"\s+", " ", r)[:400]); continue
    # 帧率能力
    frmax = re.search(r"FrameRateMax>([\d.]+)", r)
    frmin = re.search(r"FrameRateMin>([\d.]+)", r)
    print(f"  FrameRateMin={frmin.group(1) if frmin else '-'}  FrameRateMax={frmax.group(1) if frmax else '-'}")
    # 帧率上下文原文
    for m in re.finditer(r".{60}FrameRate.{140}", r, re.S):
        print("  ctx:", re.sub(r"\s+", " ", m.group(0)))
    # 分辨率可选列表
    res = re.findall(r"Width>(\d+)</[\w:]*Width>\s*<[\w:]*Height>(\d+)", r)
    print("  可选分辨率:", res)
    print("")
PYEOF
echo "=== done ==="
