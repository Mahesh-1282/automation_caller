# Caller ↔ Tenent API contract

This is what `automation_caller` sends and what it expects back. It implements `../Tenent/docs/AUTOCALLER-BRIEF.md` §2. Where the brief left something open, the decision is marked **Decided here**.

The caller already speaks this contract:
- the client is `app/integrations/tenent_client.py`;
- an in-process fake that enforces it is `app/integrations/fake_tenent.py`;
- the tests are `tests/test_integrations.py`.

Build the Tenent endpoints so that the fake's behaviour and the real behaviour match.

## 1. Authentication

Every request carries two headers:

```
X-Caller-Timestamp: <unix seconds>
X-Caller-Signature: hex( HMAC_SHA256( CALLER_SHARED_SECRET, canonical ) )

canonical = timestamp + "\n" + METHOD + "\n" + path_with_query + "\n" + raw_body
```

- **Decided here: `path_with_query`** is the request target exactly as sent, including the query string, for example `/api/internal/caller/due-refresh?limit=50`. Without the query, an attacker could replay a signed `limit=1` as `limit=500`.
- `METHOD` is upper case.
- `raw_body` is the exact bytes received. GET has an empty body. Verify the signature against the raw text before parsing the JSON.
- Reject a request if `|now - timestamp| > 300` seconds, if the signature does not match (use a constant-time compare), or if the secret is unset. Return 401.
- `CALLER_SHARED_SECRET` is a 64-character random value. On Tenent it is a Cloudflare **Secret**, never a plain variable.

