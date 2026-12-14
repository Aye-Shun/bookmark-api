# Bookmark API

[![Tests](https://github.com/Aye-Shun/bookmark-api/actions/workflows/test.yml/badge.svg)](https://github.com/Aye-Shun/bookmark-api/actions/workflows/test.yml)
![Python 3.11–3.13](https://img.shields.io/badge/python-3.11%E2%80%933.13-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A small REST API for saving links. Each bookmark has a title, a URL and any number of tags. You can
search, filter, sort and page through them, and get counts per tag. It uses FastAPI and a local SQLite
file, and it's meant as a compact, tested example of a backend rather than a hosted service.

## Features

- CRUD for bookmarks, with URL validation and a 409 for a URL that's already saved
- Many-to-many tags (up to 10 per bookmark), trimmed and lowercased so `Python` and `python` match
- Filter by one or more tags, search titles and URLs with `q`, sort by date or title, page with
  `limit` and `offset`; `X-Total-Count` says how many match in all
- `/stats` with the number of bookmarks, how many have no tags, and how many use each tag
- The same error shape for every 4xx, including validation errors that name the failing field
- OpenAPI docs grouped by area, with request and response examples
- An automatic migration for databases made by the single-tag version
- 43 tests, Ruff, GitHub Actions on Python 3.11–3.13, and a Dockerfile

## Endpoints

| Method | Path | What it does |
|---|---|---|
| `POST` | `/bookmarks` | Save a bookmark. Returns 201, or 409 if the URL is already saved. |
| `GET` | `/bookmarks` | List bookmarks. Query: `tag` (repeatable), `q`, `sort`, `limit` (1–100, default 50), `offset`. |
| `GET` | `/bookmarks/{id}` | Get one bookmark, or 404. |
| `PUT` | `/bookmarks/{id}` | Replace every field. Leaving out `tags` clears them. |
| `DELETE` | `/bookmarks/{id}` | Delete one bookmark. Returns 204, or 404. |
| `GET` | `/stats` | Counts per tag, most used first. |
| `GET` | `/health` | Says the process is up. It doesn't check the database. |

`sort` is one of `-created_at` (newest first, the default), `created_at`, `title` or `-title`. Title
sorting ignores case. Repeating `tag` returns only bookmarks that have all of those tags.

Interactive docs are at [localhost:8000/docs](http://127.0.0.1:8000/docs) once it's running.

## Run locally

Python 3.11+. From this folder:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

On Windows, activate with `.venv\Scripts\activate`.

The default database file is `bookmarks.db` in the current folder. Set `BOOKMARK_DB` to another path in
an existing directory.

### With Docker

```sh
docker build -t bookmark-api .
docker run --rm -p 8000:8000 -v bookmark-data:/data bookmark-api
```

The container keeps its database at `/data/bookmarks.db`, so the named volume keeps your bookmarks
between runs.

## Example

```sh
curl -X POST http://127.0.0.1:8000/bookmarks \
  -H 'Content-Type: application/json' \
  -d '{"title":"Python docs","url":"https://docs.python.org/3/","tags":["python","reference"]}'
```

```json
{"id":1,"title":"Python docs","url":"https://docs.python.org/3/","tags":["python","reference"],"created_at":"2026-12-14T09:46:02.067Z"}
```

After saving a second bookmark tagged `sql` and `reference`:

```sh
curl 'http://127.0.0.1:8000/bookmarks?tag=reference&q=python&sort=title&limit=10'  # just Python docs
curl http://127.0.0.1:8000/stats
```

```json
{"bookmarks":2,"untagged":0,"tags":[{"tag":"reference","count":2},{"tag":"python","count":1},{"tag":"sql","count":1}]}
```

Errors all look like this:

```sh
curl -X POST http://127.0.0.1:8000/bookmarks \
  -H 'Content-Type: application/json' -d '{"title":"","url":"ftp://x"}'
```

```json
{"error":{"code":"validation_error","message":"Request is not valid","details":[{"field":"title","message":"String should have at least 1 character"},{"field":"url","message":"URL scheme should be 'http' or 'https'"}]}}
```

## Tests

```sh
pip install -r requirements-dev.txt
python -m pytest -q
ruff check . && ruff format --check .
```

Each test gets its own temporary database. They cover CRUD, validation, tags, search and sorting,
`/stats`, the error shape, the OpenAPI output and the migration from the single-tag schema.

## Design notes

```
app/
  main.py          create_app(): settings, routers, error handlers
  schemas.py       Pydantic models for requests, responses and errors
  routers/         bookmarks.py (CRUD and listing), health.py (/health and /stats)
  repository.py    all SQL, behind a BookmarkRepository class
  db.py            connections, tables and the migration
  errors.py        maps exceptions to the shared error shape
  deps.py          one connection per request, handed to routes as a repository
```

- **Routes don't write SQL.** They validate input with Pydantic and call the repository, which raises
  `NotFoundError` or `ConflictError`. `errors.py` turns those into 404 and 409 responses, so routes stay
  a few lines each.
- **One connection and one transaction per request.** If any step fails, nothing from that request is
  saved. SQLite's `UNIQUE` constraint on `url` is what catches duplicates, so two requests can't both
  save the same URL.
- **Tags are their own table.** `bookmark_tags` links bookmarks and tags, with `ON DELETE CASCADE`, and
  tags nobody uses any more are removed. A list request fetches the tags for the whole page in one extra
  query rather than one per bookmark.
- **Search is plain `LIKE`.** `%` and `_` in `q` are escaped, so they match literally. That's fine for a
  personal list; a large dataset would want SQLite's FTS5 instead.
- **Upgrading from the single-tag version.** On startup, a database with the old `tag` column is
  rebuilt: each bookmark keeps its ID, title, URL and date, and its tag becomes its only tag.
  `PRAGMA user_version` records that it ran. Clients can still send `"tag": "python"`; it's added to
  `tags`. Responses now have `tags` (a list) and no `tag`, and a bookmark saved without tags has none
  instead of `general`.
- **Validation.** URLs must use HTTP or HTTPS and are normalized by Pydantic (a bare domain gets a
  trailing `/`), so `https://example.com` and `https://example.com/` count as the same URL.

There are no accounts or authentication, so keep this on your own machine.

[MIT](LICENSE)
