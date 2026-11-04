#!/usr/bin/env python3
"""
GTM Configuration Apply Script

Connects to the Google Tag Manager API and configures the client-side
container (GTM-KR7TZT9G) with:

  - DataLayer Variables  — for all event parameters from cfb-booking-08
  - Custom Event Triggers — for each dataLayer event the widget fires
  - GA4 Event Tags       — forwarding events to Google Analytics 4
  - Google Ads Conversion Tags — tracking booking completions as conversions
  - Meta Pixel Tags      — tracking Lead events for Meta/Facebook Ads
  - Conversion Linker    — enabling Google Ads click attribution

Usage:
    python apply.py                    # Dry-run (preview changes)
    python apply.py --apply            # Apply changes to GTM workspace
    python apply.py --apply --publish  # Apply and publish the container version
    python apply.py --status           # Show current GTM container status

Containers:
    Client-side (Web):    GTM-KR7TZT9G
    Server-side (Server): GTM-P68DQPCT
"""

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

# Ensure src is importable
sys.path.insert(0, str(Path(__file__).parent))

from src.events import EVENT_DEFINITIONS, get_all_required_variables

console = Console()


REQUIRED_BUILT_IN_VARIABLES = [
    ("clickUrl", "Click URL"),
]


def _sync_built_in_variables(service, workspace_path: str, existing: list, dry_run: bool = False):
    """Ensure required built-in variables are enabled."""
    existing_types = {v.get("type") for v in existing}

    for var_type, display_name in REQUIRED_BUILT_IN_VARIABLES:
        if var_type in existing_types:
            console.print(f"  [dim]= {display_name}[/dim] (enabled)")
            continue

        if dry_run:
            console.print(f"  [yellow]+ {display_name}[/yellow] [dim](dry-run)[/dim]")
            continue

        from src.client import enable_built_in_variable
        enable_built_in_variable(service, workspace_path, var_type)
        console.print(f"  [green]+ {display_name}[/green] (enabled)")


def show_plan():
    """Display what will be configured without connecting to GTM."""
    variables = get_all_required_variables()

    console.print(Panel.fit("[bold]GTM Configuration Plan[/bold]", border_style="cyan"))
    console.print()

    # Variables
    console.print(f"[bold]DataLayer Variables[/bold] ({len(variables)} total)")
    for v in variables:
        console.print(f"  [dim]-[/dim] {v.name} → DL key: {v.dl_key}")

    # Events & Triggers
    console.print(f"\n[bold]Events & Triggers[/bold] ({len(EVENT_DEFINITIONS)} total)")

    table = Table(show_lines=False)
    table.add_column("Event", style="bold")
    table.add_column("Source")
    table.add_column("GA4 Tag")
    table.add_column("Ads Conv.")
    table.add_column("Meta")
    table.add_column("Priority")

    for e in EVENT_DEFINITIONS:
        ga4 = f"[green]{e.ga4_event_name}[/green]" if e.ga4_event_name else "[dim]-[/dim]"
        ads = "[green]Yes[/green]" if e.ads_conversion else "[dim]-[/dim]"
        meta = f"[green]{e.meta_event}[/green]" if e.meta_event else "[dim]-[/dim]"
        prio_style = {"high": "red bold", "medium": "yellow", "low": "dim"}[e.priority]
        table.add_row(e.event_name, e.source, ga4, ads, meta, f"[{prio_style}]{e.priority}[/{prio_style}]")

    console.print(table)


