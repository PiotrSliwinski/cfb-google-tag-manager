#!/usr/bin/env python3
"""Publish the current GTM workspace as a new container version."""
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from src.client import get_container_path, get_or_create_workspace, get_service, load_config, publish_workspace

console = Console()

config = load_config()
service = get_service(config)
container_path = get_container_path(config)
workspace = get_or_create_workspace(service, container_path)
workspace_path = workspace["path"]

console.print(f"Container: [bold]{config.get('client_container_public_id')}[/bold]")
console.print(f"Workspace: [bold]{workspace['name']}[/bold] ({workspace_path})")

version_name = f"CFB Conversion Tracking — {datetime.now().strftime('%Y-%m-%d %H:%M')}"
notes = "Automated: 49 DL variables, 21 event triggers, 24 tags (GA4 + Google Ads conversions + Meta Pixel)"

console.print(f"\nPublishing as: [bold]{version_name}[/bold]")

result = publish_workspace(service, workspace_path, version_name, notes)

if result.get("compilerError"):
    console.print("[red]Publish failed — compiler errors![/red]")
    console.print(result)
elif result.get("containerVersion"):
    cv = result["containerVersion"]
    console.print(f"\n[green]Published![/green] Version: {cv.get('containerVersionId')}")
    console.print(f"Name: {cv.get('name')}")
    console.print(f"Path: {cv.get('path')}")
else:
    console.print(f"\nResponse: {result}")
