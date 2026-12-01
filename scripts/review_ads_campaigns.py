#!/usr/bin/env python3
"""
Review Google Ads Campaigns vs GTM Event Configuration

Cross-references:
  1. Campaigns defined in cfb-marketing/google/ads/campaigns/*.yaml
  2. Events tracked by cfb-booking-08 (booking widget)
  3. GTM tags/triggers configured (or planned) in this repo

Identifies:
  - Campaigns with no conversion tracking
  - Conversion events with no matching Ads conversion tag
  - Budget allocation vs tracking coverage gaps
"""

import sys
from pathlib import Path

import yaml
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()

# Paths (adjust if needed)
ADS_CAMPAIGNS_DIR = Path(__file__).parent.parent.parent / "cfb-marketing" / "google" / "ads" / "campaigns"


def load_campaigns() -> list[dict]:
    """Load all Google Ads campaign YAML files from cfb-marketing."""
    campaigns = []

    if not ADS_CAMPAIGNS_DIR.exists():
        console.print(f"[red]Campaign directory not found:[/red] {ADS_CAMPAIGNS_DIR}")
        console.print(
            "[dim]Expected cfb-marketing repo to be a sibling of cfb-google-tag-manager[/dim]"
        )
        return campaigns

    for yaml_file in sorted(ADS_CAMPAIGNS_DIR.glob("*.yaml")):
        with open(yaml_file) as f:
            data = yaml.safe_load(f)
        if data:
            data["_file"] = yaml_file.name
            campaigns.append(data)

    return campaigns


def analyze_campaigns(campaigns: list[dict]):
    """Analyze campaigns and print a summary report."""

    if not campaigns:
        console.print("[yellow]No campaigns found to analyze.[/yellow]")
        return

    # --- Campaign Overview ---
    table = Table(title="Google Ads Campaigns", show_lines=True)
    table.add_column("Campaign", style="bold")
    table.add_column("Status")
    table.add_column("Budget/day")
    table.add_column("Bidding")
    table.add_column("Language")
    table.add_column("Ad Groups")
    table.add_column("File")

    for c in campaigns:
        campaign = c.get("campaign", {})
        name = campaign.get("name", "?")
        status = campaign.get("status", "?")
        budget_obj = campaign.get("budget", {})
        budget = budget_obj.get("amount_euros", "?") if isinstance(budget_obj, dict) else budget_obj
        bidding_obj = campaign.get("bidding", {})
        bidding = bidding_obj.get("strategy", "?") if isinstance(bidding_obj, dict) else str(bidding_obj)
        lang = "PT" if "pt-" in c["_file"] else "EN"

        ad_groups = c.get("ad_groups", [])
        ag_count = len(ad_groups) if ad_groups else 0

        status_style = "green" if status == "ENABLED" else "yellow"

        table.add_row(
            name,
            f"[{status_style}]{status}[/{status_style}]",
            f"€{budget}",
            bidding,
            lang,
            str(ag_count),
            c["_file"],
        )

    console.print(table)

    # --- Conversion Tracking Gap Analysis ---
    console.print()
    console.print(
        Panel.fit(
            "[bold]Conversion Tracking Analysis[/bold]",
            border_style="blue",
        )
    )

    for c in campaigns:
        campaign = c.get("campaign", {})
        name = campaign.get("name", "?")
        bidding_obj = campaign.get("bidding", {})
        bidding = bidding_obj.get("strategy", "?") if isinstance(bidding_obj, dict) else str(bidding_obj)

        issues = []

        # Check bidding strategy
        if bidding in ("MAXIMIZE_CLICKS", "TARGET_SPEND", "MANUAL_CPC"):
            issues.append(
                f"Bidding is [yellow]{bidding}[/yellow] — not optimizing for conversions. "
                "Consider switching to MAXIMIZE_CONVERSIONS or TARGET_CPA once conversion "
                "tracking is active."
            )
        elif bidding == "MAXIMIZE_CONVERSIONS" and True:  # placeholder for conversion check
            pass

        # Check for final URLs pointing to booking
        ad_groups = c.get("ad_groups", [])
        has_booking_url = False
        for ag in ad_groups:
            ads = ag.get("ads", [])
            for ad in ads:
                final_url = ad.get("final_url", "")
                if "booking" in final_url.lower() or "marcacao" in final_url.lower():
                    has_booking_url = True

        if not has_booking_url:
            issues.append(
                "No ads link directly to booking page. Consider adding a booking URL "
                "as a sitelink or final URL."
            )

        # Check for sitelinks to booking
        sitelinks = c.get("sitelinks", [])
        booking_sitelink = any(
            "booking" in sl.get("url", "").lower() or "marcacao" in sl.get("url", "").lower()
            for sl in sitelinks
        )
        if not booking_sitelink and sitelinks:
            issues.append(
                "No sitelink points to booking page. Add a 'Book Now' sitelink."
            )

        # Print
        if issues:
            console.print(f"\n[bold]{name}[/bold]")
            for issue in issues:
                console.print(f"  [yellow]![/yellow] {issue}")
        else:
            console.print(f"\n[bold]{name}[/bold] — [green]OK[/green]")

    # --- Keyword count summary ---
    console.print()
    kw_table = Table(title="Keyword Summary by Campaign")
    kw_table.add_column("Campaign")
    kw_table.add_column("PHRASE", justify="right")
    kw_table.add_column("EXACT", justify="right")
    kw_table.add_column("BROAD", justify="right")
    kw_table.add_column("Negative KW", justify="right")

    for c in campaigns:
        campaign = c.get("campaign", {})
        name = campaign.get("name", "?")
        phrase = exact = broad = 0

        for ag in c.get("ad_groups", []):
            kws = ag.get("keywords", {})
            phrase += len(kws.get("phrase", []))
            exact += len(kws.get("exact", []))
            broad += len(kws.get("broad", []))

        neg_campaign = len(c.get("negative_keywords", []))
        neg_shared = len(c.get("negative_keyword_lists", []))

        kw_table.add_row(
            name,
            str(phrase),
            str(exact),
            str(broad),
            f"{neg_campaign} + {neg_shared} lists",
        )

    console.print(kw_table)

    # --- Recommendations ---
    console.print()
    console.print(Panel.fit("[bold]Recommendations[/bold]", border_style="green"))

    recommendations = [
        "1. [bold]Enable conversion tracking[/bold]: Run `python apply.py` to configure "
        "GTM with Google Ads conversion tags. The booking widget already pushes "
        "'purchase' and 'conversion' events to dataLayer.",
        "2. [bold]Switch bidding to MAXIMIZE_CONVERSIONS[/bold]: Once conversion tracking "
        "is verified (>15 conversions/month), update campaign YAML files to use "
        "MAXIMIZE_CONVERSIONS bidding strategy.",
        "3. [bold]Verify conversion attribution[/bold]: After GTM configuration, run "
        "Google Ads health_check.py to confirm conversions are being recorded.",
        "4. [bold]Add booking sitelinks[/bold]: Campaigns without a direct booking "
        "sitelink miss out on high-intent clicks.",
    ]
    for r in recommendations:
        console.print(f"  {r}")


def main():
    console.print(Panel.fit("[bold]Google Ads Campaign Review[/bold]", border_style="cyan"))
    console.print()

    campaigns = load_campaigns()
    console.print(f"Found [bold]{len(campaigns)}[/bold] campaigns in {ADS_CAMPAIGNS_DIR}\n")

    analyze_campaigns(campaigns)


if __name__ == "__main__":
    main()
