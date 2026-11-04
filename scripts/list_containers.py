#!/usr/bin/env python3
"""
List GTM Containers

Connects to the GTM API and lists all containers in the account.
Use this to discover container IDs needed for config/gtm.yaml.

Usage:
    python scripts/list_containers.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from rich.table import Table

from src.client import get_service, load_config

console = Console()


def main():
    config = load_config()
    service = get_service(config)

    account_id = config["account_id"]
    account_path = f"accounts/{account_id}"

    console.print(f"Account: [bold]{account_path}[/bold]\n")

    containers = (
        service.accounts()
        .containers()
        .list(parent=account_path)
        .execute()
        .get("container", [])
    )

    if not containers:
        console.print("[yellow]No containers found.[/yellow]")
        return

    table = Table(title="GTM Containers")
    table.add_column("Container ID", style="bold")
    table.add_column("Public ID", style="cyan")
    table.add_column("Name")
    table.add_column("Type")
    table.add_column("Domain")

    for c in containers:
        container_id = c["containerId"]
        public_id = c.get("publicId", "")
        name = c.get("name", "")
        usage = ", ".join(c.get("usageContext", []))
        domains = ", ".join(c.get("domainName", []))

        table.add_row(container_id, public_id, name, usage, domains)

    console.print(table)

    console.print("\n[dim]Copy the Container IDs to config/gtm.yaml:[/dim]")
    for c in containers:
        usage = c.get("usageContext", [""])[0] if c.get("usageContext") else ""
        key = "server_container_id" if usage == "server" else "client_container_id"
        console.print(f'  {key}: "{c["containerId"]}"  # {c.get("publicId", "")}')


if __name__ == "__main__":
    main()
