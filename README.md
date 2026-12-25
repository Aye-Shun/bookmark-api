# Bookmark API

An HTTP API for saving links and finding them again by tag or by searching the title and URL. It's written with FastAPI, and the data lives in one SQLite file.

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/overview-dark.svg"><img src="docs/overview-light.svg" alt="The API's seven routes, next to a request for bookmarks tagged python in title order and the three bookmarks it returns."></picture>

## Run it

You need Python 3.11 or newer. From this folder:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

On Windows, activate with `.venv\Scripts\activate`. The page at [localhost:8000/docs](http://127.0.0.1:8000/docs) lists every route and lets you try them.

Save a link:

```sh
curl -X POST http://127.0.0.1:8000/bookmarks \
  -H 'Content-Type: application/json' \
  -d '{"title":"Python docs","url":"https://docs.python.org/3","tags":["Python","reference"]}'
```

```json
{"id":1,"title":"Python docs","url":"https://docs.python.org/3","tags":["python","reference"],"created_at":"2026-12-24T19:45:33.621Z"}
```

Find it again. This returns a list with the same bookmark in it:

```sh
curl 'http://127.0.0.1:8000/bookmarks?tag=python&q=DOCS&sort=title&limit=10'
```

`tag` can be repeated to require several tags. `sort` is `newest` (the default), `oldest` or `title`. `limit` goes up to 100, and `offset` skips results for paging.

`/bookmarks/{id}` takes GET, PUT and DELETE. PUT replaces the whole bookmark, so leaving out `tags` removes them. `/stats` counts bookmarks per tag.

Every error the app returns has the same two keys. Posting an empty title with an `ftp://` URL gives a 422 and:

```json
{"error":"Request is not valid","details":[{"field":"title","message":"String should have at least 1 character"},{"field":"url","message":"URL scheme should be 'http' or 'https'"}]}
```

## Committing before the reply

A common way to hand routes a database connection in FastAPI is a dependency that yields it and commits afterwards. I open the transaction inside each route instead, because of when that commit runs. By default FastAPI finishes a `yield` dependency after the response has been sent. If the commit fails at that point, the client has already been told the save worked.

It's easy to make that happen. SQLite lets you insert while another program is reading the file, but the commit has to wait for the reader and eventually gives up. This is what the same POST returned from each version while a reader held the file open:

| Version | Response | Bookmarks saved |
|---|---|---|
| Commit in a `yield` dependency | 201 | 0 |
| Commit inside the route | 500 | 0 |

Neither one could save, but only the second says so. `test_a_save_that_cannot_commit_is_not_reported_as_saved` repeats this check. `Depends(..., scope="function")` also returned 500. I kept the `with` block because you can see in the route where the transaction ends.

## What counts as the same URL

The `url` column is unique, so SQLite rejects duplicates even when requests arrive together, and the API answers 409. URLs are normalized first: `https://EXAMPLE.com:443` and `https://example.com/` match. Addresses that could be different pages stay separate, including `http` and `https`, a trailing slash on a path, and `#part` links.

Any `http` or `https` address is accepted, including `localhost`. The server only stores links and never opens them. The exception is a URL with a password in it, which is refused because it would be saved and shown as plain text.

## Upgrading from the one-tag version

Files from version 1 are converted the first time the app starts. IDs and dates stay the same, and each old tag becomes the only entry in `tags`, in lowercase. The conversion is a single transaction, so a failure leaves the file unchanged. Version 1 can't write to a converted file, so copy it first if you might go back.

`GET /bookmarks?tag=python` works as before, and a POST or PUT can still send `"tag"`. Responses changed: `tag` is now `tags`, errors use `error` where they had `detail`, and a bookmark saved without a tag has none instead of `general`.

## Limits

- There are no accounts, so anyone who can reach the port can read and change everything. Keep it on your own machine.
- Search reads every row. With 10,000 bookmarks it took about 11 ms in a quick test.
- If a bookmark is added while you page through results, the next page can repeat one you've seen.
- `/health` says the process is running. It doesn't check the database.

The file is `bookmarks.db` in the current folder. Set `BOOKMARK_DB` to use another path in an existing folder.

## Tests

```sh
pip install -r requirements-dev.txt
python -m pytest -q
```

They use temporary databases and take a couple of seconds. `tests/test_upgrade.py` covers version 1 files, including an upgrade that fails halfway. GitHub Actions runs everything on Python 3.11, 3.13 and 3.14.

[MIT](LICENSE)
