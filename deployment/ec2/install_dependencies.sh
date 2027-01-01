#!/usr/bin/env bash
set -euo pipefail
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-venv python3-pip nginx certbot curl ca-certificates gnupg git
curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
DEBIAN_FRONTEND=noninteractive apt-get install -y nodejs
curl -fsSL https://amazoncloudwatch-agent.s3.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb -o /tmp/amazon-cloudwatch-agent.deb
dpkg -i /tmp/amazon-cloudwatch-agent.deb
id -u projectk >/dev/null 2>&1 || useradd --system --home /opt/project-k --shell /usr/sbin/nologin projectk
usermod -aG cwagent projectk
install -d -o projectk -g projectk /opt/project-k /var/log/project-k /var/www/project-k
chown root:cwagent /var/log/project-k
chmod 0750 /var/log/project-k
touch /var/log/project-k/application.log
chown root:cwagent /var/log/project-k/application.log
chmod 0660 /var/log/project-k/application.log
install -d -o root -g projectk -m 0750 /etc/project-k
install -m 0644 /opt/project-k-repo/deployment/ec2/backend.service /etc/systemd/system/project-k.service
install -m 0644 /opt/project-k-repo/deployment/ec2/project-k-http.conf /etc/nginx/sites-available/project-k
install -m 0644 /opt/project-k-repo/deployment/ec2/project-k-rate-limit.conf /etc/nginx/conf.d/project-k-rate-limit.conf
ln -sfn /etc/nginx/sites-available/project-k /etc/nginx/sites-enabled/project-k
rm -f /etc/nginx/sites-enabled/default
install -m 0644 /opt/project-k-repo/deployment/ec2/cloudwatch-agent.json /opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json
nginx -t
systemctl enable nginx amazon-cloudwatch-agent
