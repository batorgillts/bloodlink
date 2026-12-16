# BloodLink on AWS Lightsail (2 GB, Ubuntu, 10-day classroom demo)

This deployment uses one IPv4-enabled Linux instance: Caddy serves the built React
app and automatically manages HTTPS, Gunicorn runs Django, and PostgreSQL 16 stores
data. Only Caddy publishes ports. This is a single-server classroom deployment;
keep only synthetic data here. No RDS, load balancer, or paid domain is required.

## 1. Create the instance

In https://lightsail.aws.amazon.com/ choose **Create instance**:
- Region: **US East (Ohio), us-east-2** (the project's assigned Region).
- Platform: **Linux/Unix**; blueprint: **OS Only -> Ubuntu 24.04 LTS**.
- Plan: **2 GB RAM, public IPv4 / dual-stack** (currently $12/month before credits).
- Name: **bloodlink-demo**. Check the account's credit balance and displayed price.

Create a **Static IP** in the same region and attach it to the instance.
In the instance's **Networking** tab, allow TCP 80 and TCP 443 from the internet.
Restrict SSH TCP 22 to your current IP; enable **Allow Lightsail browser SSH** if
using the browser terminal. Do not expose 5432, 8000, or 5173. If IPv6 is enabled,
review its firewall too; this guide only configures an IPv4 DNS record.

References:
- https://docs.aws.amazon.com/lightsail/latest/userguide/lightsail-create-static-ip.html
- https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-editing-firewall-rules.html

## 2. Get a free hostname

For a demo without a separate DNS account, use `bloodlink.STATIC-IP.sslip.io`,
with the IPv4 dots replaced by dashes. For example, the deployed demo uses
`bloodlink.13-59-9-217.sslip.io`. This hostname resolves to the embedded static IP.
Use that hostname for `SITE_HOST` and let Caddy obtain the HTTPS certificate.
The hostname depends on this third-party DNS service and changes if you release
and replace the static IP. Verify DNS before requesting a certificate.

Alternatively, for a custom name:

Sign into https://www.duckdns.org/ and add an available subdomain, for example
bloodlink-group7-YOURSUFFIX. Set its IPv4 address to the Lightsail **static IP**,
not your laptop's IP. Leave IPv6 empty unless you also configure and test it.
Your address becomes https://bloodlink-group7-YOURSUFFIX.duckdns.org.

The hostname below is an example; use YOUR actual allocated hostname everywhere.
No DuckDNS token is needed in BloodLink. Do not share that token.
A static IP does not require a background DNS updater.

Check on Windows:
```powershell
Resolve-DnsName YOUR-NAME.duckdns.org -Type A
```
The answer must be your Lightsail static IP before requesting certificates.

## 3. Install Docker on the Ubuntu instance

Connect with the Lightsail browser SSH terminal. The following commands run on
the server, not in Windows PowerShell. They follow Docker's official Ubuntu repo:
https://docs.docker.com/engine/install/ubuntu/

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl python3
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker compose version
```

## 4. Upload this prepared local version

The deployment configuration is included in `develop`. Use a reviewed checkout
or the prepared **bloodlink-lightsail.tar.gz** archive,
which excludes local databases, credentials, node_modules and virtual environments.

Download the instance's matching SSH private key through Lightsail's SSH key
management. Keep it on your laptop. Run in Windows PowerShell, replacing both paths
and STATIC_IP:
```powershell
scp -i "C:\path\to\LightsailKey.pem" "C:\path\to\bloodlink-lightsail.tar.gz" ubuntu@STATIC_IP:~/
```
Check any first-connection host fingerprint against the instance; do not disable
host-key verification. If scp times out, check SSH firewall access for your IP.

In the server's SSH terminal:
```bash
mkdir -p ~/bloodlink
tar -xzf ~/bloodlink-lightsail.tar.gz -C ~/bloodlink
cd ~/bloodlink
python3 deploy/configure.py
```
Enter your DuckDNS hostname WITHOUT https://, then your certificate contact email.
This creates a private .env.lightsail with generated credentials. Do not commit or
paste it into chat. The database password is URL-safe hexadecimal; keep that format
if replacing it before first use. After DB initialization, editing this file alone
does NOT change PostgreSQL's stored password. The script refuses to overwrite it.

## 5. Build and start

```bash
cd ~/bloodlink
sudo bash deploy/start.sh
```

The script builds sequentially for the 2 GB server, starts PostgreSQL, applies
migrations, collects Django static files, checks production settings and starts
the website. First build downloads images and packages and may take several minutes.
Normal Django HSTS preload/subdomain warnings are intentional for this temporary
single-host deployment. Errors stop the script.

Caddy needs correct DNS and reachable TCP 80/443 to obtain a public certificate:
https://caddyserver.com/docs/automatic-https

Containers restarting does not regenerate data or rerun seeding.
Data and certificates persist in named Docker volumes.

## 6. Create synthetic demonstration accounts once

For this classroom demo, both `donor@example.com` and `coordinator@example.com`
use `abc123456`, matching the local demo. Set the password explicitly when seeding:
```bash
cd ~/bloodlink
export CLOUD_DEMO_PASSWORD='abc123456'
sudo --preserve-env=CLOUD_DEMO_PASSWORD docker compose --env-file .env.lightsail -f compose.lightsail.yaml run --rm -e CLOUD_DEMO_PASSWORD backend python manage.py seed_demo --settings=config.cloud_demo_settings
unset CLOUD_DEMO_PASSWORD
```
Sign in as coordinator@example.com or donor@example.com using that password.
CLOUD_DEMO_PASSWORD follows the application's existing password rules: at least
8 characters, including a number, and not entirely numeric. There is no separate
12-character minimum or ban on the classroom password. The command still requires
explicit demo settings and an explicitly supplied password when DEBUG is off.
These shared credentials are for this synthetic classroom demo only.
The command preserves existing accounts and passwords on reruns, and creates a
fresh daily inventory batch. Run it once unless you intentionally want another batch.
It seeds the original small dataset. Use the optional import below for historical data.
Do not use config.demo_settings in AWS: it forces local SQLite and DEBUG=True.

### Add historical demo data

For the weekly forecast, explicitly add a batch of synthetic history. The default
13 weeks includes the current week and 12 completed weeks; the forecast requires at
least 4 completed weeks. This is a manual operation, never part of application startup.

On the server, after deploying code that supports cloud imports:

```bash
cd ~/bloodlink
sudo bash deploy/backup.sh
read -rsp 'Password for newly generated demo accounts: ' CLOUD_DEMO_PASSWORD
printf '\n'
export CLOUD_DEMO_PASSWORD
sudo --preserve-env=CLOUD_DEMO_PASSWORD docker compose --env-file .env.lightsail -f compose.lightsail.yaml run --rm -e CLOUD_DEMO_PASSWORD backend python manage.py seed_fake_data --settings=config.cloud_demo_settings --weeks 13
unset CLOUD_DEMO_PASSWORD
```

Use the classroom password described above for the shared classroom dataset.
The cloud settings retain PostgreSQL, HTTPS and `DEBUG=False`. The importer requires
those explicit demo settings and a password that passes the application's validators;
`--dev` cannot bypass the production restriction. Passwords are not printed in cloud output.

The default batch adds 300 donors, donation histories, units, requests and appointments.
It does not clear existing data, reset existing passwords, reactivate deleted/withdrawn
accounts, or replace existing stock thresholds. In particular, a deleted
`donor@example.com` stays deleted. An import failure rolls back that batch. Running the
command again adds another batch, so check the first result before repeating it.
Copy the database backup off the server before deleting any AWS resources.

Optional Django admin (separate from the coordinator portal):
```bash
sudo docker compose --env-file .env.lightsail -f compose.lightsail.yaml exec backend python manage.py createsuperuser
```

## 7. Verify before sharing

```bash
curl -I http://YOUR-NAME.duckdns.org
curl -fsS https://YOUR-NAME.duckdns.org/api/health/
sudo docker compose --env-file .env.lightsail -f compose.lightsail.yaml ps
```
HTTP should redirect to HTTPS; health should return {"status":"ok"}; db and backend
should be healthy. Check the site in an external browser:
- both roles can sign in;
- refresh /inventory-alerts and /me/appointments directly (no 404);
- booking, coordinator recording, inventory and eligibility update together;
- request matching/history and alert settings work;
- DevTools Network uses your public hostname, with no localhost API requests.

Health is a process liveness check, not a full database/application test.
After testing, restart services and check the records remain:
```bash
sudo docker compose --env-file .env.lightsail -f compose.lightsail.yaml restart
```

Troubleshooting:
```bash
sudo docker compose --env-file .env.lightsail -f compose.lightsail.yaml logs --tail=100 web backend db
```
- Certificate failure: verify DNS A record, stray AAAA records, 80/443 and server time.
- 502: inspect backend logs, DB health and migrations.
- 400: SITE_HOST must match the address in the browser.
- Login rejected: this classroom demo uses abc123456 for the two primary accounts.
  Re-running seed_demo preserves existing passwords; it does not reset an older deployment.
- Out of memory during build: build the frontend locally or add swap before retrying.
- Avoid repeatedly deleting certificate volumes; reuse them to avoid CA rate limits.

## 8. Backup, update and finish the demo

Create a database backup and copy it to your laptop:
```bash
cd ~/bloodlink
sudo bash deploy/backup.sh
sudo chown ubuntu:ubuntu deploy/backups/*.sql.gz
```
Then, on Windows:
```powershell
scp -i "C:\path\to\LightsailKey.pem" ubuntu@STATIC_IP:~/bloodlink/deploy/backups/*.sql.gz .
```
Keep a private off-server copy of .env.lightsail too. Backups on the instance alone
will be lost when you delete it.

For a later update, take a backup, upload the new source archive, and extract it
into the same directory (the archive contains no .env.lightsail). Stop web/backend
during migration if needed, then rerun deploy/start.sh. A failed migration must be
investigated before reopening the site. Restoring a backup is a separate deliberate
operation; do not delete Docker volumes to troubleshoot.

After grading, export the final data first. Delete the Lightsail instance, release
its static IP, remove unneeded snapshots/disks and remove the DuckDNS record.
**Stopping a Lightsail instance still incurs charges.** Verify the AWS billing
console afterward. Do not delete the instance before the instructor finishes.
https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html

## Local validation boundary

The repository includes deployment settings and seeding regression tests. A full
Linux Docker build, PostgreSQL startup and public HTTPS handshake must also pass
on the instance before treating the deployment as complete.
