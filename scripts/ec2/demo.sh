#!/usr/bin/env bash
# Demo helpers. Run on your laptop (they go over SSH) or on the server itself (cd ~/safenest && scripts/ec2/demo.sh).
#   offline [house] [minutes]  a device stops its heartbeats in the simulator (default H-1002, offline 15 min ago:
#                              F2 marks it offline, the home turns yellow, F3 raises its warning)
#   online  [house]            every offline device of that home resumes its heartbeats
#   alert   [house] [room] [type]  a sound event to the alert monitor (default H-1042 Kitchen glass_break)
#   status                     containers, F2 health
#   seed                       reset all demo data (about 3 minutes)
set -euo pipefail
if [ ! -f /var/lib/cloud/instance/safenest-ready ]; then      # on the laptop: run this same script on the server
  cd "$(dirname "$0")"; . ./env.sh
  remote "cd $REMOTE_DIR && bash scripts/ec2/demo.sh $*"; exit
fi
cd "$HOME/safenest"
SIM="docker compose exec -T -e STUBS_URL=http://stubs:9000 dashboard python -m scripts.simulate"
case "${1:-status}" in
  offline) $SIM device --house "${2:-H-1002}" --state offline --minutes-ago "${3:-15}" ;;
  online)
    for d in $(docker compose exec -T -e PYTHONPATH=/srv -w /srv f2 python -c "
import jwt,time,json,urllib.request
from app.config import settings
t=jwt.encode({'sub':'demo','role':'staff','aud':'f2','exp':int(time.time())+60},settings.jwt_secret,algorithm='HS256')
r=urllib.request.Request('http://localhost:8002/api/v1/houses/${2:-H-1002}/devices?status=offline',headers={'authorization':'Bearer '+t})
print(' '.join(d['deviceId'] for d in json.load(urllib.request.urlopen(r))['items']))"); do
      $SIM device --house "${2:-H-1002}" --state online --device "$d"; done ;;
  alert) $SIM alert --house "${2:-H-1042}" --room "${3:-Kitchen}" --type "${4:-glass_break}" ;;
  status)
    docker compose ps --format '{{.Service}}: {{.Status}}'
    docker compose exec -T f2 python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8002/health').read().decode())" ;;
  seed) make seed ;;
  *) sed -n 2,9p "$0"; exit 1 ;;
esac
