#!/usr/bin/env bash
# Run ON the server after copying server.py + index.html to /opt/photoelka
set -e
cd /opt/photoelka
cat > /etc/systemd/system/photoelka.service <<'UNIT'
[Unit]
Description=PhotoElka (tree + selfie balls sync)
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/photoelka
ExecStart=/usr/bin/python3 /opt/photoelka/server.py
Environment=PORT=8080
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now photoelka
sleep 1
systemctl --no-pager -l status photoelka | head -15
curl -s http://127.0.0.1:8080/api/health; echo
echo "OK: http://$(hostname -I | awk '{print $1}'):8080/"
