# CFB Google Tag Manager — Infrastructure as Code

**Current, 4 November 2026:** web v75 and server v19 are published. Production CAPI has no test code and requires marketing consent; server triggers use Event Name/Client Name, confirmed callback events reach the Lead path, and browser/server event IDs are shared. Use `scripts/repair_booking_tracking.py` for the focused plan, not the broad reconciler. See [the repair and verification record](docs/booking-tracking-fix-2026-11-04.md). Existing website service-account access replaces the expired local OAuth configuration.

Automated configuration and management of Google Tag Manager containers for
Clínica Ferreira Borges (clinicaferreiraborges.pt).

## Architecture

```
clinicaferreiraborges.pt (website + booking widget)
        │
        ▼
┌─────────────────────────────────────┐
│  GTM Client Container (GTM-KR7TZT9G)  │
│                                        │
│  Triggers: 25 custom event triggers    │
│  Variables: 53 dataLayer variables     │
│  Tags:                                 │
│    • 23 GA4 Event tags                 │
│    • 2 Google Ads Conversion tags      │
│    • 1 Google Ads Contact Form tag     │
│    • 1 Conversion Linker               │
│    • 1 Facebook Pixel + Lead           │
│    • 1 Cookiebot CMP                   │
│    • 1 GTAG Google Ads (AW-*)          │
│    • 1 GTAG Google Analytics (GA4)     │
└────────────────┬────────────────────┘
                 │ (server_container_url)
                 ▼
┌─────────────────────────────────────┐
│  GTM Server Container (GTM-P68DQPCT)  │
│  https://gtm.clinicaferreiraborges.pt  │
│                                        │
│  Tags:                                 │
│    • Google Analytics GA4 (forwarding) │
│    • Facebook CAPI - Lead              │
│    • Facebook CAPI - Purchase          │
└─────────────────────────────────────┘
                 │
        ┌────────┼────────┐
        ▼        ▼        ▼
      GA4    Google Ads   Meta
```

## IDs and Accounts

| Resource | ID |
|----------|-----|
| GTM Account | `6227971986` (Clinica Ferreira Borges) |
| GTM Client Container | `GTM-KR7TZT9G` (container ID: `183471106`) |
| GTM Server Container | `GTM-P68DQPCT` (container ID: `233022298`) |
| GA4 Measurement ID | `G-EWCK0DY2S0` (via `{{MeasurementID}}` variable) |
| Google Ads Account | `2312778833` |
| Google Ads Conversion ID | `AW-16473068493` |
| Meta Pixel ID | `1276190730715371` |
| Cookiebot ID | `a6b93ef0-f24f-403f-9cd0-d7f47fec6ed1` |
| Server-side URL | `https://gtm.clinicaferreiraborges.pt` |

## Conversion Actions (Google Ads)

| Name | ID | Label | Category | Trigger Event |
|------|----|-------|----------|---------------|
| Booking Completed | `7571621647` | `cGEVCI-Ot5ocEM2n_K49` | BOOK_APPOINTMENT | `purchase` |
| Lead Captured | `7571621650` | `WDoHCJKOt5ocEM2n_K49` | SUBMIT_LEAD_FORM | `conversion` |
| Contact Form Submission | `6798701883` | `mAH6CLvq76kZEM2n_K49` | SUBMIT_LEAD_FORM | `conversion` |

## Event Sources

Events are pushed to `window.dataLayer` by two codebases:

### cfb-website-v3 (Next.js website)
- Loads GTM via `@next/third-parties/google`
- Initializes Google Consent Mode v2 (default: all denied)
- No custom dataLayer events yet (planned: `phone_call_click`, `directions_click`)

### cfb-booking-08 (Booking widget)
- Embedded as `<cfb-booking-widget>` web component with Shadow DOM
- Fires 21+ events through `lib/analytics/ga4-events.ts`
- Uses e-commerce pattern: `begin_checkout` → `select_item` → `add_to_cart` → `purchase`
- Meta Pixel Lead via `lib/analytics/meta-pixel.ts`
- Dispatches `booking-complete` / `booking-error` CustomEvents to parent page