Test values (both are also checked in the caller's tests):

| secret | timestamp | method | path_with_query | body | signature |
|---|---|---|---|---|---|
| `test-secret` | `1700000000` | `GET` | `/api/internal/caller/due-refresh?limit=50` | (empty) | `facaa92133c8bc8dcac4d1f2cd5574fccdc5c9df6201d50e85e370431ed7049c` |
| `test-secret` | `1700000000` | `POST` | `/api/internal/caller/stock` | `{"idempotency_key":"k1","listing_id":"L1"}` | `1b52f2cc341d5198bd0df5bf871f53ee228680ebf831f33a2ccecef1473085c6` |

A reference check for the Worker (Web Crypto):

```ts
async function verifyCaller(req: Request, secret: string): Promise<string | null> {
  const ts = req.headers.get('X-Caller-Timestamp') ?? '';
  const sig = req.headers.get('X-Caller-Signature') ?? '';
  if (!secret || !/^\d+$/.test(ts) || Math.abs(Date.now() / 1000 - Number(ts)) > 300) return null;
  const url = new URL(req.url);
  const body = req.method === 'GET' ? '' : await req.text();
  const data = `${ts}\n${req.method.toUpperCase()}\n${url.pathname}${url.search}\n${body}`;
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret),
    { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const mac = new Uint8Array(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(data)));
  const hex = [...mac].map(b => b.toString(16).padStart(2, '0')).join('');
  if (hex.length !== sig.length) return null;
  let diff = 0;
  for (let i = 0; i < hex.length; i++) diff |= hex.charCodeAt(i) ^ sig.charCodeAt(i);
  return diff === 0 ? body : null;   // the verified raw body; JSON.parse it afterwards
}
```

## 2. Retries and idempotency

- The caller retries network errors, 429 and 5xx, up to 3 times with backoff. It never retries any other 4xx. Return 4xx only for "this request is wrong and will stay wrong".
- **Every POST carries `idempotency_key`.** **Decided here:** this includes `/opt-out` and `/review`.
  - The key is the call log ID, or `review-<id>` or `lead-<id>` for the secondary posts.
  - Store each key with its response. When a key repeats, return the stored response without applying the change again.
  - The fake keeps them in memory. Tenent needs a small table or KV entry for them, CREATE-only.

## 3. Endpoints

All paths are under `/api/internal/caller`. Every response is JSON.

| Method and path | Request | Response | What Tenent does |
|---|---|---|---|
| `GET /due-refresh?limit=50` | – | `[{listing_id, owner_id, phone_e164, owner_name, title, language_pref, variants:[{variant_id,label,price,stock_count,total_beds}], last_confirmed_at}]` | Returns listings whose `last_confirmed_at` is 15 or more days old **and** whose Telegram reminder went unanswered for 48 hours. `total_beds` comes from `meta.total_beds` and may be null. |
| `GET /due-onboarding?limit=30` | – | `[{lead_id, place_id, city_slug, area_slug, area_name, gender_guess, language_guess}]` | Returns `place_leads` rows with `status='queued'`. **No name and no phone**: the caller fetches them live from Google just before dialling. |
| `GET /amenities` | – | `[{key, label}]` | The hostel category `form_schema` toggles: the same list the bot uses. |
| `POST /stock` | `{idempotency_key, listing_id, call_log_id, variants:[{variant_id, stock_count}], confirm:true}` | `{ok, listing_id, last_confirmed_at}` | `applyOwnerAction('set_stock')` for each variant, then `'confirm'`. That rebuilds the snapshot and fires student alerts. 404 means an unknown listing; 400 means an unknown variant. |
| `POST /onboard` | see §4 | `{ok, listing_id, owner_id, claim_url}` | Finds or creates the owner, using the same path as `bot.ts → onContact`. Creates a **pending** listing and its variants, sets the lead to `onboarded`, and sends the photo link if `consent.whatsapp_sms`. Returns 400 when `consent.listing` is not true, or when a room label is not a category room type. |
| `POST /lead-status` | `{idempotency_key, lead_id, status, next_call_at?, note?, referred_phone?}` | `{ok}` | Updates `place_leads`. `status` is one of `calling, no_answer, unreachable, wrong_number, not_owner, declined, callback, already_listed`. `referred_phone` is a number a person on the call gave for the owner; store it on the lead. |
| `POST /opt-out` | `{idempotency_key, phone_e164, source:'call', reason}` | `{ok}` | Stops Telegram nudges for this owner, marks matching leads `opted_out`, and keeps the number on Tenent's own do-not-contact list. The caller has already written `automation_opt_outs` itself. |
| `POST /review` | `{idempotency_key, call_log_id, listing_id, proposed_changes, flag_reasons}` | `{ok}` | Sends the owner the Telegram "Please confirm: 2-sharing 3 free, 3-sharing 0 free?" message with ✓ / ✗ buttons. **Decided here:** the caller inserts the `automation_call_reviews` row itself before posting, so **do not insert a second row**. On ✓, apply the change through `applyOwnerAction` and set that review's `status='owner_confirmed'`. |

**Two `/review` reasons are not bed counts** (added after the scenario lab):

- `flag_reasons: ["owner_says_closed"]`, `proposed_changes: {listing_closed: true, owner_said}`: the owner said the hostel is sold, closed or under renovation. **Never delist automatically.** Alert the admin; a person confirms and hides the listing.
- `flag_reasons: ["wrong_number_on_listing"]`, `proposed_changes: {phone_wrong: true, owner_said}`: whoever answered said wrong number. Alert the admin to fix the listing's phone.

Onboarding calls where the person says the PG is closed or sold are sent as `POST /lead-status` with `status: "wrong_number"` and a `note` containing `not_running` (no new status value is needed).

The shape of `proposed_changes` is `{variant_id: {label, before, reported}}`.

## 4. The `/onboard` payload

```json
{
  "idempotency_key": "<call_log_id>",
  "lead_id": "ChIJ…",
  "call_log_id": "<uuid>",
  "phone_e164": "+919876543210",
  "language": "te-IN",
  "owner_name": "Ramesh",
  "role": "owner",
  "pg_name": "Sri Sai Boys PG",
  "gender": "Boys",
  "area_text": "near JNTU metro, KPHB 6th phase",
  "area_slug": "kphb",
  "rooms": [
    {"label": "2 Sharing", "price": 7500, "total_beds": 20, "free_beds": 3},
    {"label": "3 Sharing", "price": 6000, "total_beds": 30, "free_beds": 0}
  ],
  "food": {"available": true, "meals": ["Breakfast", "Dinner"], "type": ["Veg", "Non-Veg"]},
  "amenities": ["wifi", "hot_water", "washing_machine", "cctv"],
  "cost": {"deposit": 5000},
  "rules": {"entry_time": "10:30 PM"},
  "consent": {
    "listing": true, "refresh_calls": true, "whatsapp_sms": true,
    "recorded_at": "2026-12-10T11:42:05+05:30",
    "evidence": {"call_log_id": "<uuid>", "transcript_turn": 41, "audio_url": null}
  },
  "validation_report": {"passed": true, "layers": {"readback": true, "range": true, "jump": true, "auditor": 1.0}, "flags": []},
  "confidence": 1.0
}
```

The fields differ from the brief's example in four places, all **decided here**:
- **`role`** (`owner` or `manager`) is added. A manager may list the PG; the admin can see who agreed.
- **`validation_report.passed` and `flags`** are added. When the owner consented and confirmed the read-back but a check failed (for example rent outside ₹2,000–25,000, or a 2-sharing priced above a single), the caller **still** sends `/onboard`, with `passed: false` and the reasons.
  - The listing is pending either way, so it never goes live without an admin.
  - The admin queue should show the flags prominently.
  - Without listing consent or read-back confirmation, nothing is sent.
- **`label`** is one of `Single`, `2 Sharing`, `3 Sharing`, `4 Sharing`, `5+ Sharing`, `Dormitory`. AC versus non-AC is not asked on the onboarding call; `ac` appears under `amenities` when the owner says yes.
- **Keys that are not known are left out**, not sent as null. Examples: `cost.notice_period_days`, which isn't asked yet, and `rules.entry_time`, when the owner gave no gate time.

`pg_name` is the Google display name only after the owner said "yes, this is <name>". Otherwise it is the name the owner said. Either way, the owner provided or confirmed it.

## 5. Privacy promises the caller keeps (Tenent should keep them too)

- The caller never stores the phone it gets from Google. Job and log rows hold `sha256(E.164 + CALLER_PEPPER)`.
- The only raw numbers it sends are the two it is allowed to keep:
  - `phone_e164` in `/onboard`, which the owner agreed to list;
  - `/opt-out`, a number we must block.
- Call audio is consent evidence. Audio from other calls should expire after 90 days through a storage lifecycle rule plus the `audio_expires_at` soft flag in caller migration 002. No SQL DELETE is involved.
