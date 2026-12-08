#!/bin/bash
# 调试海康 ISAPI 访问: 抓原始响应+HTTP状态, 定位正确端口/认证方式
CAM=192.168.10.17
AUTH='admin:Ss3280972048'

echo "=== A) port80 /ISAPI/System/deviceInfo (digest) 状态+原始体 ==="
code=$(curl -s --digest -u "$AUTH" --max-time 6 -o /tmp/hik_di.xml -w '%{http_code}' "http://$CAM/ISAPI/System/deviceInfo" 2>/dev/null)
echo "  HTTP=$code  bytes=$(wc -c </tmp/hik_di.xml 2>/dev/null)"
head -c 700 /tmp/hik_di.xml 2>/dev/null; echo ""

echo ""
echo "=== B) port80 不带digest (看认证质询头) ==="
curl -sI --max-time 6 "http://$CAM/ISAPI/System/deviceInfo" 2>/dev/null | grep -iE 'HTTP/|WWW-Authenticate|Server' | sed 's/^/  /'

echo ""
echo "=== C) port2020 /ISAPI/System/deviceInfo (digest) ==="
code=$(curl -s --digest -u "$AUTH" --max-time 6 -o /tmp/hik_di2.xml -w '%{http_code}' "http://$CAM:2020/ISAPI/System/deviceInfo" 2>/dev/null)
echo "  HTTP=$code  bytes=$(wc -c </tmp/hik_di2.xml 2>/dev/null)"
head -c 400 /tmp/hik_di2.xml 2>/dev/null; echo ""

echo ""
echo "=== D) /ISAPI/Security/userCheck (验证凭据是否正确) ==="
curl -s --digest -u "$AUTH" --max-time 6 "http://$CAM/ISAPI/Security/userCheck" 2>/dev/null | head -c 300; echo ""

echo ""
echo "=== E) deviceInfo 全文本标签 (若A成功) ==="
grep -oiE '<[a-zA-Z0-9]+>[^<]+</[a-zA-Z0-9]+>' /tmp/hik_di.xml 2>/dev/null | head -25 | sed 's/^/  /'
echo "=== HIK_DEBUG_DONE ==="
