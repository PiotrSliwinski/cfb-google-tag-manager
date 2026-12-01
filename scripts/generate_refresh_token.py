#!/usr/bin/env python3
"""
Generate OAuth Refresh Token for GTM API

Uses the same Google Cloud OAuth client as cfb-marketing (Google Ads).
Opens a browser for user consent, then saves the refresh token to config/gtm.yaml.

Usage:
    python scripts/generate_refresh_token.py
"""

import sys
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import yaml

PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_PATH = PROJECT_ROOT / "config" / "gtm.yaml"

SCOPES = [
    "https://www.googleapis.com/auth/tagmanager.edit.containers",
    "https://www.googleapis.com/auth/tagmanager.edit.containerversions",
    "https://www.googleapis.com/auth/tagmanager.publish",
    "https://www.googleapis.com/auth/tagmanager.readonly",
]

# Load existing config to get OAuth client credentials
with open(CONFIG_PATH) as f:
    config = yaml.safe_load(f)

CLIENT_ID = config["client_id"]
CLIENT_SECRET = config["client_secret"]


class OAuthCallbackHandler(BaseHTTPRequestHandler):
    """Handle the OAuth callback and capture the authorization code."""

    auth_code = None

    def do_GET(self):
        query = parse_qs(urlparse(self.path).query)
        if "code" in query:
            OAuthCallbackHandler.auth_code = query["code"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"<html><body><h2>Authorization successful!</h2>"
                b"<p>You can close this tab and return to the terminal.</p>"
                b"</body></html>"
            )
        else:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"Authorization failed")

    def log_message(self, format, *args):
        pass  # Suppress HTTP logs


def main():
    port = 8085
    redirect_uri = f"http://localhost:{port}"

    # Build OAuth URL
    scope_str = "+".join(SCOPES)
    auth_url = (
        f"https://accounts.google.com/o/oauth2/auth?"
        f"client_id={CLIENT_ID}&"
        f"redirect_uri={redirect_uri}&"
        f"scope={scope_str}&"
        f"response_type=code&"
        f"access_type=offline&"
        f"prompt=consent"
    )

    print("Opening browser for Google OAuth consent...")
    print(f"If the browser doesn't open, visit:\n{auth_url}\n")
    webbrowser.open(auth_url)

    # Wait for callback
    server = HTTPServer(("localhost", port), OAuthCallbackHandler)
    print(f"Waiting for OAuth callback on port {port}...")
    server.handle_request()

    auth_code = OAuthCallbackHandler.auth_code
    if not auth_code:
        print("Failed to get authorization code")
        sys.exit(1)

    # Exchange code for tokens
    import urllib.request
    import json

    token_data = (
        f"code={auth_code}&"
        f"client_id={CLIENT_ID}&"
        f"client_secret={CLIENT_SECRET}&"
        f"redirect_uri={redirect_uri}&"
        f"grant_type=authorization_code"
    ).encode()

    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=token_data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )

    with urllib.request.urlopen(req) as resp:
        tokens = json.loads(resp.read())

    refresh_token = tokens.get("refresh_token")
    if not refresh_token:
        print("No refresh token in response. Did you use prompt=consent?")
        print(f"Response: {tokens}")
        sys.exit(1)

    print(f"\nRefresh token obtained successfully!")
    print(f"Token: {refresh_token[:20]}...")

    # Update config
    config["refresh_token"] = refresh_token

    with open(CONFIG_PATH, "w") as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False)

    print(f"\nUpdated {CONFIG_PATH}")
    print("\nYou can now run: python scripts/list_containers.py")


if __name__ == "__main__":
    main()
