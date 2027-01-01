# Survey photo inbox

A phone web page for collecting photos of buildings with position and compass heading, into an inbox on your
own server. Login is through **Cloudflare Access**, which you need to have (domain and tunnel included).

## Run

    cp .env.example .env      # fill in
    mkdir -p data && docker compose up -d --build

## Use

Open the page, sign in through Cloudflare Access, tap **Start camera and sensors** and allow camera, location and
motion. The overlay shows where the back camera points and the GPS accuracy. Take the photo, add a note, **Upload**.

- iPhone: tilt the phone to a fairly flat position for a moment after starting (and after switching apps).
  iOS only gives a trustworthy compass reference then; until it has one the readout says so.
- Wave the phone in a figure eight if the heading looks wrong, and stay away from metal.
- Unsent photos are kept on the phone (IndexedDB) and retried. Don't clear website data while any are waiting.
- A new shot queues the previous unsent draft for upload.

## Cloudflare setup (dashboard, once)

Create the Access application **before** the tunnel route. Menu names as in Cloudflare's docs on 2026-12-31.

1. Zero Trust > Access controls > Applications > Create new application > Self-hosted and private >
   Add public hostname: subdomain `survey`, your domain.
2. Access policy: Action Allow, Include > Emails > your own address, nothing else.
3. Login method One-time PIN (or an identity provider you already use). Session duration 1 month.
4. Cookie settings: HttpOnly on, SameSite Lax. Create.
5. Edit the application > Additional settings > copy the **Application Audience (AUD) Tag**.
6. Zero Trust > Settings: note the team name; the team domain is `<name>.cloudflareaccess.com`.
7. Networking > Tunnels > your tunnel > Routes > Add route > Published application: subdomain `survey`,
   your domain, Service URL the address in `SURVEY_BIND`, e.g. `http://172.17.0.1:8096`. Leave the HTTP Host header override empty.
8. Put the team domain and AUD tag in `.env` on the server and run `docker compose up -d` there.

## Inbox

In `data/` next to `compose.yaml`:

    inbox/<id>.jpg    the photo, byte for byte as the phone sent it
    inbox/<id>.json   sidecar; written last, so if it exists the photo is complete
    thumbs/<id>.jpg   320 px thumbnail for the page

`<id>` is `YYYYMMDDTHHMMSSZ-<8 hex>` (time received, UTC).

| field | meaning |
|---|---|
| `status` | `new` when stored; set to `processed` once used |
| `time`, `received_at` | when the shot was taken (phone clock), when it arrived |
| `lat`, `lon`, `accuracy_m`, `position_age_s`, `altitude_m` | GPS fix at the moment of the shot |
| `heading` | degrees clockwise from **magnetic** north, the way the back camera faced; may be null |
| `heading_source` | `android-absolute`, `ios-calibrated`, `ios-compass-raw` (uncalibrated), `none` |
| `heading_trust` | `good`, `low`, `none` |
| `heading_accuracy_deg`, `pitch_deg`, `screen_angle`, `orientation_raw` | to re-check the heading later |
| `capture_method` | `viewfinder`, or `file` (heading and position read at the tap before the camera app opened; trust low) |
| `file_modified` | for `file`: the file's own timestamp; an old one means it was picked from the library |
| `note`, `client_id`, `width`, `height`, `bytes` | |

True heading = magnetic + local declination.

The [photo-build skill](../skill/photo-build/README.md) reads this inbox over SSH and marks photos processed.

## Security

- Login is Cloudflare Access. The server also verifies `Cf-Access-Jwt-Assertion` on every request (RS256 against
  the team's certs, `aud`, `iss`, `exp`) and ignores the email header. With `CF_TEAM_DOMAIN` or `CF_ACCESS_AUD`
  unset it refuses everything with 503. No password or secret is stored.
- Writes need a CSRF token tied to the Access identity and a matching `Origin`.
- Uploads are limited to 15 MB / 40 megapixels and must decode as JPEG. File names are made by the server.
- The port is published on `SURVEY_BIND` only (localhost by default). The container is non-root, read-only
  apart from `data/`, without capabilities, and labelled to be skipped by Watchtower. It needs outbound HTTPS for the certs.

## If iPhone says location is denied

Check Settings > Privacy & Security > Location Services (on, and Safari Websites set to While Using), and
Settings > Apps > Safari > Location. Open the page in Safari rather than inside another app, then tap the
**Position** line to ask again.

## Tests

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python -m unittest discover -s tests
    node --test tests/test_heading.js
    .venv/bin/python tests/browser.py page.png   # headless Chromium, fake camera and sensors

