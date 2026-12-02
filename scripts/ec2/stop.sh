#!/usr/bin/env bash
# Stop the instance: compute billing stops; only the 20 GB disk is billed while stopped (about $0.05 a day).
set -euo pipefail
cd "$(dirname "$0")"; . ./env.sh
aws ec2 stop-instances --region "$REGION" --instance-ids "$INSTANCE_ID" --query 'StoppingInstances[0].CurrentState.Name' --output text
aws ec2 wait instance-stopped --region "$REGION" --instance-ids "$INSTANCE_ID" && echo stopped
