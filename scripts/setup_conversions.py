#!/usr/bin/env python3
"""
Set Up Google Ads Conversion Actions + Update GTM Config

This script:
  1. Connects to Google Ads API (using cfb-marketing's Google Ads credentials)
  2. Creates two conversion actions:
     - "Booking Completed" (purchase event) — primary conversion
     - "Lead Captured" (conversion event)  — secondary conversion
  3. Retrieves the Google Ads conversion ID (AW-XXXXXXXXX) and labels
  4. Outputs the values needed for config/gtm.yaml

Usage:
    python scripts/setup_conversions.py              # Preview what will be created
    python scripts/setup_conversions.py --apply      # Create conversion actions
    python scripts/setup_conversions.py --list       # List existing conversion actions
"""

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()

# Google Ads config from sibling repo
ADS_CONFIG_PATH = Path(__file__).parent.parent.parent / "cfb-marketing" / "secrets" / "google-ads.yaml"


def get_ads_client():
    from google.ads.googleads.client import GoogleAdsClient
    if not ADS_CONFIG_PATH.exists():
        console.print(f"[red]Google Ads config not found:[/red] {ADS_CONFIG_PATH}")
        console.print("[dim]Expected cfb-marketing to be a sibling directory[/dim]")
        sys.exit(1)
    return GoogleAdsClient.load_from_storage(str(ADS_CONFIG_PATH))


def get_customer_id():
    import yaml
    with open(ADS_CONFIG_PATH) as f:
        config = yaml.safe_load(f)
    return str(config["customer_id"]).replace("-", "").replace('"', "").replace("'", "")


def list_conversion_actions():
    """List all existing conversion actions in the Google Ads account."""
    client = get_ads_client()
    customer_id = get_customer_id()

    ga_service = client.get_service("GoogleAdsService")

    query = """
        SELECT
            conversion_action.id,
            conversion_action.name,
            conversion_action.status,
            conversion_action.type,
            conversion_action.category,
            conversion_action.tag_snippets,
            conversion_action.counting_type,
            conversion_action.attribution_model_settings.attribution_model
        FROM conversion_action
        WHERE conversion_action.status != 'REMOVED'
        ORDER BY conversion_action.name
    """

    response = ga_service.search(customer_id=customer_id, query=query)

    table = Table(title="Google Ads Conversion Actions")
    table.add_column("ID", style="dim")
    table.add_column("Name", style="bold")
    table.add_column("Status")
    table.add_column("Type")
    table.add_column("Category")
    table.add_column("Counting")
    table.add_column("Conversion ID")
    table.add_column("Conversion Label")

    found_any = False
    for row in response:
        ca = row.conversion_action
        found_any = True

        # Extract tag snippet info
        conv_id = ""
        conv_label = ""
        for snippet in ca.tag_snippets:
            if snippet.type_.name == "EVENT_SNIPPET":
                conv_id = snippet.event_snippet.replace("\n", " ").strip() if hasattr(snippet, "event_snippet") else ""
            # The page_snippet contains the conversion ID
            if hasattr(snippet, "page_snippet"):
                page = snippet.page_snippet
                # Extract AW-XXXXXXX from the snippet
                if "AW-" in page:
                    import re
                    match = re.search(r"AW-(\d+)", page)
                    if match:
                        conv_id = f"AW-{match.group(1)}"
                if "send_to" in (snippet.event_snippet or ""):
                    import re
                    match = re.search(r"send_to.*?/([\w-]+)", snippet.event_snippet or "")
                    if match:
                        conv_label = match.group(1)

        status_style = "green" if ca.status.name == "ENABLED" else "yellow"

        table.add_row(
            str(ca.id),
            ca.name,
            f"[{status_style}]{ca.status.name}[/{status_style}]",
            ca.type_.name,
            ca.category.name,
            ca.counting_type.name,
            conv_id,
            conv_label,
        )

    console.print(table)

    if not found_any:
        console.print("[yellow]No conversion actions found.[/yellow]")
        console.print("Run with --apply to create them.")

    return found_any


def create_conversion_actions():
    """Create Booking and Lead conversion actions in Google Ads."""
    client = get_ads_client()
    customer_id = get_customer_id()

    conversion_action_service = client.get_service("ConversionActionService")

    # Define the two conversion actions
    actions_to_create = [
        {
            "name": "Booking Completed",
            "category": "BOOK_APPOINTMENT",
            "type": "WEBPAGE",
            "counting_type": "ONE_PER_CLICK",
            "status": "ENABLED",
            "attribution_model": "GOOGLE_SEARCH_ATTRIBUTION_DATA_DRIVEN",
            "lookback_window_days": 30,
            "view_through_lookback_window_days": 1,
            "primary": True,
        },
        {
            "name": "Lead Captured",
            "category": "SUBMIT_LEAD_FORM",
            "type": "WEBPAGE",
            "counting_type": "ONE_PER_CLICK",
            "status": "ENABLED",
            "attribution_model": "GOOGLE_SEARCH_ATTRIBUTION_DATA_DRIVEN",
            "lookback_window_days": 30,
            "view_through_lookback_window_days": 1,
            "primary": False,
        },
    ]

    operations = []
    for action_def in actions_to_create:
        operation = client.get_type("ConversionActionOperation")
        ca = operation.create

        ca.name = action_def["name"]
        ca.status = client.enums.ConversionActionStatusEnum.ENABLED
        ca.type_ = client.enums.ConversionActionTypeEnum[action_def["type"]]
        ca.category = client.enums.ConversionActionCategoryEnum[action_def["category"]]
        ca.counting_type = client.enums.ConversionActionCountingTypeEnum[action_def["counting_type"]]

        # Attribution settings
        ca.attribution_model_settings.attribution_model = (
            client.enums.AttributionModelEnum[action_def["attribution_model"]]
        )
        ca.attribution_model_settings.data_driven_model_status = (
            client.enums.DataDrivenModelStatusEnum.UNKNOWN
        )

        # Lookback windows
        ca.click_through_lookback_window_days = action_def["lookback_window_days"]
        ca.view_through_lookback_window_days = action_def["view_through_lookback_window_days"]

        # Primary action for bidding
        if action_def["primary"]:
            ca.primary_for_goal = True

        operations.append(operation)

    # Execute
    console.print("[bold]Creating conversion actions...[/bold]\n")

    try:
        response = conversion_action_service.mutate_conversion_actions(
            customer_id=customer_id, operations=operations
        )

        for result in response.results:
            console.print(f"  [green]+[/green] Created: {result.resource_name}")

        console.print(f"\n[green]Created {len(response.results)} conversion actions.[/green]")
        console.print("\nNow run [bold]python scripts/setup_conversions.py --list[/bold] to get the conversion IDs and labels.")

    except Exception as e:
        if "DUPLICATE_NAME" in str(e):
            console.print("[yellow]Conversion actions already exist.[/yellow]")
            console.print("Run with --list to see them.")
        else:
            console.print(f"[red]Error:[/red] {e}")
            raise


