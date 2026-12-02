# Deploying the dashboard on Amazon EC2

> The whole platform (F1–F4) is deployed with the root [DEPLOY_EC2.md](../DEPLOY_EC2.md) and `scripts/ec2/`.
> This page is the dashboard's own deployment from before the integration.

The paper runs the dashboard service on EC2 behind a load balancer (3.1), one Docker image per service (Table 3).
This repo ships the same images: `backend/Dockerfile` (dashboard service and, for the demo, the neighbor stubs)
and `frontend/Dockerfile` (React build served by Nginx, which proxies `/api` and `/ws`).

## 1. One instance (class demo)

1. Launch **Ubuntu 24.04**, `t3.medium` (2 vCPU, 4 GB). Security group: inbound **22** (your IP), **80** (or 8080) from anywhere. Keep 8000/9000 closed.
2. Install Docker:
   ```bash
   sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 make git
   sudo usermod -aG docker ubuntu && newgrp docker
   ```
3. Copy the project (git clone or `scp -r`), then:
   ```bash
   cd CMPE281
   export JWT_SECRET=$(openssl rand -hex 32)
   make demo            # builds images, starts postgres, redis, stubs, dashboard, web; seeds data
   ```
4. Open `http://<public-ip>:8080`. To serve on port 80 change `web.ports` to `"80:80"` in `docker-compose.yml`.
5. Live demo from your laptop: `ssh -L 9000:localhost:9000 ubuntu@<ip>` then `make scenario` locally, or run `make scenario` on the instance.

## 2. Pointing at the teammates' real components

Edit the `dashboard` service in `docker-compose.yml` (or set env vars) and remove the `stubs` service:

```yaml
F2_URL: http://<device-manager-host>/api/v1
F3_URL: http://<alert-monitor-host>/api/v1
F4_URL: http://<data-service-host>/api/v1
REDIS_URL: redis://<shared-redis>:6379/0   # the channels of Table 11
```

Nothing else changes: the gateways (`backend/app/gateways/neighbors.py`) speak the Table 12 contracts.

## 3. Production shape (paper 1.6)

| Paper | AWS |
|---|---|
| 2–6 dashboard instances behind the load balancer | Auto Scaling group + **ALB**; target group health check `GET /api/v1/health` (returns 503 when Redis is down, so the ALB moves users) |
| WebSocket `wss://host/ws/v1/live` | ALB listener HTTPS 443 with an ACM certificate; WebSockets are supported natively; idle timeout ≥ 70 s (client pings every 20 s) |
| Redis 7 (cache, sessions, pub/sub) | ElastiCache for Redis; set `REDIS_URL` |
| PostgreSQL (F4) | RDS PostgreSQL 16 (owned by F4) |
| S3 report files, signed links 300 s | `STORAGE=s3`, `S3_BUCKET=safenest-reports`, instance profile with `s3:PutObject`/`s3:GetObject` on `reports/*`; lifecycle rule deletes after 1 day |
| Secrets | `JWT_SECRET` in SSM Parameter Store / Secrets Manager, injected as env |
| Logs | CloudWatch agent or `awslogs` Docker driver |

Rolling deploy: build and push images to ECR (`docker build -t <acct>.dkr.ecr.<region>.amazonaws.com/safenest-dashboard:1.0.0 backend`), update the launch template, start an instance refresh.

## 4. Checks after deploy

```bash
curl -s http://<host>:8000/api/v1/health      # {"status":"up", deps redis/f2/f3/f4 up}
make test                                      # locally, before tagging the release
```
