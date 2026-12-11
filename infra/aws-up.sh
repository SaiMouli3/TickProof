#!/bin/bash
# Create the build-and-test host: m8i.xlarge (8th-gen Intel, so nested virtualization gives QEMU real KVM),
# Ubuntu 22.04, 60 GB gp3 (grow to 150 GB if you unpack the graphical QSTI image), SSH from one IP only.
# The 2026-12-11 run used ami-053d9592cbd227d43 (Ubuntu 22.04 in ap-south-1); this looks up the current one.
# Usage: REGION=ap-south-1 MY_IP=$(curl -s https://checkip.amazonaws.com) ./aws-up.sh
set -euo pipefail
REGION=${REGION:-ap-south-1}; MY_IP=${MY_IP:?set MY_IP}; KEY=${KEY:-$HOME/.ssh/tickproof_ed25519}
TAGS='{Key=Project,Value=TickProof}'
[ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -C tickproof -f "$KEY"
aws ec2 import-key-pair --region "$REGION" --key-name tickproof --public-key-material "fileb://$KEY.pub" \
  --tag-specifications "ResourceType=key-pair,Tags=[$TAGS]" >/dev/null
VPC=$(aws ec2 describe-vpcs --region "$REGION" --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SG=$(aws ec2 create-security-group --region "$REGION" --group-name tickproof-ssh --description "TickProof SSH" \
  --vpc-id "$VPC" --tag-specifications "ResourceType=security-group,Tags=[$TAGS]" --query GroupId --output text)
aws ec2 authorize-security-group-ingress --region "$REGION" --group-id "$SG" --protocol tcp --port 22 --cidr "$MY_IP/32" >/dev/null
AMI=$(aws ssm get-parameter --region "$REGION" --query Parameter.Value --output text \
  --name /aws/service/canonical/ubuntu/server/22.04/stable/current/amd64/hvm/ebs-gp2/ami-id)
aws ec2 run-instances --region "$REGION" --image-id "$AMI" --instance-type m8i.xlarge --key-name tickproof \
  --security-group-ids "$SG" --user-data "file://$(dirname "$0")/cloud-init.sh" \
  --cpu-options NestedVirtualization=enabled \
  --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=60,VolumeType=gp3,DeleteOnTermination=true}' \
  --tag-specifications "ResourceType=instance,Tags=[$TAGS,{Key=Name,Value=tickproof-qnx}]" "ResourceType=volume,Tags=[$TAGS]" \
  --query 'Instances[0].InstanceId' --output text > /tmp/tickproof-id
ID=$(cat /tmp/tickproof-id); echo "instance $ID"
aws ec2 wait instance-running --region "$REGION" --instance-ids "$ID"
IP=$(aws ec2 describe-instances --region "$REGION" --instance-ids "$ID" \
  --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)
# ssh tickproof ... from the Mac (~/.ssh/config gets the line: Include ~/.ssh/config.tickproof)
cat > ~/.ssh/config.tickproof <<CFG
Host tickproof
  HostName $IP
  User ubuntu
  IdentityFile $KEY
  StrictHostKeyChecking accept-new
  ServerAliveInterval 30
CFG
grep -q "config.tickproof" ~/.ssh/config 2>/dev/null || { printf 'Include ~/.ssh/config.tickproof\n\n'; cat ~/.ssh/config 2>/dev/null; } > ~/.ssh/config.new && mv ~/.ssh/config.new ~/.ssh/config
echo "ssh tickproof  ->  $IP. First-boot setup takes ~3 min: ssh tickproof 'ls /var/tmp/tickproof-ready'"
