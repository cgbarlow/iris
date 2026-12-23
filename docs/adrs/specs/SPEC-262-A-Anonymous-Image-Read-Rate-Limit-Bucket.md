# SPEC-262-A: Anonymous Image Reads Get Their Own Rate-Limit Bucket

Implements **[ADR-262](../ADR-262-Anonymous-Image-Read-Rate-Limit-Bucket.md)**.

## 1. Changes

| File | Change |
|------|--------|
| `backend/app/middleware/rate_limit.py` | `_ANON_MEDIA_PATHS` regex built from `ALLOWED_ENTITY_TYPES`. `_get_rate_category` returns `anon_media` for an anonymous `GET` that matches it, after the `anon_ai` check. `anon_media` added to `_CATEGORY_WINDOWS` (60 s) and to the middleware limits (default 300). |
| `backend/app/config.py` | `rate_limit_anon_media`, from `IRIS_RATE_LIMIT_ANON_MEDIA`, default `300`. |
| `backend/app/main.py` | Passes `anon_media=config.rate_limit_anon_media` to `RateLimitMiddleware`. |
| `docs/api.md`, `docs/deployment-render-supabase.md`, `.env.example`, `README.md` | List the new bucket and variable. |

## 2. Classification

| Request | Bucket |
|---------|--------|
| Anonymous `GET /api/images/{image_id}` | `anon_media` |
| Anonymous `GET /api/{collection,set,package,diagram,element}/{id}/images` | `anon_media` |
| Anonymous `POST /api/images`, `POST .../images`, `POST .../images/attach`, `DELETE .../images/{attachment_id}` | `anon` (the routes then return 401) |
| Anonymous `GET` of any other path, including `/api/elements/{id}/images` | `anon` |
| Any image read with a PAT | `pat` |
| Any image read with another bearer token | `general` |

## 3. Tests (TDD)

- `backend/tests/test_tokens/test_rate_limit_bucket.py::TestAnonMediaBucket`:
  both paths for every entity type; non-GET methods; near-miss paths; PAT and
  JWT image reads.
- `backend/tests/test_rate_limit.py::TestAnonMediaRateLimit`: image reads
  still work when `anon` is used up, do not use up `anon`, and get a `429`
  with `Retry-After: 60` over their own limit.
- `backend/tests/test_rate_limit.py::TestAnonMediaConfig`: default 300 and
  the environment override.

## 4. Acceptance criteria

- An anonymous client can list an element's images and fetch 70 images in a
  minute with the default settings.
- No other bucket's classification, limit or window changes.
