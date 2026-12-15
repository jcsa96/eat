# Deploying Eat on the VPS

This sets the app up at `https://eat.<your-domain>.es`, next to the services
already running on the server. It takes about 20 minutes.

How it fits together:

```
browser ──HTTPS──> Nginx (on the server, port 443)
                     └──> Docker container "eat-web-1" on 127.0.0.1:8010
                            └── /opt/eat/data/db.sqlite3  (your restaurants)
```

GitHub Actions runs the tests and builds a Docker image on every push to
`main`, and publishes it as `ghcr.io/jcsa96/eat`. The server only downloads
that image; it never needs the source code.

In the commands below, replace `eat.example.es` with your real subdomain.
Lines starting with `$` run on the **server** unless they say otherwise.

---

## 1. Point the subdomain at the server

At your DNS provider, add an `A` record:

| Name | Type | Value |
| --- | --- | --- |
| `eat` | A | your VPS's IPv4 address |

If the server has IPv6, add an `AAAA` record too. Check it has spread with
`dig +short eat.example.es` (from any computer); it should print the server's IP.

## 2. Check the image was built

Open the repository's **Actions** tab on GitHub. The latest "Test and build
image" run on `main` should be green. The image then appears under
**Packages** on your GitHub profile.

## 3. Let the server download the private image

The image is private, so the server needs a read-only token:

1. On GitHub go to **Settings → Developer settings → Personal access tokens →
   Tokens (classic) → Generate new token (classic)**.
2. Name it `eat VPS`, pick an expiry, tick only **`read:packages`**, and
   generate it.
3. On the server:

   ```bash
   $ echo "PASTE_THE_TOKEN" | docker login ghcr.io -u jcsa96 --password-stdin
   ```

   It should say `Login Succeeded`. Docker stores this, so it's a one-off.

## 4. Install the app

```bash
$ sudo mkdir -p /opt/eat/data
$ sudo chown -R $USER /opt/eat
$ sudo chown 1000:1000 /opt/eat/data      # the app runs as user 1000 inside the container
$ cd /opt/eat
```

Copy `deploy/compose.yaml` and `deploy/env.example` from this repository into
`/opt/eat`. From a computer with the repository checked out:

```bash
# on your computer
scp deploy/compose.yaml deploy/env.example YOUR_USER@YOUR_SERVER:/opt/eat/
```

(Or create the two files on the server with `nano` and paste their contents.)

Then on the server create the settings file:

```bash
$ cd /opt/eat
$ cp env.example .env
$ python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # copy the output
$ nano .env      # paste it as DJANGO_SECRET_KEY, and set your real subdomain in the other lines
$ chmod 600 .env
```

Port `8010` must be free. Check with `ss -ltn | grep 8010`; if something
prints, change `8010` in `compose.yaml` (and later in the Nginx file) to
another free port.

Start it:

```bash
$ docker compose pull
$ docker compose up -d
$ docker compose ps              # after ~20 s STATUS should say "healthy"
$ curl http://127.0.0.1:8010/healthz/     # prints: ok
```

Create your login (only you need one; friends just browse):

```bash
$ docker compose exec web python manage.py createsuperuser
```

## 5. Add the Nginx site

```bash
$ sudo cp /path/to/nginx-eat.conf /etc/nginx/sites-available/eat    # deploy/nginx-eat.conf from the repo
$ sudo sed -i 's/eat.example.es/eat.YOURDOMAIN.es/' /etc/nginx/sites-available/eat
$ sudo ln -s /etc/nginx/sites-available/eat /etc/nginx/sites-enabled/eat
$ sudo nginx -t && sudo systemctl reload nginx
```

If your Nginx keeps sites in `/etc/nginx/conf.d/` instead, copy the file there
as `eat.conf` and skip the `ln -s` line.

`http://eat.YOURDOMAIN.es` should now show the site (without HTTPS yet).

## 6. Turn on HTTPS

If Certbot is already installed for your other sites:

```bash
$ sudo certbot --nginx -d eat.YOURDOMAIN.es
```

Choose to redirect HTTP to HTTPS when asked. Certbot edits the Nginx file and
renews the certificate automatically. If Certbot isn't installed:
`sudo apt install certbot python3-certbot-nginx` first.

Open `https://eat.YOURDOMAIN.es`, then `https://eat.YOURDOMAIN.es/manage/` to
log in and start importing.

---

## If your Nginx runs in a Docker container

Then `127.0.0.1:8010` points at the Nginx container itself, not the server.
Instead, put both containers on a shared network:

1. In `compose.yaml`, remove the `ports:` lines and add:

   ```yaml
       networks: [proxy]

   networks:
     proxy:
       external: true
       name: YOUR_NGINX_NETWORK   # see: docker network ls
   ```

2. In the Nginx config use `proxy_pass http://eat-web-1:8000;`.
3. Get the certificate the same way you did for your other sites.

## Day-to-day

| Task | Command (in `/opt/eat`) |
| --- | --- |
| Update to the newest version now | `docker compose pull && docker compose up -d` |
| See the logs | `docker compose logs -f --tail 100` |
| Restart | `docker compose restart` |
| Back up the database | `cp data/db.sqlite3 ~/eat-backup-$(date +%F).sqlite3` |
| Change your password | `docker compose exec web python manage.py changepassword YOUR_USERNAME` |

Database changes (migrations) are applied automatically every time the
container starts. Step 4 of the plan adds automatic updates and nightly
backups.
