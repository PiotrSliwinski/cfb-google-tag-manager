"""
Server-Side GTM Tag Configuration

Configures tags in the server-side container (GTM-P68DQPCT) to forward
events received from the client-side container to:
  - Google Ads Conversion API (server-side)
  - Facebook Conversions API (CAPI) for booking events
"""

from rich.console import Console

from src.client import api_call_with_retry, find_resource_by_name

console = Console()


def build_server_ads_conversion_tag(
    name: str,
    trigger_id: str,
    conversion_id: str,
    conversion_label: str,
    include_value: bool = False,
) -> dict:
    """
    Build a server-side Google Ads Conversion tag using the googtag type.

    Server-side containers use googtag with event_settings to map
    conversion events to specific send_to destinations.
    """
    send_to = f"{conversion_id}/{conversion_label}"

    event_settings = [
        {
            "type": "map",
            "map": [
                {"type": "template", "key": "parameter", "value": "send_to"},
                {"type": "template", "key": "parameterValue", "value": send_to},
            ],
        },
    ]

    if include_value:
        event_settings.extend([
            {
                "type": "map",
                "map": [
                    {"type": "template", "key": "parameter", "value": "value"},
                    {"type": "template", "key": "parameterValue", "value": "{{Event Data - value}}"},
                ],
            },
            {
                "type": "map",
                "map": [
                    {"type": "template", "key": "parameter", "value": "currency"},
                    {"type": "template", "key": "parameterValue", "value": "{{Event Data - currency}}"},
                ],
            },
            {
                "type": "map",
                "map": [
                    {"type": "template", "key": "parameter", "value": "transaction_id"},
                    {"type": "template", "key": "parameterValue", "value": "{{Event Data - transaction_id}}"},
                ],
            },
        ])

    return {
        "name": name,
        "type": "googtag",
        "parameter": [
            {"type": "template", "key": "tagId", "value": conversion_id},
            {"type": "list", "key": "eventSettingsTable", "list": event_settings},
        ],
        "firingTriggerId": [trigger_id],
    }


def build_server_event_trigger(event_name: str, trigger_name: str) -> dict:
    """Build a server-side trigger that fires on a specific event name."""
    return {
        "name": trigger_name,
        "type": "always",
        "filter": [
            {
                "type": "equals",
                "parameter": [
                    {"type": "template", "key": "arg0", "value": "{{Event Name}}"},
                    {"type": "template", "key": "arg1", "value": event_name},
                ],
            },
            {
                "type": "equals",
                "parameter": [
                    {"type": "template", "key": "arg0", "value": "{{Client Name}}"},
                    {"type": "template", "key": "arg1", "value": "GA4"},
                ],
            },
        ],
    }


def build_facebook_capi_purchase_tag(trigger_id: str) -> dict:
    """
    Build a Facebook CAPI Purchase tag using the installed Stape.io template (cvt_5TP8W).

    Modeled after the existing "Facebook CAPI - Lead" tag structure.
    """
    return {
        "name": "Facebook CAPI - Purchase",
        "type": "cvt_5TP8W",
        "parameter": [
            {"type": "template", "key": "logType", "value": "debug"},
            {"type": "template", "key": "adStorageConsent", "value": "required"},
            {"type": "template", "key": "eventNameStandard", "value": "Purchase"},
            {"type": "boolean", "key": "generateFbp", "value": "true"},
            {"type": "boolean", "key": "overrideCookieDomain", "value": "false"},
            {"type": "template", "key": "accessToken", "value": "{{MetaAuthToken}}"},
            {"type": "boolean", "key": "useAppSecretProof", "value": "false"},
            {"type": "template", "key": "inheritEventName", "value": "override"},
            {"type": "template", "key": "actionSource", "value": "website"},
            {"type": "template", "key": "pixelId", "value": "{{MetaPixelId}}"},
            {"type": "boolean", "key": "useHttpOnlyCookie", "value": "false"},
            {"type": "template", "key": "itemIdKey", "value": ""},
            {"type": "boolean", "key": "useOptimisticScenario", "value": "false"},
            {"type": "template", "key": "bigQueryLogType", "value": "no"},
            {"type": "template", "key": "eventName", "value": "standard"},
            {
                "type": "list",
                "key": "serverEventDataList",
                "list": [
                    {
                        "type": "map",
                        "map": [
                            {"type": "template", "key": "name", "value": "event_id"},
                            {"type": "template", "key": "value", "value": "{{Event Data - event_id}}"},
                        ],
                    },
                    {
                        "type": "map",
                        "map": [
                            {"type": "template", "key": "name", "value": "value"},
                            {"type": "template", "key": "value", "value": "{{Event Data - value}}"},
                        ],
                    },
                    {
                        "type": "map",
                        "map": [
                            {"type": "template", "key": "name", "value": "currency"},
                            {"type": "template", "key": "value", "value": "{{Event Data - currency}}"},
                        ],
                    },
                    {
                        "type": "map",
                        "map": [
                            {"type": "template", "key": "name", "value": "content_name"},
                            {"type": "template", "key": "value", "value": "{{Event Data - content_name}}"},
                        ],
                    },
                ],
            },
            {"type": "boolean", "key": "enableMultipixelSetup", "value": "false"},
            {"type": "boolean", "key": "enableEventEnhancement", "value": "true"},
        ],
        "firingTriggerId": [trigger_id],
    }