def show_status(config: dict):
    """Connect to GTM and show the current state of the workspace."""
    from src.client import get_container_path, get_or_create_workspace, get_service, list_existing_resources

    console.print(Panel.fit("[bold]GTM Container Status[/bold]", border_style="cyan"))
    console.print()

    service = get_service(config)
    container_path = get_container_path(config)
    workspace = get_or_create_workspace(service, container_path)
    workspace_path = workspace["path"]

    console.print(f"Container: [bold]{config.get('client_container_public_id', 'GTM-KR7TZT9G')}[/bold]")
    console.print(f"Workspace: [bold]{workspace['name']}[/bold] ({workspace_path})")
    console.print()

    resources = list_existing_resources(service, workspace_path)

    for resource_type in ("tags", "triggers", "variables"):
        items = resources[resource_type]
        console.print(f"[bold]{resource_type.title()}[/bold] ({len(items)})")
        for item in items:
            console.print(f"  [dim]-[/dim] {item['name']} [dim](type: {item.get('type', '?')})[/dim]")
        console.print()


def apply(config: dict, dry_run: bool = True, publish: bool = False):
    """
    Main apply flow: sync variables, triggers, and tags to GTM.
    """
    from src.client import (
        get_container_path, get_or_create_workspace, get_service,
        list_existing_resources, publish_workspace,
    )
    from src.tags import sync_tags
    from src.triggers import sync_triggers
    from src.variables import sync_variables

    mode = "[yellow]DRY RUN[/yellow]" if dry_run else "[green]APPLY[/green]"
    console.print(Panel.fit(f"[bold]GTM Configuration — {mode}[/bold]", border_style="cyan"))
    console.print()

    console.print(f"Client container: [bold]{config.get('client_container_public_id', 'GTM-KR7TZT9G')}[/bold]")
    console.print(f"Server container: [bold]{config.get('server_container_public_id', 'GTM-P68DQPCT')}[/bold]")
    console.print()

    if not dry_run:
        service = get_service(config)
        container_path = get_container_path(config)
        workspace = get_or_create_workspace(service, container_path)
        workspace_path = workspace["path"]

        console.print(f"Workspace: [bold]{workspace['name']}[/bold]")
        console.print()

        resources = list_existing_resources(service, workspace_path)
    else:
        service = None
        workspace_path = None
        resources = {"tags": [], "triggers": [], "variables": [], "built_in_variables": []}

    # --- Built-in Variables (needed for link-click triggers) ---
    console.print("[bold cyan]0. Built-in Variables[/bold cyan]")
    _sync_built_in_variables(service, workspace_path, resources.get("built_in_variables", []), dry_run=dry_run)
    console.print()

    # --- Variables ---
    console.print("[bold cyan]1. DataLayer Variables[/bold cyan]")
    var_created, var_skipped = sync_variables(
        service, workspace_path, resources["variables"], dry_run=dry_run
    )
    console.print(f"   → {var_created} created, {var_skipped} skipped\n")

    # --- Triggers ---
    console.print("[bold cyan]2. Custom Event Triggers[/bold cyan]")
    trig_created, trig_skipped, trigger_map = sync_triggers(
        service, workspace_path, resources["triggers"], dry_run=dry_run
    )
    console.print(f"   → {trig_created} created, {trig_skipped} skipped\n")

    # --- Tags ---
    console.print("[bold cyan]3. Tags (GA4 + Google Ads + Meta Pixel)[/bold cyan]")
    tag_created, tag_skipped = sync_tags(
        service, workspace_path, resources["tags"], trigger_map, config, dry_run=dry_run
    )
    console.print(f"   → {tag_created} created, {tag_skipped} skipped\n")

    # --- Summary ---
    total_created = var_created + trig_created + tag_created
    total_skipped = var_skipped + trig_skipped + tag_skipped

    console.print(Panel.fit(
        f"[bold]Total: {total_created} created, {total_skipped} skipped[/bold]",
        border_style="green" if not dry_run else "yellow",
    ))

    if dry_run:
        console.print("\n[yellow]This was a dry run. Use --apply to make changes.[/yellow]")
        return

    # --- Publish ---
    if publish and total_created > 0:
        console.print("\n[bold cyan]4. Publishing container version...[/bold cyan]")
        from datetime import datetime

        version_name = f"CFB Auto Config — {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        notes = (
            f"Automated configuration: {var_created} variables, "
            f"{trig_created} triggers, {tag_created} tags"
        )
        result = publish_workspace(service, workspace_path, version_name, notes)

        if result.get("compilerError"):
            console.print("[red]Publish failed — compiler errors detected![/red]")
            console.print(result)
        else:
            console.print(f"[green]Published![/green] Version: {version_name}")
    elif publish:
        console.print("\n[dim]Nothing new to publish.[/dim]")
    else:
        console.print(
            "\n[dim]Changes are in the workspace but not published. "
            "Use --publish to publish, or review in GTM UI first.[/dim]"
        )


