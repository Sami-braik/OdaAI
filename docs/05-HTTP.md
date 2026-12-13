# 05 | HTTP contract and frontend handoff

Read [original examples](reference/API_CONTRACT.md), [exact TypeScript fields](reference/TYPES.md) and [client](reference/CLIENT.md). The frontend lives elsewhere. Do not require a frontend checkout to start the API. Document any newer client revision used. Base path /api/v1. Use exact slashless routes. Never redirect POST. Synchronous JSON success, no 202 polling or envelope for the assistant.

| Method and suffix | Input | Successful output |
|---|---|---|
| POST /uploads/photos | multipart/form-data, photos repeated 1–8 times | 201 {"photoIds":["uuid", "..."]} in original order |
| POST /room-analyses | application/json RoomRequest | 201 Understanding |
| POST /room-analyses/{analysisId}/confirm | application/json ConfirmRequest | 200 RoomResult |
| GET /categories | active only | 200 array of id, name, slug, productCount |
| GET /products | category slug or UUID, page, pageSize (1–50, default 20), optional maxPriceIls | 200 count, next, previous, results of Product (plus description), ordered by sku |
| GET /products/{id} | active product | 200 Product plus description, styles and categoryId |
| GET /health/live | no dependency I/O | 200 simple status |
| GET /health/ready | short database check | 200 or 503 without internal details |

The last five routes are proposed additions. Generate OpenAPI with drf-spectacular. Annotate each APIView method, multipart array, errors and nullable fields. Validate schema in CI. Include API examples and a Postman collection using baseUrl, one cookie jar and dynamic IDs. Do not hardcode UUIDs from documentation.

## Validation checklist

- Match enums exactly. Use strict boolean and finite number checks. Length and width 150–2000 cm, optional height null or 200–600. Support rectangle only. Require a door. Offsets ≥ 0, widths > 0 and sum within the correct wall. Reject overlapping openings on a wall. IDs unique within each list.
- Furniture label trimmed, unknown dimensions require both null in the initial input. Otherwise both positive. Empty furniture is valid. Validate goal, preferences and usage. Budget null if noBudget, positive otherwise. Preserve colors, avoid, styles and odaOnly. Reject undeclared fields on write serializers with documented errors. Bound payload sizes and free text. Verify actual fractional input behavior against UI before restricting to integers.
- Confirm only existing detected IDs once each. Require a decision for low confidence, preserve high defaults unless rejected. Answers may be omitted individually. Numeric answers arrive as strings. Normalize Arabic digits, reject invalid numeric values and unknown/duplicate question IDs. Validate choices against issued options. Store question bindings server-side.
- Use arrays even when empty. Use JSON numbers for priceIls and dimensions, strings for comparison values, null for missing images and old prices. Provide absolute public product URLs. Plan productId must match suggestions[].product.id. Never send private upload locations.

## Errors

```json
{"message":"Door width exceeds the wall length.","code":"invalid_opening","fields":{"room.openings.0.widthCm":["Check the door width."]}}
```

Language policy (2026-12-13, see README): error `message` and `fields` texts are English. Catalog content and customer-facing assistant text (summary, recommendations, warnings) stay Arabic. JSON keys and enum values are English.

400 invalid input, 403 denied origin/context, 404 absent or inaccessible record, 409 conflict, 413 oversized body, 415 unsupported request media type, 429 rate limited, 503 dependency unavailable without safe fallback. Keep message at top level even for framework and proxy failures where configurable. Log a correlation ID without private input.

## Guest ownership and browser setup

The supplied fetch client uses default same-origin credentials. For zero changes to its request bodies, serve /api and the frontend on one HTTPS origin. During development have the frontend owner configure Vite server.proxy for /api to http://127.0.0.1:8000, VITE_USE_MOCK=false and VITE_API_BASE_URL=/api/v1. Align trusted origin and proxy host handling. Restart Vite. The existing Vite config lacks this proxy. A separate backend checkout cannot install it automatically.

Issue a high-entropy signed guest cookie on initial upload, HttpOnly, SameSite=Lax, Secure in HTTPS, path /api/v1, short TTL. Store a keyed digest of the guest identifier. Verify signature, expiry and ownership on subsequent operations. For cookie-backed unsafe browser requests enforce explicit allowed Origin validation including initial upload, reject missing/null/untrusted origins and cross-site fetch metadata, test multipart CSRF attempts. Do not rely on CORS or DRF anonymous-session defaults. Keep Django admin session/CSRF protection intact. For authenticated session flows use Django's CSRF token handshake. CLI and Postman must send the trusted Origin and retain cookies. Keep guest permissions separate from admin.

If separate origins are unavoidable, coordinate credentials: 'include' on fetch, explicit credentialed CORS allowlist, cookie site policy and CSRF handling with the frontend owner. Never use wildcard credentialed origins. Phone localhost refers to the phone. Test on the intended host. Do not release uploads with globally readable IDs.