def build_server_event_data_variable(name: str, event_data_key: str) -> dict:
    """Build a server-side Event Data variable."""
    return {
        "name": name,
        "type": "ed",
        "parameter": [
            {"type": "template", "key": "keyPath", "value": event_data_key},
        ],
    }


def sync_server_container(service, workspace_path: str, config: dict, dry_run: bool = False):
    """
    Configure the server-side GTM container with conversion tracking.

    Creates:
      - Event Data variables for conversion parameters
      - Triggers for purchase and conversion events
      - Google Ads Conversion tags (server-side)
    """
    ws = service.accounts().containers().workspaces()

    # Fetch existing resources
    existing_tags = ws.tags().list(parent=workspace_path).execute().get("tag", [])
    existing_triggers = ws.triggers().list(parent=workspace_path).execute().get("trigger", [])
    existing_variables = ws.variables().list(parent=workspace_path).execute().get("variable", [])

    created = 0
    skipped = 0

    def _create_resource(resource_type, body):
        nonlocal created, skipped
        name = body["name"]
        existing_list = {
            "variables": existing_variables,
            "triggers": existing_triggers,
            "tags": existing_tags,
        }[resource_type]

        if find_resource_by_name(existing_list, name):
            console.print(f"  [dim]= {name}[/dim] (exists)")
            skipped += 1
            return None

        if dry_run:
            console.print(f"  [yellow]+ {name}[/yellow] [dim](dry-run)[/dim]")
            created += 1
            return {"triggerId": "DRY_RUN", "variableId": "DRY_RUN"}

        creator = getattr(ws, resource_type)().create
        result = api_call_with_retry(creator(parent=workspace_path, body=body))
        console.print(f"  [green]+ {name}[/green]")
        created += 1

        # Add to existing list to prevent duplicates within this run
        existing_list.append(result)
        return result

    # --- Event Data Variables ---
    console.print("[bold cyan]Server-Side Variables[/bold cyan]")

    server_variables = [
        ("Event Data - transaction_id", "transaction_id"),
        ("Event Data - value", "value"),
        ("Event Data - currency", "currency"),
        ("Event Data - event_id", "event_id"),
        ("Event Data - content_name", "content_name"),
        ("Event Data - conversion_type", "conversion_type"),
    ]

    for var_name, key in server_variables:
        body = build_server_event_data_variable(var_name, key)
        _create_resource("variables", body)

    # --- Triggers ---
    console.print("\n[bold cyan]Server-Side Triggers[/bold cyan]")

    trigger_map = {}
    # Build map of existing triggers
    for t in existing_triggers:
        trigger_map[t["name"]] = t["triggerId"]

    trigger_defs = [
        ("SS - Purchase Event", "purchase"),
        ("SS - Conversion Event", "conversion"),
    ]

    for trig_name, event_name in trigger_defs:
        body = build_server_event_trigger(event_name, trig_name)
        result = _create_resource("triggers", body)
        if result and "triggerId" in result:
            trigger_map[trig_name] = result["triggerId"]

    # --- Google Ads Conversion Tags ---
    console.print("\n[bold cyan]Server-Side Tags[/bold cyan]")

    ads_conversion_id = config.get("google_ads_conversion_id", "")
    booking_label = config.get("google_ads_conversion_label_booking", "")
    lead_label = config.get("google_ads_conversion_label_lead", "")

    # Google Ads server-side conversion requires the community template
    # "Google Ads Conversion Tracking" to be installed manually from the
    # GTM template gallery. The API cannot install templates.
    console.print(
        "  [yellow]![/yellow] Google Ads server-side conversion tags require the "
        "community template."
    )
    console.print(
        "    Install it: GTM > Server Container > Templates > Search Gallery > "
        "\"Google Ads Conversion Tracking\""
    )
    console.print(
        f"    Then create tags with: conversion ID [bold]{ads_conversion_id}[/bold], "
        f"booking label [bold]{booking_label}[/bold], "
        f"lead label [bold]{lead_label}[/bold]"
    )

    # --- Facebook CAPI - Purchase tag (template IS installed) ---
    purchase_trigger_id = trigger_map.get("SS - Purchase Event")
    if purchase_trigger_id:
        body = build_facebook_capi_purchase_tag(purchase_trigger_id)
        _create_resource("tags", body)

    return created, skipped
