#!/bin/bash
set -e
SRC=/mnt/d/webserver/lab
mkdir -p /opt/uglab /var/www/uglab
cp $SRC/app.py $SRC/traffic.py /opt/uglab/
cp /mnt/d/webserver/agent/uptimeguard_agent.py /opt/uglab/
cp -r $SRC/site/. /var/www/uglab/
cp $SRC/nginx-uglab.conf /etc/nginx/sites-available/uglab
ln -sf /etc/nginx/sites-available/uglab /etc/nginx/sites-enabled/uglab
cp $SRC/systemd/*.service /etc/systemd/system/
sed -i 's/rotate [0-9]*/rotate 7/' /etc/logrotate.d/nginx || true
nginx -t
systemctl daemon-reload
systemctl enable --now uglab-app
systemctl reload nginx || systemctl restart nginx
echo "installed"
