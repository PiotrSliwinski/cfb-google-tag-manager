"""
GTM Variable Configuration

Creates dataLayer variables in GTM that correspond to all event parameters
pushed by cfb-website-v3 and cfb-booking-08.
"""

from rich.console import Console

from src.client import api_call_with_retry, find_resource_by_name
from src.events import get_all_required_variables

console = Console()


def build_datalayer_variable(name: str, dl_key: str) -> dict:
    """Build a GTM Data Layer Variable resource body."""
    return {
        "name": name,
        "type": "v",
        "parameter": [
            {"type": "template", "key": "name", "value": dl_key},
            {"type": "integer", "key": "dataLayerVersion", "value": "2"},
        ],
    }


def sync_variables(service, workspace_path: str, existing: list, dry_run: bool = False):
    """
    Create or skip dataLayer variables in the GTM workspace.

    Returns counts: (created, skipped).
    """
    variables = get_all_required_variables()
    created = 0
    skipped = 0

    for var in variables:
        body = build_datalayer_variable(var.name, var.dl_key)
        existing_var = find_resource_by_name(existing, var.name)

        if existing_var:
            console.print(f"  [dim]= {var.name}[/dim] (exists)")
            skipped += 1
            continue

        if dry_run:
            console.print(f"  [yellow]+ {var.name}[/yellow] → DL key: {var.dl_key} [dim](dry-run)[/dim]")
            created += 1
            continue

        api_call_with_retry(
            service.accounts().containers().workspaces().variables().create(
                parent=workspace_path, body=body
            )
        )
        console.print(f"  [green]+ {var.name}[/green] → DL key: {var.dl_key}")
        created += 1

    return created, skipped
