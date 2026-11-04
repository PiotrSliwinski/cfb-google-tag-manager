#!/usr/bin/env python3
"""
Clean up duplicate and obsolete resources in the client-side GTM container.

1. Fix GA4 Event tags to use {{MeasurementID}} instead of hardcoded G-81MREJC5PC
2. Migrate old tags from old triggers to new triggers
3. Remove duplicate old tags, triggers, variables
4. Remove Meta Pixel - Lead (custom HTML duplicate)
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from rich.panel import Panel

from src.client import (
    api_call_with_retry,
    find_resource_by_name,
    get_container_path,
    get_or_create_workspace,
    get_service,
    list_existing_resources,
    load_config,
    publish_workspace,
)

console = Console()


def main():
    config = load_config()
    service = get_service(config)
    container_path = get_container_path(config, server=False)
    workspace = get_or_create_workspace(service, container_path)
    workspace_path = workspace["path"]
    ws = service.accounts().containers().workspaces()

    console.print(Panel.fit("[bold]GTM Cleanup — Client Container[/bold]", border_style="cyan"))
    console.print(f"Workspace: [bold]{workspace['name']}[/bold]\n")

    resources = list_existing_resources(service, workspace_path)
    tags = resources["tags"]
    triggers = resources["triggers"]
    variables = resources["variables"]

    # Build lookup maps
    trigger_by_name = {t["name"]: t for t in triggers}
    tag_by_name = {t["name"]: t for t in tags}
    var_by_name = {v["name"]: v for v in variables}

    fixed = 0
    migrated = 0
    deleted = 0

    # =====================================================================
    # 1. Fix GA4 Event tags: replace hardcoded G-81MREJC5PC with {{MeasurementID}}
    # =====================================================================
    console.print("[bold cyan]1. Fix GA4 Event tags (measurement ID)[/bold cyan]")

    ga4_tags_to_fix = [
        t for t in tags
        if t["name"].startswith("GA4 Event - ") and t["type"] == "gaawe"
    ]

    for tag in ga4_tags_to_fix:
        needs_fix = False
        for param in tag.get("parameter", []):
            if param.get("key") == "measurementIdOverride" and param.get("value") == "G-81MREJC5PC":
                param["value"] = "{{MeasurementID}}"
                needs_fix = True

        if needs_fix:
            api_call_with_retry(
                ws.tags().update(
                    path=tag["path"],
                    body=tag,
                    fingerprint=tag["fingerprint"],
                )
            )
            console.print(f"  [green]~[/green] {tag['name']} → {{{{MeasurementID}}}}")
            fixed += 1
        else:
            console.print(f"  [dim]= {tag['name']}[/dim] (already correct)")

    console.print(f"   → {fixed} fixed\n")

    # =====================================================================
    # 2. Migrate old tags to use new triggers
    # =====================================================================
    console.print("[bold cyan]2. Migrate tags to new triggers[/bold cyan]")

    new_conversion_trigger = trigger_by_name.get("CE - conversion")
    old_conversion_trigger = trigger_by_name.get("Custom Event - Conversion")

    if new_conversion_trigger and old_conversion_trigger:
        old_id = old_conversion_trigger["triggerId"]
        new_id = new_conversion_trigger["triggerId"]

        tags_to_migrate = [
            "GA4 - Event - Booking Lead",
            "Facebook Pixel - Lead Conversion",
            "Google Ads - Contact Form Conversion",
        ]

        for tag_name in tags_to_migrate:
            tag = tag_by_name.get(tag_name)
            if not tag:
                console.print(f"  [dim]- {tag_name}[/dim] (not found)")
                continue

            firing_ids = tag.get("firingTriggerId", [])
            if old_id in firing_ids:
                firing_ids = [new_id if tid == old_id else tid for tid in firing_ids]
                tag["firingTriggerId"] = firing_ids
                api_call_with_retry(
                    ws.tags().update(
                        path=tag["path"],
                        body=tag,
                        fingerprint=tag["fingerprint"],
                    )
                )
                console.print(f"  [green]~[/green] {tag_name} → CE - conversion")
                migrated += 1
            else:
                console.print(f"  [dim]= {tag_name}[/dim] (not on old trigger)")
    else:
        console.print("  [red]! Could not find both triggers[/red]")

    console.print(f"   → {migrated} migrated\n")

    # =====================================================================
    # 3. Remove duplicate old tags
    # =====================================================================
    console.print("[bold cyan]3. Remove duplicate tags[/bold cyan]")

    tags_to_remove = [
        "GA4 - Purchase",          # duplicated by GA4 Event - purchase
        "GA4 - Begin Checkout",    # duplicated by GA4 Event - begin_checkout
        "GA4 - Add to Cart",       # duplicated by GA4 Event - add_to_cart
        "GA4 - Select Item",       # duplicated by GA4 Event - select_item
        "Meta Pixel - Lead",       # custom HTML duplicate of Facebook Pixel - Lead Conversion
    ]

    for tag_name in tags_to_remove:
        tag = tag_by_name.get(tag_name)
        if tag:
            api_call_with_retry(ws.tags().delete(path=tag["path"]))
            console.print(f"  [red]-[/red] {tag_name}")
            deleted += 1
        else:
            console.print(f"  [dim]= {tag_name}[/dim] (not found)")

    console.print(f"   → {deleted} deleted\n")

    # =====================================================================
    # 4. Remove duplicate old triggers (only after tags are removed/migrated)
    # =====================================================================
    console.print("[bold cyan]4. Remove duplicate triggers[/bold cyan]")

    triggers_to_remove = [
        "Custom Event - Purchase",
        "Custom Event - Begin Checkout",
        "Custom Event - Add to Cart",
        "Custom Event - Select Item",
        "Custom Event - Conversion",
    ]

    trig_deleted = 0
    for trig_name in triggers_to_remove:
        trig = trigger_by_name.get(trig_name)
        if trig:
            try:
                api_call_with_retry(ws.triggers().delete(path=trig["path"]))
                console.print(f"  [red]-[/red] {trig_name}")
                trig_deleted += 1
            except Exception as e:
                if "in use" in str(e).lower() or "referenced" in str(e).lower():
                    console.print(f"  [yellow]![/yellow] {trig_name} — still in use, skipping")
                else:
                    console.print(f"  [yellow]![/yellow] {trig_name} — {e}")
        else:
            console.print(f"  [dim]= {trig_name}[/dim] (not found)")

    console.print(f"   → {trig_deleted} deleted\n")

    # =====================================================================
    # 5. Remove duplicate old variables
    # =====================================================================
    console.print("[bold cyan]5. Remove duplicate variables[/bold cyan]")

    vars_to_remove = [
        "DLV - Content Name",  # duplicated by DLV - content_name
        "DLV - Currency",      # duplicated by DLV - currency
        "DLV - Event ID",      # duplicated by DLV - event_id
        "DLV - Value",         # duplicated by DLV - value
    ]

    var_deleted = 0
    for var_name in vars_to_remove:
        var = var_by_name.get(var_name)
        if var:
            try:
                api_call_with_retry(ws.variables().delete(path=var["path"]))
                console.print(f"  [red]-[/red] {var_name}")
                var_deleted += 1
            except Exception as e:
                if "in use" in str(e).lower() or "referenced" in str(e).lower():
                    console.print(f"  [yellow]![/yellow] {var_name} — still referenced, skipping")
                else:
                    console.print(f"  [yellow]![/yellow] {var_name} — {e}")
        else:
            console.print(f"  [dim]= {var_name}[/dim] (not found)")

    console.print(f"   → {var_deleted} deleted\n")

    # =====================================================================
    # Summary
    # =====================================================================
    total = fixed + migrated + deleted + trig_deleted + var_deleted
    console.print(Panel.fit(
        f"[bold]Done: {fixed} fixed, {migrated} migrated, "
        f"{deleted + trig_deleted + var_deleted} deleted[/bold]",
        border_style="green",
    ))

    if total > 0:
        console.print("\n[bold cyan]Publishing...[/bold cyan]")
        from datetime import datetime
        version_name = f"CFB Cleanup — {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        notes = (
            f"Cleanup: {fixed} GA4 tags fixed (measurement ID), "
            f"{migrated} tags migrated to new triggers, "
            f"{deleted} duplicate tags removed, "
            f"{trig_deleted} duplicate triggers removed, "
            f"{var_deleted} duplicate variables removed"
        )
        result = publish_workspace(service, workspace_path, version_name, notes)
        if result.get("containerVersion"):
            cv = result["containerVersion"]
            console.print(f"[green]Published![/green] Version: {cv.get('containerVersionId')}")
        else:
            console.print(f"Response: {result}")
    else:
        console.print("\n[dim]Nothing to publish.[/dim]")


if __name__ == "__main__":
    main()
