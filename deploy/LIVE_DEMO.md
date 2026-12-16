# BloodLink Lightsail demo

Deployed on December 6, 2026. This is a classroom demo with synthetic data.

| Item | Value |
| --- | --- |
| Website | https://bloodlink.13-59-9-217.sslip.io |
| AWS profile | `bloodlink` |
| Region | Ohio (`us-east-2`) |
| Instance | `bloodlink-demo` |
| Static IP resource | `bloodlink-demo-ip` |
| Static IPv4 | `13.59.9.217` |
| Plan | Linux, 2 GB RAM, 2 vCPU, $12/month before credits |
| Operating system | Ubuntu 24.04 LTS |
| Server application directory | `/home/ubuntu/bloodlink` |

## Sign in

| Role | Email | Classroom demo password |
| --- | --- | --- |
| Donor | `donor@example.com` | `abc123456` |
| Coordinator | `coordinator@example.com` | `abc123456` |

The cloud demo uses the same shared password as the local demo, by the team's
choice. These accounts are for synthetic classroom data only. Other existing
accounts keep their passwords. Re-running `seed_demo` does not reset passwords.

As of December 7, the original `donor@example.com` account is soft-deleted and cannot
sign in. The historical-data import preserves that state; it does not restore accounts.

The local reference file `.demo/aws-setup/ssh/cloud-demo-login.json` also records
these logins and remains excluded from Git and the deployment archive.

## Open the server terminal

In the AWS console, open **Lightsail -> Instances -> bloodlink-demo -> Connect
using SSH**. Browser SSH is allowed. Direct SSH is restricted to the deployment
laptop's public IP; update that rule if your network changes.

The following commands run in the Ubuntu server terminal:

```bash
cd /home/ubuntu/bloodlink
# Service status
sudo docker compose --env-file .env.lightsail -f compose.lightsail.yaml ps
# Recent application logs
sudo docker compose --env-file .env.lightsail -f compose.lightsail.yaml logs --tail=50 backend web
# Make a database backup before updates
sudo bash deploy/backup.sh
```

## Update the application

Back up first. Upload a newly prepared source archive, extract it over
`/home/ubuntu/bloodlink`, then run `sudo bash deploy/start.sh` from that directory.
Preserve `.env.lightsail` and Docker volumes. Rebuilding containers preserves the
database. Do not run `docker compose down -v`: it deletes persistent data.

The deployment configuration is included in `develop`. The running source commit
is recorded on the server in `/home/ubuntu/bloodlink/.deployed-commit`.

Historical demonstration data is imported separately using the explicit
`config.cloud_demo_settings` mode. Follow [the import steps](LIGHTSAIL.md#add-historical-demo-data)
to add 13 weeks while keeping `DEBUG=False` and preserving existing records.
Do not run an import on every deployment: each successful invocation adds a new batch.

## End the demo

For the planned ten-day use, review cleanup around **December 16, 2026**.
Download any database backup you want to retain, delete `bloodlink-demo`, then
release `bloodlink-demo-ip`. Remove any snapshots you subsequently create and
check AWS Settings billing. Stopping the instance alone does not end its charges.
No automatic deletion has been scheduled.

The free hostname depends on sslip.io and this static IP. Releasing the IP means
this URL must no longer be used or shared as your application address.

## Agent Toolkit

AWS MCP is configured in the user's Codex configuration with
`AWS_MCP_PROXY_PROFILES=bloodlink`. The connection has been tested. The toolkit's
MCP endpoint is in `us-east-1`; the application's resources remain in `us-east-2`.
The current chat can use AWS CLI while newly configured tools are loaded on a
subsequent Codex session. Credentials were obtained through `aws login`, without
creating long-lived access keys.
