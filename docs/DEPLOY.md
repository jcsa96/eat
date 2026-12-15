# Deploying Eat on the VPS

This sets the app up at `https://eat.<your-domain>.es`, next to the services
already running on the server. It takes about 20 minutes.

How it fits together:

```
GitHub (jcsa96/eat) ──git pull, read-only deploy key──> /opt/eat on the server
                                                          │  docker compose build
browser ──HTTPS──> Nginx (port 443) ──> container "eat-web-1" on 127.0.0.1:8010
                                          └── /opt/eat/data/db.sqlite3  (your restaurants)
```

The server keeps a git clone of the repository and builds the Docker image
from it. It reaches GitHub with an SSH **deploy key**: a key that can read
this one repository and nothing else.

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

## 2. Create the deploy key

On the server, as the user that will run the app (the one in the `docker`
group):

```bash
$ ssh-keygen -t ed25519 -f ~/.ssh/eat_deploy -N "" -C "eat VPS deploy key"
$ cat >> ~/.ssh/config <<'EOF'

Host github-eat
    HostName github.com
    User git
    IdentityFile ~/.ssh/eat_deploy
    IdentitiesOnly yes
EOF
$ chmod 600 ~/.ssh/config
$ cat ~/.ssh/eat_deploy.pub
```

Copy the line that `cat` prints (it starts with `ssh-ed25519`). On GitHub open
**jcsa96/eat → Settings → Deploy keys → Add deploy key**, give it the title
`eat VPS`, paste the line, leave **Allow write access unticked**, and save.

Check it works:

```bash
$ ssh -T github-eat
```

It should answer `Hi jcsa96/eat! You've successfully authenticated…`. (Type
`yes` if it asks whether to trust github.com.)

The `github-eat` name makes git use this key for this repository only, so it
doesn't clash with any other GitHub key on the server.

## 3. Clone and configure

```bash
$ sudo mkdir -p /opt/eat && sudo chown $USER /opt/eat
$ git clone github-eat:jcsa96/eat.git /opt/eat
$ cd /opt/eat
$ mkdir data && sudo chown 1000:1000 data    # the app runs as user 1000 inside the container
```

Create the settings file:

```bash
$ cp deploy/env.example .env
$ python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # copy the output
$ nano .env      # paste it as DJANGO_SECRET_KEY, and set your real subdomain in the other lines
$ chmod 600 .env
```

`.env` and `data/` are in `.gitignore`, so `git pull` never touches them.

Port `8010` must be free. Check with `ss -ltn | grep 8010`; if something
prints, see "Using a different port" at the end.

## 4. Build and start

```bash
$ docker compose up -d --build        # the first build takes a minute or two
$ docker compose ps                   # after ~20 s STATUS should say "healthy"
$ curl http://127.0.0.1:8010/healthz/ # prints: ok
```

Create your login (only you need one; friends just browse):

```bash
$ docker compose exec web python manage.py createsuperuser
```

## 5. Add the Nginx site

```bash
$ sudo cp /opt/eat/deploy/nginx-eat.conf /etc/nginx/sites-available/eat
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
Put both containers on a shared network instead. Don't edit `compose.yaml`
(that would conflict with `git pull`); create `/opt/eat/compose.override.yaml`,
which Docker Compose reads automatically and git ignores:

```yaml
services:
  web:
    ports: !reset []
    networks: [proxy]

networks:
  proxy:
    external: true
    name: YOUR_NGINX_NETWORK   # see: docker network ls
```

Then use `proxy_pass http://eat-web-1:8000;` in the Nginx config, and get the
certificate the same way you did for your other sites.

## Using a different port

Create `/opt/eat/compose.override.yaml`:

```yaml
services:
  web:
    ports: !override
      - "127.0.0.1:8020:8000"
```

and change `8010` to `8020` in the Nginx file.

## Day-to-day

| Task | Command (in `/opt/eat`) |
| --- | --- |
| Update to the newest version now | `git pull && docker compose up -d --build` |
| See the logs | `docker compose logs -f --tail 100` |
| Restart | `docker compose restart` |
| Back up the database | `cp data/db.sqlite3 ~/eat-backup-$(date +%F).sqlite3` |
| Change your password | `docker compose exec web python manage.py changepassword YOUR_USERNAME` |

Database changes (migrations) are applied automatically every time the
container starts. Step 4 of the plan adds automatic updates and nightly
backups.
