# SafeNest on Amazon EC2

The class demo runs the **whole platform** (F1 dashboard + GUI, F2 device manager with its MQTT broker and device
simulator, F3 alert monitor, F4 data service, PostgreSQL, MongoDB, Redis) on **one EC2 instance** with Docker
Compose. Section 3 shows how the paper's production design maps to AWS services.

## 1. The demo instance

| | |
|---|---|
| Instance | `t4g.small` (2 vCPU Graviton, 2 GB RAM) + 2 GB swap, Ubuntu 24.04 arm64, 20 GB gp3, region us-east-1 |
| Network | security group: **80** from anywhere (nginx, the only public port); **22** from the presenter's IP only (`start.sh` updates it) |
| Containers | 12: web (nginx), dashboard, f2, f2-sim, mosquitto, f3, f4, stubs (seed writer), postgres, stubs-db, mongo, redis |
| Memory | about 600 MB in use; every container has a memory limit (`docker-compose.ec2.yml`), MongoDB cache 0.25 GB |
| Images | built on a laptop (arm64, same as Graviton) and copied with `docker save \| ssh docker load`: no registry, no build on the server |
| Secrets | `~/safenest/.env` on the server only: `JWT_SECRET`, `MQTT_ADMIN_PASSWORD`, `GATEWAY_SECRET` (random), `PUBLIC_URL` |
| Data | seeded by `make seed` on the server: 120 San Jose homes, 1,770 devices, alerts and history |

`docker-compose.ec2.yml` is layered on `docker-compose.yml` (the server's `.env` sets
`COMPOSE_FILE=docker-compose.yml:docker-compose.ec2.yml`). It publishes only port 80 and sets memory limits. It
also slows the healthchecks to every 30 s once a service has started: `mongosh` and Python checks every 3 to 5 s were
spending most of a t4g.small's CPU credits.

### Cost and the stop/start plan
A t4g.small costs about $0.017 an hour, plus about $0.005 an hour for the public IPv4 address while it runs. A stopped
instance bills only its 20 GB disk (about $0.05 a day). The plan: deploy, **stop**, start a few minutes before the
demo, **terminate** after grading. Check *Billing → Credits* and the zero-spend budget e-mail.

The instance runs in standard CPU-credit mode, so it never bills for extra CPU. If it is short of credits it slows
down instead (baseline 20 % per vCPU). The demo stack idles at about 10 %, so it earns credits while it runs.

## 2. Scripts (run on your laptop; AWS CLI signed in)

| Script | What it does |
|---|---|
| `scripts/ec2/start.sh` | starts the instance, allows SSH from your current IP, sets `PUBLIC_URL` to the new public IP, waits for the stack, prints the URL (about 3 min) |
| `scripts/ec2/demo.sh offline [house] [min]` | a device stops its heartbeats in the simulator: F2 marks it offline (Redis `device.state`), the home turns yellow, F3 gets `device.missed` |
| `scripts/ec2/demo.sh online [house]` | the home's offline devices resume their heartbeats |
| `scripts/ec2/demo.sh alert [house] [room] [type]` | a sound event to F3 (default: glass breaking in the Lopez kitchen) |
| `scripts/ec2/demo.sh status` / `seed` | container status and F2 health / reset all demo data (about 1 min) |
| `scripts/ec2/deploy.sh [service ...]` | rebuild locally and ship the images and compose files, then recreate the stack |
| `scripts/ec2/stop.sh` | stop the instance (only the disk bills) |
| `scripts/ec2/teardown.sh` | terminate the instance and delete its security group and key pair (asks first) |

The instance ID, security group and key are in `scripts/ec2/env.sh`; override them with environment variables.

**First deployment** (already done for the demo instance):
1. Launch the instance with user-data that adds 2 GB swap and installs Docker CE with the compose plugin.
2. `scripts/ec2/deploy.sh`, then on the server create `~/safenest/.env`:
   ```
   COMPOSE_FILE=docker-compose.yml:docker-compose.ec2.yml
   COMPOSE_PROJECT_NAME=cmpe281
   JWT_SECRET=<openssl rand -hex 32>
   MQTT_ADMIN_PASSWORD=<openssl rand -hex 16>
   GATEWAY_SECRET=<openssl rand -hex 16>
   PUBLIC_URL=http://<public-ip>
   ```
3. `cd ~/safenest && sudo apt-get install -y make && docker compose up -d --no-build && make seed`.
4. Check from the laptop: `WEB=http://<public-ip> node scripts/audit/platform_audit.mjs` (581 checks), then
   `scripts/ec2/demo.sh seed`.

## 3. Production shape (paper 1.6 and each component's deployment section)

| Paper | AWS |
|---|---|
| Dashboard: 2–6 instances behind a load balancer | Auto Scaling group + **ALB**; health check `GET /api/v1/health` (503 when Redis is down, so the ALB moves users) |
| WebSocket `wss://host/ws/v1/live` | ALB HTTPS 443 with an ACM certificate; idle timeout ≥ 70 s (the client pings every 20 s) |
| Device manager (F2) | ECS service or Auto Scaling group behind the ALB for the REST API |
| Device MQTT on 8883 with TLS | **EMQX** cluster (the paper's broker) or AWS IoT Core, behind an **NLB** on 8883; one certificate or key per device; here: Mosquitto with the dynamic-security plugin, plain MQTT inside the Docker network |
| Alert monitor (F3) + local LLM | GPU instance (g5.xlarge) for Ollama, or a managed model endpoint; the mock classifier runs on the demo instance |
| PostgreSQL 15 with row-level security (F4) | **RDS PostgreSQL**, Multi-AZ, automated backups |
| MongoDB 7 (events, telemetry, reports) | **DocumentDB** or MongoDB Atlas; TTL indexes keep telemetry 14 days |
| Redis 7 (cache, sessions, pub/sub) | **ElastiCache for Redis** with a replica |
| Report files and backups, signed links | **S3** (`STORAGE=s3`) with lifecycle rules; instance profile with `s3:PutObject`/`s3:GetObject` |
| Secrets | SSM Parameter Store / Secrets Manager, injected as environment variables |
| Logs and metrics | CloudWatch agent or the `awslogs` Docker driver; alarms on 5xx and queue depth |

Rolling deploy: push images to ECR, update the launch template or ECS task definition, start an instance refresh.
