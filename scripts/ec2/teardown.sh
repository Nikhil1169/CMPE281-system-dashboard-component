#!/usr/bin/env bash
# Delete everything the demo created: the instance (and its disk), the security group and the key pair.
# After this nothing is billed. Asks before deleting.
set -euo pipefail
cd "$(dirname "$0")"; . ./env.sh
read -r -p "Terminate $INSTANCE_ID and delete $SG_ID and key pair $KEY_NAME? Type yes: " ok
[ "$ok" = yes ] || { echo "nothing deleted"; exit 1; }
aws ec2 terminate-instances --region "$REGION" --instance-ids "$INSTANCE_ID" >/dev/null
aws ec2 wait instance-terminated --region "$REGION" --instance-ids "$INSTANCE_ID"
aws ec2 delete-security-group --region "$REGION" --group-id "$SG_ID"
aws ec2 delete-key-pair --region "$REGION" --key-name "$KEY_NAME"
echo "Deleted. Check Billing > Bills in a day or two; the disk and IP stop billing at termination."
