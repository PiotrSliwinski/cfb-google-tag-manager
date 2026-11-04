# Booking tracking repairs — 4 November 2026

Authorized by the owner's follow-up to the CFB ads investigation. Published and read back: **web v75**, previously v74; **server v19**, previously v18.

## Confirmed faults and repairs

- Both production CAPI tags referenced a constant test-event code. That parameter was removed from Lead and Purchase. The old diagnostic constant remains unused; neither production sender references it. Meta's test response explicitly warns against including a test code in production traffic.
- Purchase used a browser-style custom-event condition in the server container. It now matches the server's **Event Name = purchase** and **Client Name = GA4**. The Lead condition is also scoped to GA4.
- Both CAPI tags now require marketing consent using the installed template's supported consent setting. Existing senders, pixel ID, access-token variable and event data mapping were preserved.
- Browser Lead supplied `event_id` as an event property. It now supplies the shared ID in Meta's fourth-argument `{eventID: ...}` options for browser/server deduplication.
- A shared event-ID variable uses `booking_<transaction_id>` for purchases, avoiding a stale lead ID from GTM's retained data model. Lead events reuse their explicit event ID or the existing per-event ID template. The GA4 event tags forward the same ID to the existing server sender.
- The existing confirmed-lead trigger now accepts `conversion` and `generate_lead`. This covers the landing page's successful callback submission. Form starts, errors, selected slots and purchases do not satisfy that Lead trigger. Google campaigns retain their booking-only custom goals.

No second Purchase sender was added. No patient contacts were forwarded by this work. The same existing service account used by the main website recovered GTM access; the ignored local GTM config now uses that existing credential instead of the expired OAuth configuration. No access grant or new credential was created.

## Verification and limits

Five focused regression tests pass, covering production test-code removal, consent, server trigger semantics, success-only lead events, stable booking IDs and browser deduplication options. A Node execution check verifies that a stale lead ID cannot replace a purchase's booking ID.

The focused repair script uses isolated workspaces, refuses unrelated candidate changes or published-version drift, compiles before publication, and verifies every changed field after publication. The public web container returns v75 with the new event-ID logic and Lead event pattern.

Meta accepted **two fictional, explicitly test-coded events** (Lead and Purchase), HTTP 200, `events_received=2`, through the existing CAPI credential. Its response also says the old code does not match an active Test Events session, so this is an API receipt check, not a claim that the events appeared in Events Manager. No actual booking was submitted and no real-patient conversion was replayed. Full real-click attribution, platform deduplication and the next genuine booking still require reconciliation.

Source: `src/booking_tracking.py`, `scripts/repair_booking_tracking.py`, corrected builders in `src/server_tags.py` and `src/tags.py`, and `tests/test_booking_tracking.py`. The default repair command reads a plan; `--apply` is the publishing action. Its `--resume` option only resumes the output directory's own unpublished workspace.

Private evidence and exact rollback versions are in sibling `cfb-google-ads/data/reviews/2026-11-04-fixes/gtm-repair/`. Rollback is to publish web v74 and server v18 after reviewing live state; that restores the old behavior and defects. The public site and booking API were not replaced by the GTM repair.

**Facts:** published versions and field readback, public v75, two API-accepted test events, and passing regression tests.

**Hypotheses:** the stale test code and server Purchase condition contributed to missing Meta purchase attribution. Their share of historical loss is not measured.

**MISSING:** active Events Manager test-session visibility, a genuine consented paid-click booking receipt, campaign attribution and live browser/server deduplication evidence.
