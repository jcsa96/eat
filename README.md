# Eat

A small Django site listing the restaurants I recommend. Friends can browse it;
only I can log in to add places and rate them.

## What's here so far (step 1)

- **Restaurants** with name, cuisine, price range, address, city, map
  coordinates, Google Maps link, notes, who recommended it, and a
  "to try / tried" status.
- **Ratings** from 1 to 5 stars for quality, value for money and service. The
  overall rating is their average and is calculated automatically.
- **Owner area** at `/manage/` (login required):
  - add or edit a restaurant, with a **Fill from link** button that reads the
    name, address, city and coordinates from a Google Maps link;
  - a rating page with star pickers;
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

## Still to come

2. Public map and filters.
3. Docker deployment on the VPS behind Nginx.
4. Automatic updates from GitHub.
