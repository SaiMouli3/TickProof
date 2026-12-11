#!/bin/bash
# Delete everything aws-up.sh created (instance and its disk, security group, key pair). Irreversible.
set -euo pipefail
REGION=${REGION:-ap-south-1}
IDS=$(aws ec2 describe-instances --region "$REGION" --filters Name=tag:Project,Values=TickProof \
  Name=instance-state-name,Values=pending,running,stopping,stopped --query 'Reservations[].Instances[].InstanceId' --output text)
[ -n "$IDS" ] && aws ec2 terminate-instances --region "$REGION" --instance-ids $IDS >/dev/null \
  && aws ec2 wait instance-terminated --region "$REGION" --instance-ids $IDS
for SG in $(aws ec2 describe-security-groups --region "$REGION" --filters Name=tag:Project,Values=TickProof --query 'SecurityGroups[].GroupId' --output text); do
  aws ec2 delete-security-group --region "$REGION" --group-id "$SG"; done
aws ec2 delete-key-pair --region "$REGION" --key-name tickproof
echo "deleted: $IDS"
