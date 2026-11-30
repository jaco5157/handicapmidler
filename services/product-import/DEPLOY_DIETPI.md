# Deploying to DietPi on Raspberry Pi

Run the service on a Raspberry Pi with 64-bit DietPi, Docker Compose, and Tailscale. Run the commands below on the Pi unless stated otherwise.

## Prerequisites

1. SSH into the Pi and check that DietPi is 64-bit:

   ```bash
   dpkg --print-architecture
   ```

   The result should be `arm64`. If it is `armhf`, install a 64-bit DietPi image first.

2. Run `sudo dietpi-software` and install Docker and Docker Compose. Allow your user to run Docker, then log out and back in:

   ```bash
   sudo usermod -aG docker "$USER"
   exit
   ```

   Check the installation with `docker --version` and `docker compose version`.

3. Install Tailscale on the Pi and sign in:

   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up
   ```

   Install Tailscale on each computer that will use the service too.

## 1. Put the service on the Pi

Clone the repository:

```bash
mkdir -p ~/apps
cd ~/apps
git clone <your-repo-url> handicapmidler
cd handicapmidler/services/product-import
```

For a private repository, configure SSH keys first. Alternatively, copy the `services/product-import` folder with `rsync`.

For an existing installation using the old folder name, follow the [folder migration](#existing-installation-folder-migration) **before pulling**.

## 2. Configure the service

```bash
cp .env.example .env
```

Generate a password hash for the app login (remember the password for later):

```bash
python3 -c 'from app.security import hash_password; import getpass; print(hash_password(getpass.getpass("App password: ")))'
```

Open `.env` with `nano .env` and set:

```env
AUTH_ENABLED=true
AUTH_USERNAME=admin
AUTH_PASSWORD_HASH='pbkdf2_sha256$...'
```

Paste the entire generated hash between the single quotes; they keep Docker Compose from interpreting the `$` characters. Keep `UPLOAD_ENABLED=false` for the first dry run. When ready to upload products for real, configure:

```env
UPLOAD_ENABLED=true
FTP_HOST=...
FTP_USERNAME=...
FTP_PASSWORD=...
UPLOAD_ENDPOINT=...
API_USERNAME=...
API_PASSWORD=...
CATEGORY_EXPORT_ENDPOINT=https://www.handicapmidler.dk/admin/modules/export/RunExport?langid=26&exportid=5
```

Real uploads require authentication; the service will not start with uploads enabled if authentication is missing. Keep `.env` only on the server and never commit it.

## 3. Build and start

From `services/product-import`:

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

The first build may take several minutes. Check that the service started:

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f --tail=100
```

Docker binds the app to `127.0.0.1:8000`, so it is not directly reachable from the LAN or internet.

## 4. Configure Tailscale access

Enable private HTTPS access and check the URL:

```bash
sudo tailscale serve --bg 8000
sudo tailscale serve status
```

Tailscale prints a private URL like:

```text
https://product-import-pi.your-tailnet.ts.net
```

Open the URL from an allowed Tailscale device and log in with `AUTH_USERNAME` and the password used to generate the hash. Once the category export endpoint and API credentials are configured, use **Fetch latest** beside the product category field after deployment and whenever categories change. The last successful export is saved in `data/categories.xml` until replaced.

For coworkers, use [Tailscale access controls](https://tailscale.com/kb/1018/acls) to allow only HTTPS port `443` on this Pi, not SSH or other apps. Keep app authentication enabled. Do not forward port `8000`, add public DNS for the app, or use Tailscale Funnel: Funnel exposes the service to the internet.

## Updating the deployment

If you are migrating from the old folder name, follow the procedure below before pulling. Otherwise:

```bash
cd ~/apps/handicapmidler/services/product-import
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

### Existing-installation folder migration

Do this once, **before pulling the directory rename**, on each existing installation. Git does not relocate ignored `.env` or `data/`. Stop the old stack before changing its bind mount. Both new Compose files pin the default project name to `product-import-service`; retain any custom project name with `COMPOSE_PROJECT_NAME` or the same `-p` flag on every command.

From the repository root, with the old service still present:

```bash
cd ~/apps/handicapmidler
old=services/product-import-service
new=services/product-import
export COMPOSE_PROJECT_NAME="$(docker compose -f "$old/docker-compose.prod.yml" config --format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["name"])')"
backup_dir="$HOME/backups/product-import-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$backup_dir"
chmod 700 "$backup_dir"
tar -czf "$backup_dir/state.tgz" -C "$old" .env data
chmod 600 "$backup_dir/state.tgz"
docker compose -f "$old/docker-compose.prod.yml" down
git pull --ff-only
test -d "$new"
test ! -e "$new/.env" && test ! -e "$new/data"
cp -p "$old/.env" "$new/.env"
cp -a "$old/data" "$new/data"
cd "$new"
docker compose -f docker-compose.prod.yml up -d --build
curl --fail http://127.0.0.1:8000/health
docker compose -f docker-compose.prod.yml ps
```

Run each command only after the preceding command succeeds. Do not overwrite a nonempty destination; reconcile it with the backup first. If `PRODUCT_IMPORT_ENV_FILE` points outside the service, back up that file separately and preserve its absolute path instead of copying a local `.env`. For development installations, use `docker-compose.yml` and port `8765` throughout this procedure.

Verify authentication, existing categories/generated files, the UI and a dry-run XML/image preview before enabling uploads. Keep the backup outside the checkout. For rollback, stop the renamed stack, restore the previous revision and state into its original directory, then start it using the same project identity. Never run both stacks against the same port or data.

For non-container installations, recreate `.venv` at the new path and reinstall `requirements.txt`; virtual environments contain absolute paths and cannot be moved reliably.

## Back up your data

From `services/product-import`, back up the persistent `data` folder and server-only `.env`:

```bash
tar -czf product-import-service-backup.tgz .env data
```

Store the archive securely somewhere other than the Pi; it contains credentials.

## Useful commands

```bash
docker compose -f docker-compose.prod.yml restart
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml logs -f --tail=100
docker compose -f docker-compose.prod.yml exec product-import-service python -m pytest
```