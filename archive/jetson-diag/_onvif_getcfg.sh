#!/bin/bash
# Step1: GET 子码流(minor)完整原始编码器配置, dump 原始XML(看精确前缀+字段, 作为还原备份)
cd /home/mic-711on/shi_yan_shi_an_qun1/backend
./venv/bin/python - <<'PY'
import hashlib, base64, os, datetime, urllib.request, urllib.error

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

def soap(body):
    env = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:trt="http://www.onvif.org/ver10/media/wsdl" '
           'xmlns:tt="http://www.onvif.org/ver10/schema">'
           f'<SOAP-ENV:Header>{wsse()}</SOAP-ENV:Header>'
           f'<SOAP-ENV:Body>{body}</SOAP-ENV:Body></SOAP-ENV:Envelope>')
    req = urllib.request.Request(MEDIA, data=env.encode(),
        headers={"Content-Type": 'application/soap+xml; charset=utf-8'})
    try:
        return urllib.request.urlopen(req, timeout=8).read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return f"HTTPError{e.code}:" + e.read().decode(errors="replace")
    except Exception as e:
        return f"ERR:{e}"

print("=== GET 子码流(minor) 编码器配置 原始XML ===")
r = soap('<trt:GetVideoEncoderConfiguration><trt:ConfigurationToken>minor</trt:ConfigurationToken></trt:GetVideoEncoderConfiguration>')
print("原始长度=", len(r))
# 保存到 /tmp 供后续 SET 复用
open("/tmp/hik_minor_cfg.xml", "w").write(r)
print("已存 /tmp/hik_minor_cfg.xml")
print("--- RAW ---")
print(r)
print("=== GET_MINOR_DONE ===")
PY