def apply_server(config: dict, dry_run: bool = True, publish: bool = False):
    """Configure the server-side GTM container."""
    from src.client import (
        get_container_path, get_or_create_workspace, get_service, publish_workspace,
    )
    from src.server_tags import sync_server_container

    mode = "[yellow]DRY RUN[/yellow]" if dry_run else "[green]APPLY[/green]"
    console.print(Panel.fit(
        f"[bold]Server-Side GTM Configuration — {mode}[/bold]", border_style="magenta"
    ))
    console.print()
    console.print(f"Server container: [bold]{config.get('server_container_public_id', 'GTM-P68DQPCT')}[/bold]")
    console.print()

    if not dry_run:
        service = get_service(config)
        container_path = get_container_path(config, server=True)
        workspace = get_or_create_workspace(service, container_path, name="CFB Server Config")
        workspace_path = workspace["path"]

        console.print(f"Workspace: [bold]{workspace['name']}[/bold]")
        console.print()

        created, skipped = sync_server_container(service, workspace_path, config, dry_run=False)
    else:
        console.print("[yellow]Dry-run mode — use --apply --server to make changes[/yellow]\n")
        return

    console.print(f"\n[bold]Total: {created} created, {skipped} skipped[/bold]")

    if publish and created > 0:
        console.print("\n[bold cyan]Publishing server container...[/bold cyan]")
        from datetime import datetime
        version_name = f"CFB Server Conversion Tracking — {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        notes = f"Server-side: {created} resources (Ads conversion tags + triggers)"
        result = publish_workspace(service, workspace_path, version_name, notes)
        if result.get("compilerError"):
            console.print("[red]Publish failed![/red]")
            console.print(result)
        elif result.get("containerVersion"):
            cv = result["containerVersion"]
            console.print(f"[green]Published![/green] Version: {cv.get('containerVersionId')}")
        else:
            console.print(f"Response: {result}")
    elif publish:
        console.print("\n[dim]Nothing new to publish.[/dim]")
    else:
        console.print(
            "\n[dim]Changes in workspace. Use --publish to publish.[/dim]"
        )


def main():
    parser = argparse.ArgumentParser(
        description="Configure GTM container with event tracking for CFB",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply changes to GTM (default is dry-run)",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish the container version after applying (requires --apply)",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show current GTM container status",
    )
    parser.add_argument(
        "--plan",
        action="store_true",
        help="Show what would be configured (no API connection needed)",
    )
    parser.add_argument(
        "--server",
        action="store_true",
        help="Configure the server-side container (GTM-P68DQPCT) instead of client-side",
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to GTM config YAML (default: config/gtm.yaml)",
    )

    args = parser.parse_args()

    if args.plan:
        show_plan()
        return

    if args.status or args.apply or args.server:
        from src.client import load_config
        config = load_config(args.config)

        if args.server:
            apply_server(config, dry_run=not args.apply, publish=args.publish)
        elif args.status:
            show_status(config)
        else:
            dry_run = not args.apply
            apply(config, dry_run=dry_run, publish=args.publish)
    else:
        # Default: dry-run preview
        show_plan()
        console.print(
            "\n[dim]Run with --apply to connect to GTM API and make changes.[/dim]"
        )
        console.print("[dim]Run with --plan to see the full configuration plan.[/dim]")


if __name__ == "__main__":
    main()
