#!/usr/bin/env bash
# Ship the current build to the running instance: no registry, no build on the server. Our images are arm64 like
# the t4g instance; they go over SSH with docker save | docker load. Then the stack is recreated.
# Usage: scripts/ec2/deploy.sh [service ...]   (default: every image we build)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT/scripts/ec2"; . ./env.sh; cd "$ROOT"
SERVICES=${*:-web dashboard stubs f2 f2-sim f3 f4}
docker compose build $SERVICES
tar czf - docker-compose.yml docker-compose.ec2.yml Makefile safenest-f4/service/migrations safenest-f2/mosquitto \
  scripts/ec2/demo.sh | remote "mkdir -p $REMOTE_DIR && tar xzf - -C $REMOTE_DIR 2>/dev/null"
docker save $(for s in $SERVICES; do echo "cmpe281-$s"; done) | gzip -1 | remote 'gunzip | docker load'
remote "cd $REMOTE_DIR && docker compose up -d --no-build"
echo "Deployed. First time only: create $REMOTE_DIR/.env (see DEPLOY_EC2.md) and run: make seed"
