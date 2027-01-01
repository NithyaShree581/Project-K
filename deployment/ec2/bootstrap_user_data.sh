#!/usr/bin/env bash
set -euo pipefail
REPO=https://github.com/NithyaShree581/Project-K.git
git clone --depth 1 --branch main "$REPO" /opt/project-k-repo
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
chmod 0640 /etc/project-k/project-k.env
/opt/project-k-repo/deployment/ec2/install_dependencies.sh
/opt/project-k-repo/deployment/ec2/deploy_application.sh
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -c file:/opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json -s
