# ADR-262: Anonymous Image Reads Get Their Own Rate-Limit Bucket

| Field | Value |
|-------|-------|
| **Decision ID** | ADR-262 |
| **Initiative** | A static-site build that reads a set's images must not be throttled |
| **Proposed By** | Product owner (2026-12-23) |
| **Date** | 2026-12-23 |
| **Status** | Approved |

---

## ADR (WH(Y) Statement format)

**In the context of** the rate-limit middleware (SPEC-005-B, ADR-123,
ADR-127, ADR-129), where every anonymous request other than an AI ask
shares the `anon` bucket (`IRIS_RATE_LIMIT_ANON`, 30 per IP per 60 s), and
the two public image reads: `GET /api/images/{image_id}` (ADR-145), which
serves image bytes, and `GET /api/{entity_type}/{entity_id}/images`
(ADR-209), which lists an entity's attachments,

**facing** a static-site build that reads a set's export, then for each
element lists its images and fetches each image. That is about 70 anonymous
requests in a few seconds. The build got `429` responses part-way and
published pages without their images. A browser showing a page with many
inline images can hit the same limit,

**we decided to** add an `anon_media` bucket:

1. It holds anonymous `GET` requests whose path is exactly
   `/api/images/{image_id}` or `/api/{entity_type}/{entity_id}/images`, with
   `entity_type` one of the five that ADR-209 allows. The pattern takes the
   entity types from `ALLOWED_ENTITY_TYPES`, so it cannot drift from the
   router.
2. Its limit is `IRIS_RATE_LIMIT_ANON_MEDIA`, default 300 per IP, over a
   60 s window.
3. Uploads, attaches and detaches, other methods, and authenticated image
   reads keep their current buckets. `anon_ai` and `anon` are unchanged,

**and neglected** (a) raising `IRIS_RATE_LIMIT_ANON`. Rejected: it loosens
every anonymous read, including search and exports, to serve one cheap,
cacheable kind of request; (b) having the build sign in with a PAT.
Rejected: a public site should not hold a credential to read public
content, and the browser case would still hit the limit; (c) exempting image
reads from rate limiting. Rejected: they are still database reads, and an
unbounded public endpoint invites scraping; (d) a prefix match on
`/api/images`. Rejected: it would also catch the upload route and any future
image route,

**to achieve** image-heavy public pages and builds that load every image,
while keeping the existing anonymous limits for everything else,

**accepting that** an anonymous caller can make up to 300 image reads a
minute on top of its `anon` allowance. Image bytes are served with a
one-year immutable `Cache-Control`, so repeat views mostly do not reach the
backend.

---

## Consequences

- One new optional environment variable, `IRIS_RATE_LIMIT_ANON_MEDIA`. No
  schema change, no new endpoint.
- Buckets stay independent: using up `anon_media` never blocks `anon`, and
  the other way round.
- Limits are per process memory, like the other buckets. A restart resets
  them.

## Dependencies

- SPEC-005-B (sliding-window rate limiting), ADR-123 (anonymous reads),
  ADR-129 (bucket split), ADR-145 (image serving), ADR-209 (entity image
  attachments), ADR-246 (`anon_ai` covers only the ask routes).

## References

- Implementation spec: [SPEC-262-A](./specs/SPEC-262-A-Anonymous-Image-Read-Rate-Limit-Bucket.md)
