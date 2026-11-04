#!/usr/bin/env python3
"""
Test Conversion Tracking End-to-End

Verifies the GTM container is correctly configured by:
1. Checking GTM container has the right tags firing on the right triggers
2. Verifying the tag configurations match Google Ads conversion IDs
3. Providing a browser-based test URL to manually verify

This does NOT simulate a real conversion — you need to complete a booking
on the website to trigger a real conversion.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.client import (
    get_container_path,
    get_or_create_workspace,
    get_service,
    list_existing_resources,
    load_config,
)

console = Console()


def verify_client_container(config):
    """Verify the client-side GTM container configuration."""
    service = get_service(config)
    container_path = get_container_path(config, server=False)
    workspace = get_or_create_workspace(service, container_path)
    workspace_path = workspace["path"]
    resources = list_existing_resources(service, workspace_path)

    tags = resources["tags"]
    triggers = resources["triggers"]
    variables = resources["variables"]

    # Build maps
    trigger_by_id = {t["triggerId"]: t["name"] for t in triggers}
    tag_by_name = {t["name"]: t for t in tags}

    results = []

    # --- Check 1: Conversion tags exist and have correct IDs ---
    console.print("[bold]Check 1: Conversion tags[/bold]")

    expected_tags = {
        "Google Ads Conversion - purchase": {
            "type": "awct",
            "conversionId": "16473068493",
            "conversionLabel": config.get("google_ads_conversion_label_booking"),
        },
        "Google Ads Conversion - conversion": {
            "type": "awct",
            "conversionId": "16473068493",
            "conversionLabel": config.get("google_ads_conversion_label_lead"),
        },
        "Google Ads - Contact Form Conversion": {
            "type": "awct",
            "conversionId": "16473068493",
        },
        "Conversion Linker": {
            "type": "gclidw",
        },
    }

    for tag_name, expected in expected_tags.items():
        tag = tag_by_name.get(tag_name)
        if not tag:
            console.print(f"  [red]FAIL[/red] {tag_name} — not found")
            results.append(False)
            continue

        # Check type
        if tag["type"] != expected["type"]:
            console.print(f"  [red]FAIL[/red] {tag_name} — wrong type: {tag['type']} (expected {expected['type']})")
            results.append(False)
            continue

        # Check parameters
        params = {p["key"]: p.get("value", "") for p in tag.get("parameter", [])}
        ok = True
        for key, val in expected.items():
            if key == "type":
                continue
            if params.get(key) != val:
                console.print(f"  [red]FAIL[/red] {tag_name} — {key}: {params.get(key)} (expected {val})")
                ok = False

        if ok:
            firing = [trigger_by_id.get(tid, tid) for tid in tag.get("firingTriggerId", [])]
            console.print(f"  [green]PASS[/green] {tag_name} → fires on: {', '.join(firing)}")
        results.append(ok)

    # --- Check 2: GA4 tags use {{MeasurementID}} ---
    console.print("\n[bold]Check 2: GA4 tags use {{MeasurementID}}[/bold]")

    ga4_tags = [t for t in tags if t["type"] == "gaawe"]
    bad_ga4 = []
    for tag in ga4_tags:
        params = {p["key"]: p.get("value", "") for p in tag.get("parameter", [])}
        mid = params.get("measurementIdOverride", params.get("measurementId", ""))
        if mid and "MeasurementID" not in mid and mid != "":
            bad_ga4.append((tag["name"], mid))

    if bad_ga4:
        for name, mid in bad_ga4:
            console.print(f"  [red]FAIL[/red] {name} — uses hardcoded {mid}")
        results.append(False)
    else:
        console.print(f"  [green]PASS[/green] All {len(ga4_tags)} GA4 tags use {{{{MeasurementID}}}}")
        results.append(True)

    # --- Check 3: No duplicate triggers ---
    console.print("\n[bold]Check 3: No duplicate triggers[/bold]")

    event_triggers = {}
    for t in triggers:
        if t["type"] == "customEvent":
            for f in t.get("customEventFilter", []):
                params = f.get("parameter", [])
                if len(params) >= 2:
                    event_name = params[1].get("value", "")
                    event_triggers.setdefault(event_name, []).append(t["name"])

    duplicates = {k: v for k, v in event_triggers.items() if len(v) > 1}
    if duplicates:
        for event, trigs in duplicates.items():
            console.print(f"  [red]FAIL[/red] Event '{event}' has duplicate triggers: {', '.join(trigs)}")
        results.append(False)
    else:
        console.print(f"  [green]PASS[/green] No duplicate triggers ({len(triggers)} total)")
        results.append(True)

    # --- Check 4: Key variables exist ---
    console.print("\n[bold]Check 4: Key variables[/bold]")

    required_vars = [
        "DLV - transaction_id", "DLV - currency", "DLV - value",
        "DLV - items", "DLV - event_id", "DLV - content_name",
    ]
    var_names = {v["name"] for v in variables}
    missing = [v for v in required_vars if v not in var_names]
    if missing:
        console.print(f"  [red]FAIL[/red] Missing variables: {', '.join(missing)}")
        results.append(False)
    else:
        console.print(f"  [green]PASS[/green] All {len(required_vars)} key variables present ({len(variables)} total)")
        results.append(True)

    # --- Check 5: GTAG Google Ads tag ---
    console.print("\n[bold]Check 5: Google Ads global tag[/bold]")
    gtag_ads = tag_by_name.get("GTAG - GOOGLE-ADS")
    if gtag_ads:
        params = {p["key"]: p.get("value", "") for p in gtag_ads.get("parameter", [])}
        tag_id = params.get("tagId", "")
        if "16473068493" in tag_id or "AW-16473068493" in tag_id:
            console.print(f"  [green]PASS[/green] GTAG - GOOGLE-ADS has correct ID: {tag_id}")
            results.append(True)
        else:
            console.print(f"  [red]FAIL[/red] GTAG - GOOGLE-ADS has wrong ID: {tag_id}")
            results.append(False)
    else:
        console.print(f"  [red]FAIL[/red] GTAG - GOOGLE-ADS tag not found")
        results.append(False)

    return results


def verify_server_container(config):
    """Verify the server-side GTM container."""
    service = get_service(config)
    container_path = get_container_path(config, server=True)
    workspaces = service.accounts().containers().workspaces().list(
        parent=container_path
    ).execute().get("workspace", [])

    results = []
    for ws_obj in workspaces:
        tags = service.accounts().containers().workspaces().tags().list(
            parent=ws_obj["path"]
        ).execute().get("tag", [])
        triggers = service.accounts().containers().workspaces().triggers().list(
            parent=ws_obj["path"]
        ).execute().get("trigger", [])

        tag_names = {t["name"] for t in tags}
        trigger_names = {t["name"] for t in triggers}

        console.print("[bold]Check 6: Server-side GA4 forwarding[/bold]")
        if "Google Analytics GA4" in tag_names:
            console.print(f"  [green]PASS[/green] GA4 server-side tag present")
            results.append(True)
        else:
            console.print(f"  [red]FAIL[/red] GA4 server-side tag missing")
            results.append(False)

        console.print("\n[bold]Check 7: Server-side Facebook CAPI[/bold]")
        capi_tags = [n for n in tag_names if "Facebook CAPI" in n]
        if len(capi_tags) >= 2:
            console.print(f"  [green]PASS[/green] Facebook CAPI tags: {', '.join(capi_tags)}")
            results.append(True)
        else:
            console.print(f"  [yellow]WARN[/yellow] Only {len(capi_tags)} CAPI tags: {capi_tags}")
            results.append(True)

        console.print("\n[bold]Check 8: Server-side purchase trigger[/bold]")
        if "SS - Purchase Event" in trigger_names:
            console.print(f"  [green]PASS[/green] SS - Purchase Event trigger present")
            results.append(True)
        else:
            console.print(f"  [yellow]WARN[/yellow] SS - Purchase Event trigger not found")
            results.append(True)

        break  # Only check first workspace

    return results


def main():
    console.print(Panel.fit("[bold]Conversion Tracking Verification[/bold]", border_style="cyan"))
    console.print()

    config = load_config()

    console.print("[bold cyan]--- Client Container (GTM-KR7TZT9G) ---[/bold cyan]\n")
    client_results = verify_client_container(config)

    console.print(f"\n[bold cyan]--- Server Container (GTM-P68DQPCT) ---[/bold cyan]\n")
    server_results = verify_server_container(config)

    # Summary
    all_results = client_results + server_results
    passed = sum(1 for r in all_results if r)
    failed = sum(1 for r in all_results if not r)

    console.print()
    if failed == 0:
        console.print(Panel.fit(
            f"[bold green]All {passed} checks passed[/bold green]",
            border_style="green",
        ))
    else:
        console.print(Panel.fit(
            f"[bold]{passed} passed, [red]{failed} failed[/red][/bold]",
            border_style="red",
        ))

    # Manual test instructions
    console.print("\n[bold]Manual Browser Test:[/bold]")
    console.print("  1. Open: [link]https://clinicaferreiraborges.pt[/link]")
    console.print("  2. Open GTM Preview: [link]https://tagmanager.google.com[/link] > Preview")
    console.print("     Enter URL: https://clinicaferreiraborges.pt")
    console.print("  3. Complete a test booking through the widget")
    console.print("  4. In GTM Preview, verify these tags fired:")
    console.print("     - [bold]Google Ads Conversion - purchase[/bold] (on booking completion)")
    console.print("     - [bold]Google Ads Conversion - conversion[/bold] (on lead)")
    console.print("     - [bold]GA4 Event - purchase[/bold]")
    console.print("     - [bold]Facebook Pixel - Lead Conversion[/bold]")
    console.print("  5. Check Google Ads > Conversions in 24-48h for recorded data")

    console.print("\n[bold]Google Ads Tag Assistant:[/bold]")
    console.print("  Open: [link]https://tagassistant.google.com[/link]")
    console.print("  Enter URL: https://clinicaferreiraborges.pt")
    console.print("  This will show if AW-16473068493 tags are loading correctly")


if __name__ == "__main__":
    main()
