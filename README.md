# GAMEFLOW — web app

Management web application for **GAMEFLOW**, a fictional distributor of gaming products
(consoles, games, controllers, accessories). It is the bonus part of a university
database project (EIJV – UPJV, *Cycle Ingénieur Logistique Innovante et Supply Chain*,
2026–2027): the relational model designed in Merise and implemented in Microsoft Access
is reused **as is** in PostgreSQL and exploited through a real web interface.

![stack](https://img.shields.io/badge/Flask-3.1-7A2CF0) ![db](https://img.shields.io/badge/PostgreSQL-16-CC2A9D) ![tests](https://img.shields.io/badge/tests-pytest-F75175)

## Features

| Area | What you can do |
|---|---|
| Dashboard | revenue, orders, average basket, revenue per category and per month, stock alerts, late deliveries, top sales |
| Clients | search, create, edit, delete (refused when the client has orders), order history |
| Catalogue | filter by category / platform, sort, product sheet with stock per warehouse, sales, purchase history and margin |
| Pictures | every product gets a generated pixel-art picture (category + brand colours); an admin can upload a real photo |
| Compatibility | product × platform matrix built from the `COMPATIBLE` link table |
| Orders | multi-line order entry with live total, invoice, shipping from a warehouse, delivery confirmation, cancellation |
| Stock | stock per warehouse, stock value, alerts under the minimum, movement history, manual adjustments |
| Supplies | purchase orders to suppliers, partial or full reception into a warehouse |
| SQL | the SELECT queries of the report (R09 → R20, R16bis) executed live with their code |

Business rules are transactional: shipping an order debits the stock of the chosen
warehouse, writes one `MOUVEMENT_STOCK` row per line and creates the `LIVRAISON`;
if one product is missing, nothing is written at all.

## Data model

The 14 tables, 13 foreign keys, primary/composite keys and `UNIQUE` constraints are
exactly those of the relational model (`sql/schema.sql`). Referential integrity is
enforced without cascade, like in Access. The 511 records were exported from
`GAMEFLOW.accdb` (`data/access_export.json`) and are loaded on first start.

Two technical tables, kept apart with the `APP_` prefix, support the web app only:
`APP_UTILISATEUR` (accounts, salted password hashes) and `APP_IMAGE_PRODUIT` (photos).

## Security

- login required on every page, two roles: `admin` (read/write) and `lecteur` (read-only demo)
- passwords hashed with Werkzeug (scrypt/pbkdf2), never stored in clear
- CSRF token on every form, local-only redirects after login
- parameterised SQL everywhere (psycopg 3), HTTP-only / SameSite session cookie
- secrets come from environment variables, never from the code

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# a local PostgreSQL with an empty database called "gameflow"
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/gameflow
export SECRET_KEY=dev ADMIN_PASSWORD=admin123 DEMO_PASSWORD=demo123
python manage.py init-db          # tables + 511 records + admin/demo accounts
flask --app wsgi run --debug      # http://127.0.0.1:5000
```

`python manage.py init-db --reset` reloads the original dataset.
`python manage.py create-user LOGIN "Name" PASSWORD admin|lecteur` adds an account.

## Tests

```bash
createdb gameflow_test
export TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/gameflow_test
python -m pytest -v
```

32 tests: the database matches the Access file (counts, keys, money conversion, stock =
entries − exits), authentication and roles, CSRF, every page, and the business scenarios
(order → shipping → delivery, insufficient stock, partial reception, integrity errors,
results of the report queries, image cache). They run on every push with GitHub Actions.

## Deploy on Render

1. Push this repository to GitHub.
2. On Render: **New → Blueprint**, select the repository (`render.yaml` creates the web
   service in Frankfurt, next to the database).
3. Fill in `ADMIN_PASSWORD`, `DEMO_PASSWORD` and `DATABASE_URL` (a free PostgreSQL from
   [Neon](https://neon.com), region Frankfurt) when asked, then deploy.

The start command runs `init-db` before Gunicorn; it is idempotent, so restarts never
duplicate data. Note: a free Render web service sleeps after 15 min of inactivity (the first visit
takes about a minute to wake it up) and Neon suspends an idle database after 5 minutes.

## Project structure

```
gameflow/            Flask application
  views/             one blueprint per area (clients, produits, commandes, stock, logistique, requetes)
  services.py        business rules (orders, shipping, receptions, stock movements)
  sprites.py         pixel-art product pictures (SVG)
  templates/ static/ Jinja templates, CSS, JS, self-hosted fonts
sql/                 schema.sql (14 tables) + app_schema.sql
data/                dataset exported from GAMEFLOW.accdb
tests/               pytest suite
manage.py            init-db / create-user commands
```

Authors: Ahmed Amine BOUTKHIL, Oriyomi SABI OLOGOU — supervised by Mme Ahlem ABOUD.
