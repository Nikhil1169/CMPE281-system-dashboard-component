#!/usr/bin/env bash
# Start the demo instance (about 3 minutes): SSH allowed from this laptop's current IP, PUBLIC_URL set to the new
# public IP (it changes on every start), the stack checked, and the URL printed. Run it ~10 minutes before the demo.
set -euo pipefail
cd "$(dirname "$0")"; . ./env.sh
echo "Starting $INSTANCE_ID ..."
aws ec2 start-instances --region "$REGION" --instance-ids "$INSTANCE_ID" >/dev/null
aws ec2 wait instance-running --region "$REGION" --instance-ids "$INSTANCE_ID"
IP=$(ip); ME=$(curl -s https://checkip.amazonaws.com)
# SSH only from here (the classroom has another address than home); old SSH rules are removed
OLD=$(aws ec2 describe-security-groups --region "$REGION" --group-ids "$SG_ID" \
  --query 'SecurityGroups[0].IpPermissions[?FromPort==`22`].IpRanges[].CidrIp' --output text)
for c in $OLD; do [ "$c" = "$ME/32" ] || aws ec2 revoke-security-group-ingress --region "$REGION" --group-id "$SG_ID" \
  --protocol tcp --port 22 --cidr "$c" >/dev/null; done
echo "$OLD" | grep -qw "$ME/32" || aws ec2 authorize-security-group-ingress --region "$REGION" --group-id "$SG_ID" \
  --protocol tcp --port 22 --cidr "$ME/32" >/dev/null
echo "Waiting for SSH on $IP ..."
for _ in $(seq 1 40); do remote true 2>/dev/null && break; sleep 5; done
remote "cd $REMOTE_DIR && sed -i 's#^PUBLIC_URL=.*#PUBLIC_URL=http://$IP#' .env && docker compose up -d --no-build >/dev/null 2>&1; \
  for i in \$(seq 1 60); do n=\$(docker compose ps --format '{{.Status}}' | grep -c '(healthy)'); [ \$n -ge 8 ] && break; sleep 5; done; \
  docker compose ps --format '{{.Service}}: {{.Status}}'"
for _ in $(seq 1 30); do curl -sf "http://$IP/api/v1/health" >/dev/null && break; sleep 3; done
curl -s "http://$IP/api/v1/health"; echo
echo
echo "SafeNest is up:  http://$IP"
echo "Devices need ~90 s after start before the offline rule runs (3 missed heartbeats)."
echo "Demo helpers:    ./demo.sh offline | online | alert | status | seed"
echo "Afterwards:      ./stop.sh   (or ./teardown.sh once graded)"
