# Shared settings of the EC2 demo scripts (run on your laptop; AWS CLI signed in to the demo account).
# Override any of them in the environment, e.g. INSTANCE_ID=i-... ./start.sh
REGION=${REGION:-us-east-1}
INSTANCE_ID=${INSTANCE_ID:-i-0bb985fa358933fdf}
SG_ID=${SG_ID:-sg-0bb9c9a0234c6e849}
KEY_NAME=${KEY_NAME:-safenest-demo}
KEY=${KEY:-$HOME/.ssh/safenest-demo.pem}
REMOTE_DIR=${REMOTE_DIR:-safenest}
ip() { aws ec2 describe-instances --region "$REGION" --instance-ids "$INSTANCE_ID" \
  --query 'Reservations[0].Instances[0].PublicIpAddress' --output text; }
remote() { ssh -i "$KEY" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=8 -o BatchMode=yes "ubuntu@$(ip)" "$@"; }
