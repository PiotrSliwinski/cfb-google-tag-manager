"""
GTM Tag Configuration

Creates tags in the GTM container:
  - GA4 Event tags for each tracked event
  - Google Ads Conversion tags for booking/lead conversions
  - Google Ads Conversion Linker tag
  - Meta Pixel tags (via custom HTML or GTM template) for Lead events
"""

from rich.console import Console

from src.client import api_call_with_retry, find_resource_by_name
from src.events import EVENT_DEFINITIONS, EventDef
from src.triggers import get_trigger_name, trigger_name_for_event

console = Console()

# Built-in trigger IDs
ALL_PAGES_TRIGGER_ID = "2147479553"


# ---------------------------------------------------------------------------
# Tag builders
# ---------------------------------------------------------------------------


def _build_ga4_event_params(event_def: EventDef) -> list[dict]:
    """Build the eventParameters list for a GA4 event tag."""
    params = []
    for var in event_def.ga4_params:
        params.append(
            {
                "type": "map",
                "map": [
                    {"type": "template", "key": "name", "value": var.dl_key},
                    {"type": "template", "key": "value", "value": f"{{{{{var.name}}}}}"},
                ],
            }
        )
    return params


def build_ga4_event_tag(
    event_def: EventDef, trigger_id: str, ga4_measurement_id: str
) -> dict:
    """Build a GA4 Event Tag (gaawe) resource body."""
    tag_name = f"GA4 Event - {event_def.ga4_event_name}"

    parameters = [
        {"type": "template", "key": "eventName", "value": event_def.ga4_event_name},
        {"type": "template", "key": "measurementIdOverride", "value": "{{MeasurementID}}"},
        {"type": "boolean", "key": "sendEcommerceData", "value": "false"},
    ]

    event_params = _build_ga4_event_params(event_def)
    if event_params:
        parameters.append(
            {"type": "list", "key": "eventParameters", "list": event_params}
        )

    # For e-commerce events, enable e-commerce data forwarding
    if event_def.event_name in ("purchase", "add_to_cart", "view_item_list", "select_item", "begin_checkout"):
        for p in parameters:
            if p.get("key") == "sendEcommerceData":
                p["value"] = "true"

    return {
        "name": tag_name,
        "type": "gaawe",
        "parameter": parameters,
        "firingTriggerId": [trigger_id],
    }


# Human-readable names for Google Ads Conversion tags
_ADS_TAG_DISPLAY_NAMES = {
    "phone_call_click": "Phone Call Click",
    "directions_click": "Directions Click",
}


def build_ads_conversion_tag(
    event_def: EventDef,
    trigger_id: str,
    conversion_id: str,
    conversion_label: str,
) -> dict:
    """Build a Google Ads Conversion Tracking Tag (awct) resource body."""
    display_name = _ADS_TAG_DISPLAY_NAMES.get(event_def.event_name, event_def.event_name)
    tag_name = f"Google Ads Conversion - {display_name}"

    # conversionId must be numeric only (strip "AW-" prefix)
    numeric_id = conversion_id.replace("AW-", "")

    parameters = [
        {"type": "template", "key": "conversionId", "value": numeric_id},
        {"type": "template", "key": "conversionLabel", "value": conversion_label},
        {"type": "boolean", "key": "enableConversionLinker", "value": "true"},
        {"type": "boolean", "key": "enableProductReporting", "value": "false"},
    ]

    # Add conversion value: dynamic from dataLayer for purchase, fixed for other events
    if event_def.event_name == "purchase":
        parameters.extend([
            {"type": "template", "key": "conversionValue", "value": "{{DLV - value}}"},
            {"type": "template", "key": "currencyCode", "value": "{{DLV - currency}}"},
            {"type": "template", "key": "orderId", "value": "{{DLV - transaction_id}}"},
        ])
    elif event_def.ads_conversion_value is not None:
        parameters.extend([
            {"type": "template", "key": "conversionValue", "value": str(event_def.ads_conversion_value)},
            {"type": "template", "key": "currencyCode", "value": event_def.ads_conversion_currency or "EUR"},
        ])

    return {
        "name": tag_name,
        "type": "awct",
        "parameter": parameters,
        "firingTriggerId": [trigger_id],
    }


