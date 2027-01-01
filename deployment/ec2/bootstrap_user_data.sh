#!/usr/bin/env bash
set -euo pipefail
REPO=https://github.com/NithyaShree581/Project-K.git
id -u projectk >/dev/null 2>&1 || useradd --system --home /opt/project-k --shell /usr/sbin/nologin projectk
if [ -d /opt/project-k-repo/.git ]; then
  git -C /opt/project-k-repo fetch --depth 1 origin main
  git -C /opt/project-k-repo reset --hard origin/main
else
  git clone --depth 1 --branch main "$REPO" /opt/project-k-repo
fi
install -d -o root -g projectk -m 0750 /etc/project-k
cat >/etc/project-k/project-k.env <<'ENV'
APP_ENV=production
AWS_REGION=ap-southeast-2
AWS_S3_BUCKET=__BUCKET__
AWS_STORAGE_ENABLED=true
AWS_CLOUDWATCH_ENABLED=true
AWS_CLOUDWATCH_NAMESPACE=Project-K/Application
AWS_CLOUDWATCH_LOG_GROUP=/project-k/application
AWS_SNS_ENABLED=false
AWS_PARAMETER_STORE_ENABLED=false
AWS_S3_SSE=AES256
PROJECT_K_PUBLIC_URL=
CORS_ALLOWED_ORIGINS=http://__PUBLIC_IP__
ENV
IMDS_TOKEN=$(curl -fsS -X PUT 'http://169.254.169.254/latest/api/token' -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
INSTANCE_IP=$(curl -fsS -H "X-aws-ec2-metadata-token: $IMDS_TOKEN" http://169.254.169.254/latest/meta-data/public-ipv4)
sed -i "s/__PUBLIC_IP__/$INSTANCE_IP/" /etc/project-k/project-k.env
chmod 0640 /etc/project-k/project-k.env
bash /opt/project-k-repo/deployment/ec2/install_dependencies.sh
bash /opt/project-k-repo/deployment/ec2/deploy_application.sh
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -c file:/opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json -s
