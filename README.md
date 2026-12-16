# Eat

A small Django site listing the restaurants I recommend. It's private: friends
browse it through personal invite links, and only I can log in to add places
and rate them.

## What's here so far

### Privacy

Every page needs either the owner's login or a personal invite link
(`/i/<token>`), created under **Manage → Invites**. Opening a link shows an
"Open the list" button; pressing it unlocks the site on that device for a year.
(The button is there because WhatsApp and other apps open links themselves to
build previews; those visits never count as devices.) Each link works on a
limited number of devices (3 by default) and can expire. The Invites page lists
each device with its browser and IP address; removing a device, or cancelling
the whole link, locks it out straight away. Everyone else sees a "this site is private" page.

Each invite also has a short access code (like `GG8N-T2FW`, without look-alike
characters such as 0/O or 1/I). Typing it in the box on the "this site is
private" page does the same as pressing the link's button: it uses one of the
invite's devices and keeps that device in for a year. The code follows the link
in everything (device limit, expiry, cancelling). Ten wrong codes from one IP
address block further tries for 15 minutes.
Search engines are asked not to index anything (`robots.txt`, `X-Robots-Tag`).

### Browsing page (step 2)

The home page shows every restaurant as a list next to a map
([Leaflet](https://leafletjs.com/) with OpenStreetMap tiles, no API key).

- Filters: search, city, cuisine, tried / to try, price, and a minimum overall
  rating. Minimums for quality, value for money and service sit under
  "Quality, value and service".
- The filters are kept in the address bar, so a filtered view can be shared,
  e.g. `/?city=Madrid&overall=4`.
- Click a restaurant to see its individual ratings, notes and a link to Google
  Maps. Map pins show the overall rating, or "?" for places still to try.
- On phones the filters fold away and you switch between List and Map.

### About and Recommend pages

`/about/` (linked as **About** in the top bar) has two parts:

- **About the rating**: what quality, value for money and service mean, that
  they're judged against the price level, and a 0 to 5 scale (an image, `rating-scale.svg`, drawn by
  `scripts/make_rating_scale.py`) showing what
  an overall score means (0–3 don't go, 3–4 interesting, 4–5 great).
- **About me**: placeholder text for now, in
  `restaurants/templates/restaurants/about.html`.

`/recommend/` (linked as **Recommend**) lets friends suggest a place: they
paste a Google Maps link and say why they like it. The suggestion waits under
**Manage → Suggestions** (the menu shows how many are waiting). Approving it
adds the place to the "to try" list as if you'd added it: the link gives the
name and location, their comment becomes the notes, and their invite name goes
under "recommended by". Places already on the list, or already suggested, are
refused; each invite can have up to 10 suggestions waiting.

### Owner area (step 1)

- **Restaurants** with name, cuisine, price range, address, city, map
  coordinates, Google Maps link, notes, who recommended it, and a
  "to try / tried" status.
- **Ratings** from 0 to 5 with one decimal, like Google Maps: an overall
  rating, set on its own, plus quality, value for money and service. Pick
  them with half-star steps or type an exact value such as 4.3.
- **Owner area** at `/manage/` (login required):
  - add or edit a restaurant, with a **Fill from link** button that reads the
    name, address, city and coordinates from a Google Maps link;
  - a rating page with half-star pickers and boxes for exact values;
  - **Import links**: paste a WhatsApp chat (or any text) and every Google Maps
    link in it becomes a "to try" restaurant.
- Django's admin at `/admin/` as a fallback editor.

### How the Google Maps link reader works

No Google API key is needed. A shared link such as
`https://maps.app.goo.gl/…` redirects to a URL that contains the place name and
address. The address is then looked up on OpenStreetMap
([Nominatim](https://nominatim.org/)) to get coordinates and the city. If the
street address isn't found, it tries a few simpler versions and finally the
restaurant name plus the city. Anything it can't find stays blank for you to
fill in.

## Running it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=1
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Then open http://127.0.0.1:8000/manage/ and log in.

Run the tests with `DJANGO_DEBUG=1 python manage.py test`.

## Settings (environment variables)

| Variable | Purpose | Default |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Required in production | – |
| `DJANGO_DEBUG` | `1` for local development | `0` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names | `localhost,127.0.0.1` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | e.g. `https://eat.example.es` | – |
| `DATA_DIR` | Folder holding `db.sqlite3` | `./data` |
| `LOOKUP_USER_AGENT` | Sent to Google and OpenStreetMap | `eat-restaurant-guide/1.0` |
| `LOOKUP_LANGUAGE` | Language for city names from OpenStreetMap | `es` |

## Deployment (step 3)

The server keeps a git clone of this repository in `/opt/eat`, pulled with a
read-only deploy key, and builds the Docker image itself with
`docker compose up -d --build`. The app runs behind Nginx, with the SQLite
database in `/opt/eat/data`.

Follow [docs/DEPLOY.md](docs/DEPLOY.md) for the one-time server setup.

GitHub Actions runs the tests and checks that the Docker image still builds on
every push and pull request.

## Still to come

4. Automatic updates from GitHub and nightly backups.
