#!/bin/bash
set -e
mkdir -p /etc/cloudflared
cp /home/orangepi/config-board.yml /etc/cloudflared/config.yml
cp /home/orangepi/cred.json /etc/cloudflared/e079b981-89c7-46a4-84b6-ae4154a327b4.json
chmod 600 /etc/cloudflared/e079b981-89c7-46a4-84b6-ae4154a327b4.json
cp /home/orangepi/cloudflared-lab.service /etc/systemd/system/cloudflared-lab.service
systemctl daemon-reload
systemctl enable --now cloudflared-lab.service
echo "active=$(systemctl is-active cloudflared-lab.service)"
echo "enabled=$(systemctl is-enabled cloudflared-lab.service)"
echo DEPLOY_OK