def build_conversion_linker_tag() -> dict:
    """Build a Google Ads Conversion Linker tag that fires on all pages."""
    return {
        "name": "Conversion Linker",
        "type": "gclidw",
        "parameter": [
            {"type": "boolean", "key": "enableCrossDomain", "value": "false"},
            {"type": "boolean", "key": "enableUrlPassthrough", "value": "false"},
        ],
        "firingTriggerId": [ALL_PAGES_TRIGGER_ID],
    }


def build_meta_pixel_tag(
    event_def: EventDef,
    trigger_id: str,
    meta_pixel_id: str,
) -> dict:
    """
    Build a Meta Pixel event tag using Custom HTML.

    Since Meta Pixel is managed through GTM, we push the event via
    a dataLayer-based approach. The actual pixel is loaded via GTM's
    built-in Facebook/Meta template or custom HTML.
    """
    tag_name = f"Meta Pixel - {event_def.meta_event}"

    # Use Custom HTML to fire fbq() if Meta Pixel base code is loaded via GTM
    html = f"""<script>
  if (typeof fbq === 'function') {{
    fbq('track', '{event_def.meta_event}', {{
      content_name: {{{{DLV - content_name}}}},
      currency: {{{{DLV - currency}}}},
      value: {{{{DLV - value}}}}
    }}, {{ eventID: {{{{DLV - event_id}}}} }});
  }}
</script>"""

    return {
        "name": tag_name,
        "type": "html",
        "parameter": [
            {"type": "template", "key": "html", "value": html},
        ],
        "firingTriggerId": [trigger_id],
    }


# ---------------------------------------------------------------------------
# Sync logic
# ---------------------------------------------------------------------------


def sync_tags(
    service,
    workspace_path: str,
    existing_tags: list,
    trigger_map: dict,
    config: dict,
    dry_run: bool = False,
):
    """
    Create all tags (GA4 events, Ads conversions, Meta Pixel, Conversion Linker).

    Args:
        trigger_map: dict of trigger_name -> triggerId
        config: GTM config dict with measurement IDs and conversion IDs

    Returns (created, skipped) counts.
    """
    ga4_measurement_id = config.get("ga4_measurement_id", "")
    ads_conversion_id = config.get("google_ads_conversion_id", "")
    meta_pixel_id = config.get("meta_pixel_id", "")

    created = 0
    skipped = 0

    def _create_tag(body: dict):
        nonlocal created, skipped
        tag_name = body["name"]
        if find_resource_by_name(existing_tags, tag_name):
            console.print(f"  [dim]= {tag_name}[/dim] (exists)")
            skipped += 1
            return

        if dry_run:
            console.print(f"  [yellow]+ {tag_name}[/yellow] [dim](dry-run)[/dim]")
            created += 1
            return

        api_call_with_retry(
            service.accounts().containers().workspaces().tags().create(
                parent=workspace_path, body=body
            )
        )
        console.print(f"  [green]+ {tag_name}[/green]")
        created += 1

    # --- Conversion Linker (always needed for Google Ads) ---
    if ads_conversion_id:
        _create_tag(build_conversion_linker_tag())

    # --- Process each event ---
    for event_def in EVENT_DEFINITIONS:
        trig_name = get_trigger_name(event_def)
        trigger_id = trigger_map.get(trig_name)

        if not trigger_id:
            console.print(
                f"  [red]! {event_def.event_name}[/red] — trigger not found, skipping tags"
            )
            continue

        # GA4 event tag
        if event_def.ga4_event_name and ga4_measurement_id:
            body = build_ga4_event_tag(event_def, trigger_id, ga4_measurement_id)
            _create_tag(body)

        # Google Ads conversion tag
        if event_def.ads_conversion and ads_conversion_id:
            label_key = event_def.ads_conversion_label_key
            label = config.get(label_key, "") if label_key else ""
            if label:
                body = build_ads_conversion_tag(
                    event_def, trigger_id, ads_conversion_id, label
                )
                _create_tag(body)
            else:
                console.print(
                    f"  [yellow]! Google Ads Conversion - {event_def.event_name}[/yellow]"
                    f" — missing {label_key} in config, skipping"
                )

        # Meta Pixel tag
        if event_def.meta_event and meta_pixel_id:
            body = build_meta_pixel_tag(event_def, trigger_id, meta_pixel_id)
            _create_tag(body)

    return created, skipped
