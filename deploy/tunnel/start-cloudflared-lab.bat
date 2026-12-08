@echo off
rem 开机登录后自动启动 Cloudflare Tunnel "lab"（指向 localhost:3000）
start "" /MIN "C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel run lab