def get_conversion_tag_info():
    """
    Fetch the global site tag conversion ID and per-action labels.
    These are the values needed for GTM configuration.
    """
    client = get_ads_client()
    customer_id = get_customer_id()
    ga_service = client.get_service("GoogleAdsService")

    # Get customer's conversion tracking setting for the global conversion ID
    query_customer = """
        SELECT
            customer.conversion_tracking_setting.google_ads_conversion_customer,
            customer.conversion_tracking_setting.conversion_tracking_id
        FROM customer
        LIMIT 1
    """

    response = ga_service.search(customer_id=customer_id, query=query_customer)
    conversion_tracking_id = None
    for row in response:
        cts = row.customer.conversion_tracking_setting
        conversion_tracking_id = cts.conversion_tracking_id
        console.print(f"Conversion Tracking ID: [bold]AW-{conversion_tracking_id}[/bold]")

    # Get conversion action tag snippets
    query_actions = """
        SELECT
            conversion_action.name,
            conversion_action.id,
            conversion_action.tag_snippets
        FROM conversion_action
        WHERE conversion_action.status = 'ENABLED'
          AND conversion_action.type = 'WEBPAGE'
    """

    response = ga_service.search(customer_id=customer_id, query=query_actions)

    console.print("\n[bold]Conversion Action Tag Info:[/bold]")

    config_lines = {}
    if conversion_tracking_id:
        config_lines["google_ads_conversion_id"] = f"AW-{conversion_tracking_id}"

    for row in response:
        ca = row.conversion_action
        console.print(f"\n  [bold]{ca.name}[/bold] (ID: {ca.id})")

        for snippet in ca.tag_snippets:
            if snippet.type_.name == "EVENT_SNIPPET":
                event_code = snippet.event_snippet
                # Extract the conversion label from send_to parameter
                import re
                match = re.search(r"'send_to':\s*'AW-\d+/([\w_-]+)'", event_code)
                if match:
                    label = match.group(1)
                    console.print(f"  Conversion Label: [bold]{label}[/bold]")

                    if "Booking" in ca.name:
                        config_lines["google_ads_conversion_label_booking"] = label
                    elif "Lead" in ca.name:
                        config_lines["google_ads_conversion_label_lead"] = label

    if config_lines:
        console.print()
        console.print(Panel.fit(
            "[bold]Add these to config/gtm.yaml:[/bold]",
            border_style="green",
        ))
        for key, val in config_lines.items():
            console.print(f'  {key}: "{val}"')


def main():
    parser = argparse.ArgumentParser(description="Set up Google Ads conversion actions")
    parser.add_argument("--apply", action="store_true", help="Create conversion actions")
    parser.add_argument("--list", action="store_true", help="List existing conversion actions")
    parser.add_argument("--tags", action="store_true", help="Get conversion ID and labels for GTM config")
    args = parser.parse_args()

    console.print(Panel.fit("[bold]Google Ads Conversion Setup[/bold]", border_style="cyan"))
    console.print(f"Account: [bold]{get_customer_id()}[/bold]\n")

    if args.list:
        list_conversion_actions()
    elif args.tags:
        get_conversion_tag_info()
    elif args.apply:
        create_conversion_actions()
    else:
        console.print("This script creates conversion actions in your Google Ads account.\n")
        console.print("  [bold]--list[/bold]    List existing conversion actions")
        console.print("  [bold]--apply[/bold]   Create 'Booking Completed' + 'Lead Captured' conversion actions")
        console.print("  [bold]--tags[/bold]    Get conversion ID + labels for GTM config")
        console.print("\n[dim]Recommended flow:[/dim]")
        console.print("  1. python scripts/setup_conversions.py --list     # Check what exists")
        console.print("  2. python scripts/setup_conversions.py --apply    # Create actions")
        console.print("  3. python scripts/setup_conversions.py --tags     # Get IDs for GTM")
        console.print("  4. Update config/gtm.yaml with the IDs")
        console.print("  5. python apply.py --apply                        # Configure GTM")


if __name__ == "__main__":
    main()
