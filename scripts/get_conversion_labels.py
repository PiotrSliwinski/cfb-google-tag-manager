#!/usr/bin/env python3
"""Fetch conversion labels from newly created actions."""
import sys, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

ADS_CONFIG_PATH = Path(__file__).parent.parent.parent / "cfb-google-ads" / "config" / "google-ads.yaml"

from google.ads.googleads.client import GoogleAdsClient
import yaml

with open(ADS_CONFIG_PATH) as f:
    config = yaml.safe_load(f)
customer_id = str(config["customer_id"]).replace("-", "").replace('"', "").replace("'", "")

client = GoogleAdsClient.load_from_storage(str(ADS_CONFIG_PATH))
ga_service = client.get_service("GoogleAdsService")

query = """
    SELECT
        conversion_action.name,
        conversion_action.id,
        conversion_action.type,
        conversion_action.tag_snippets
    FROM conversion_action
    WHERE conversion_action.status = 'ENABLED'
      AND conversion_action.type = 'WEBPAGE'
"""

for row in ga_service.search(customer_id=customer_id, query=query):
    ca = row.conversion_action
    print(f"\n{ca.name} (ID: {ca.id})")
    for snippet in ca.tag_snippets:
        text = snippet.event_snippet or ""
        match = re.search(r"AW-\d+/([\w_-]+)", text)
        if match:
            print(f"  Label: {match.group(1)}")
            print(f"  Full send_to: AW-16473068493/{match.group(1)}")
    if not ca.tag_snippets:
        print("  (no tag snippets yet - may need a few minutes)")