### Event Flow (Booking Completion)
```
User completes booking
  → widget pushes {event: "purchase", transaction_id, items, ...} to dataLayer
  → widget pushes {event: "conversion", conversion_type: "Lead", ...} to dataLayer
  → GTM fires:
      • GA4 Event - purchase (→ GA4 via server-side)
      • Google Ads Conversion - purchase (client-side, label: cGEVCI-Ot5ocEM2n_K49)
      • Google Ads Conversion - conversion (client-side, label: WDoHCJKOt5ocEM2n_K49)
      • Facebook Pixel - Lead Conversion (client-side)
      • Facebook CAPI - Purchase (server-side)
      • Facebook CAPI - Lead (server-side)
```

## Project Structure

```
cfb-google-tag-manager/
├── apply.py                            # Main orchestrator
│                                       #   --plan     Preview (no API)
│                                       #   --apply    Apply to GTM
│                                       #   --publish  Publish version
│                                       #   --server   Target server container
│                                       #   --status   Show container state
├── requirements.txt                    # Python deps
├── config/
│   ├── gtm.yaml                        # Credentials + IDs (gitignored)
│   └── gtm.yaml.example                # Template
├── src/
│   ├── client.py                       # GTM API v2 auth + helpers
│   ├── events.py                       # Event definitions (central registry)
│   ├── variables.py                    # DataLayer variable sync
│   ├── triggers.py                     # Custom event trigger sync
│   ├── tags.py                         # GA4 + Ads + Meta tag sync
│   └── server_tags.py                  # Server-side tag sync
└── scripts/
    ├── setup_conversions.py            # Create Google Ads conversion actions
    ├── list_containers.py              # Discover GTM container IDs
    ├── review_ads_campaigns.py         # Cross-reference Ads campaigns vs tracking
    ├── test_conversion.py              # Verify GTM configuration (11 checks)
    ├── cleanup.py                      # Remove duplicates, fix measurement IDs
    ├── publish.py                      # Publish current workspace
    ├── generate_refresh_token.py       # OAuth token for GTM API
    └── get_conversion_labels.py        # Extract conversion labels from Ads
```

## Related Repositories

| Repo | Purpose |
|------|---------|
| `cfb-website-v3` | Next.js website (loads GTM, consent mode) |
| `cfb-booking-08` | Booking widget (fires all analytics events) |
| `cfb-marketing` | Google Ads campaign IaC (YAML → API sync, under `google/`), with Meta, TikTok and the creative library |
| `cfb-google-tag-manager` | This repo (GTM configuration + server deployment) |

All repos are siblings in the same parent directory.

## Common Operations

```bash
# Preview what would be configured (no API needed)
python apply.py --plan

# Show current container state
python apply.py --status

# Apply changes to client-side container
python apply.py --apply

# Apply and publish
python apply.py --apply --publish

# Configure server-side container
python apply.py --server --apply --publish

# Review Google Ads campaigns vs tracking coverage
python scripts/review_ads_campaigns.py

# Verify conversion tracking (11 automated checks)
python scripts/test_conversion.py

# Clean up duplicates
python scripts/cleanup.py
```

## Authentication

Uses OAuth 2.0 with refresh token (same Google Cloud project as cfb-marketing's Google Ads tooling).
The refresh token is stored in `config/gtm.yaml` (gitignored).

To regenerate:
```bash
python scripts/generate_refresh_token.py
```

The Google Cloud project (`121166128087`) must have the Tag Manager API enabled:
https://console.developers.google.com/apis/api/tagmanager.googleapis.com/overview?project=121166128087

## Consent Mode

Both the website and booking widget initialize Google Consent Mode v2 with
**all storage types denied by default**. Cookiebot manages consent and updates
the consent state. GTM respects consent before firing analytics/marketing tags.

## Notes

- The `MeasurementID` constant variable in GTM resolves to `G-EWCK0DY2S0` — all
  GA4 tags must reference `{{MeasurementID}}`, never a hardcoded measurement ID.
- The `ServerSideURL` constant resolves to `https://gtm.clinicaferreiraborges.pt`.
- Google Ads server-side conversion tracking requires a community template that
  cannot be installed via API. Client-side conversion tags handle this instead.
- GA4 is linked to Google Ads (linked 2026-01-20) for cross-platform conversion sharing.
- Campaign bidding is currently MAXIMIZE_CLICKS — switch to MAXIMIZE_CONVERSIONS
  once 15+ conversions/month are consistently recorded.
