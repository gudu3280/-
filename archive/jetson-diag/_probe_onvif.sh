#!/bin/bash
# ONVIF 只读探测v2: dump GetProfiles 原始响应, 解析内嵌编码器配置(帧率/分辨率/配置token)
cd /home/mic-711on/shi_yan_shi_an_qun1/backend
./venv/bin/python - <<'PY'
import hashlib, base64, os, datetime, urllib.request, urllib.error, re

MEDIA = "http://192.168.10.17:2020/onvif/service"
USER, PWD = "admin", "Ss3280972048"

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
            f'{nb}</wsse:Nonce>'
            f'<wsu:Created>{created}</wsu:Created>'
            '</wsse:UsernameToken></wsse:Security>')

def soap(body, action=None):
    env = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:trt="http://www.onvif.org/ver10/media/wsdl" '
           'xmlns:tt="http://www.onvif.org/ver10/schema">'
           f'<SOAP-ENV:Header>{wsse()}</SOAP-ENV:Header>'
           f'<SOAP-ENV:Body>{body}</SOAP-ENV:Body></SOAP-ENV:Envelope>')
    h = {"Content-Type": 'application/soap+xml; charset=utf-8'}
    if action: h["SOAPAction"] = action
    req = urllib.request.Request(MEDIA, data=env.encode(), headers=h)
    try:
        return urllib.request.urlopen(req, timeout=8).read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return f"HTTPError{e.code}:" + e.read().decode(errors="replace")
    except Exception as e:
        return f"ERR:{e}"

def strip_ns(s):
    s = re.sub(r'<\?xml.*?\?>', '', s)
    s = re.sub(r'\sxmlns(:\w+)?="[^"]*"', '', s)
    s = re.sub(r'<(/?)\w+:', r'<\1', s)   # 去掉标签的 tt:/trt: 前缀
    return s

print("=== 1) GetProfiles 原始(去命名空间, 截取) ===")
r = soap("<trt:GetProfiles/>")
if "HTTPError" in r or "ERR:" in r:
    print("  失败:", r[:400]); raise SystemExit
clean = strip_ns(r)
print("  原始长度=", len(clean))
print("  DUMP>>>", clean[:1600])
# 提取每个 Profile 段 (兼容 <Profile 与 <Profiles 复数写法)
profs = re.split(r'<Profiles?[ >]', clean)
for seg in profs[1:]:
    tok = re.search(r'token="([^"]+)"', seg)
    vtok = re.search(r'<VideoEncoderConfiguration[^>]*token="([^"]+)"', seg)
    enc = re.search(r'<Encoding>([^<]+)', seg)
    w = re.search(r'<Width>([^<]+)', seg); h = re.search(r'<Height>([^<]+)', seg)
    frl = re.search(r'<FrameRateLimit>([^<]+)', seg)
    fr = re.search(r'<FrameRate>([^<]+)', seg)
    br = re.search(r'<BitrateLimit>([^<]+)', seg)
    gov = re.search(r'<GovLength>([^<]+)', seg)
    print(f"\n  Profile token={tok.group(1) if tok else '?'}")
    print(f"    编码器配置token={vtok.group(1) if vtok else '?'}")
    print(f"    编码={enc.group(1) if enc else '?'} 分辨率={w.group(1) if w else '?'}x{h.group(1) if h else '?'}")
    print(f"    帧率FrameRateLimit={frl.group(1) if frl else '?'}  FrameRate={fr.group(1) if fr else '-'}")
    print(f"    码率上限={br.group(1) if br else '?'} GOP={gov.group(1) if gov else '?'}")

print("\n=== 2) 子码流(profile_2)编码器能力上限 ===")
# 先取 profile_2 的编码器配置 token
seg2 = [s for s in profs[1:] if 'token="profile_2"' in s]
vtok2 = None
if seg2:
    m = re.search(r'<VideoEncoderConfiguration[^>]*token="([^"]+)"', seg2[0])
    vtok2 = m.group(1) if m else None
print("  profile_2 编码器token=", vtok2)
for tk in filter(None, [vtok2]):
    ro = soap(f'<trt:GetVideoEncoderConfigurationOptions><trt:ConfigurationToken>{tk}</trt:ConfigurationToken><trt:ProfileToken>profile_2</trt:ProfileToken></trt:GetVideoEncoderConfigurationOptions>')
    co = strip_ns(ro)
    frange = re.findall(r'<FrameRateRange><Min>([^<]+)</Min><Max>([^<]+)</Max>', co)
    resl = re.findall(r'<Width>([^<]+)</Width><Height>([^<]+)</Height>', co)
    print("  帧率范围(Min,Max)=", frange)
    print("  可选分辨率=", resl[:12])
    if "HTTPError" in ro or "ERR:" in ro or "Fault" in ro:
        print("  Options失败:", co[:400])
print("\n=== ONVIF_PROBE_DONE ===")
PY
