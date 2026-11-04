"""
GTM Trigger Configuration

Creates custom event triggers in GTM that fire when the booking widget
or website pushes specific events to the dataLayer.
"""

from rich.console import Console

from src.client import api_call_with_retry, find_resource_by_name
from src.events import EVENT_DEFINITIONS

console = Console()


def build_custom_event_trigger(event_name: str, trigger_name: str) -> dict:
    """Build a GTM Custom Event Trigger resource body."""
    return {
        "name": trigger_name,
        "type": "customEvent",
        "customEventFilter": [
            {
                "type": "equals",
                "parameter": [
                    {"type": "template", "key": "arg0", "value": "{{_event}}"},
                    {"type": "template", "key": "arg1", "value": event_name},
                ],
            }
        ],
    }


def build_link_click_trigger(trigger_name: str, url_contains: str) -> dict:
    """
    Build a GTM Click - Just Links trigger that fires when Click URL
    contains the given pattern (e.g. 'tel:' or 'google.com/maps').
    """
    return {
        "name": trigger_name,
        "type": "linkClick",
        "filter": [
            {
                "type": "contains",
                "parameter": [
                    {"type": "template", "key": "arg0", "value": "{{Click URL}}"},
                    {"type": "template", "key": "arg1", "value": url_contains},
                ],
            }
        ],
        "waitForTags": {
            "type": "boolean",
            "value": "true",
        },
        "waitForTagsTimeout": {
            "type": "template",
            "value": "2000",
        },
        "checkValidation": {
            "type": "boolean",
            "value": "true",
        },
        "uniqueTriggerId": {
            "type": "template",
            "value": "",
        },
    }


def trigger_name_for_event(event_name: str) -> str:
    """Generate a consistent trigger name from an event name."""
    return f"CE - {event_name}"


# Mapping of event_name -> human-readable link-click trigger name
LINK_CLICK_TRIGGER_NAMES = {
    "phone_call_click": "Click - Phone Call",
    "directions_click": "Click - Directions",
}


def get_trigger_name(event_def) -> str:
    """Get the trigger name for an event, using link-click names where appropriate."""
    if event_def.trigger_type == "link_click":
        return LINK_CLICK_TRIGGER_NAMES.get(
            event_def.event_name, trigger_name_for_event(event_def.event_name)
        )
    return trigger_name_for_event(event_def.event_name)


def sync_triggers(service, workspace_path: str, existing: list, dry_run: bool = False):
    """
    Create triggers for all defined events (custom event + link click).

    Returns:
        tuple: (created_count, skipped_count, trigger_map)
        trigger_map: dict mapping trigger_name -> triggerId (str)
    """
    created = 0
    skipped = 0
    trigger_map = {}

    # Build map of existing triggers by name -> triggerId
    for t in existing:
        trigger_map[t["name"]] = t["triggerId"]

    for event_def in EVENT_DEFINITIONS:
        trig_name = get_trigger_name(event_def)
        existing_trig = find_resource_by_name(existing, trig_name)

        if existing_trig:
            console.print(f"  [dim]= {trig_name}[/dim] (exists)")
            trigger_map[trig_name] = existing_trig["triggerId"]
            skipped += 1
            continue

        # Build the appropriate trigger type
        if event_def.trigger_type == "link_click" and event_def.link_click_url_contains:
            body = build_link_click_trigger(trig_name, event_def.link_click_url_contains)
            detail = f"Click URL contains '{event_def.link_click_url_contains}'"
        else:
            body = build_custom_event_trigger(event_def.event_name, trig_name)
            detail = f"event: {event_def.event_name}"

        if dry_run:
            console.print(
                f"  [yellow]+ {trig_name}[/yellow] → {detail} [dim](dry-run)[/dim]"
            )
            trigger_map[trig_name] = "DRY_RUN"
            created += 1
            continue

        result = api_call_with_retry(
            service.accounts()
            .containers()
            .workspaces()
            .triggers()
            .create(parent=workspace_path, body=body)
        )
        trigger_map[trig_name] = result["triggerId"]
        console.print(f"  [green]+ {trig_name}[/green] → {detail}")
        created += 1

    return created, skipped, trigger_map
