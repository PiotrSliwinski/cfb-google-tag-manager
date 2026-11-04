"""
Google Tag Manager API v2 Client

Handles authentication and provides workspace-scoped API access.
"""

import time
from pathlib import Path

import yaml
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


SCOPES = [
    "https://www.googleapis.com/auth/tagmanager.edit.containers",
    "https://www.googleapis.com/auth/tagmanager.edit.containerversions",
    "https://www.googleapis.com/auth/tagmanager.publish",
    "https://www.googleapis.com/auth/tagmanager.readonly",
]

PROJECT_ROOT = Path(__file__).parent.parent


def load_config(config_path: str = None) -> dict:
    """Load GTM configuration from YAML file."""
    if config_path is None:
        config_path = PROJECT_ROOT / "config" / "gtm.yaml"
    with open(config_path) as f:
        return yaml.safe_load(f)


def get_service(config: dict = None):
    """
    Build and return a GTM API v2 service object.

    Authenticates via service account (preferred) or OAuth client secrets.
    """
    if config is None:
        config = load_config()

    sa_path = config.get("service_account_path")
    cs_path = config.get("client_secrets_path")
    refresh_token = config.get("refresh_token")

    if sa_path and Path(PROJECT_ROOT / sa_path).exists():
        credentials = service_account.Credentials.from_service_account_file(
            str(PROJECT_ROOT / sa_path), scopes=SCOPES
        )
    elif refresh_token and config.get("client_id"):
        # Reuse existing OAuth refresh token (same approach as Google Ads API)
        credentials = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=config["client_id"],
            client_secret=config["client_secret"],
            scopes=SCOPES,
        )
    elif cs_path and Path(PROJECT_ROOT / cs_path).exists():
        flow = InstalledAppFlow.from_client_secrets_file(
            str(PROJECT_ROOT / cs_path), scopes=SCOPES
        )
        credentials = flow.run_local_server(port=0)
    else:
        raise FileNotFoundError(
            "No credentials found. Provide service_account_path, "
            "refresh_token + client_id/secret, or client_secrets_path "
            "in config/gtm.yaml"
        )

    return build("tagmanager", "v2", credentials=credentials)


def get_container_path(config: dict, server: bool = False) -> str:
    """Return the GTM container path string for client-side or server-side container."""
    key = "server_container_id" if server else "client_container_id"
    container_id = config.get(key) or config.get("container_id")
    return f"accounts/{config['account_id']}/containers/{container_id}"


def get_or_create_workspace(service, container_path: str, name: str = "CFB Auto Config"):
    """
    Find an existing workspace by name, or create a new one.

    Returns the workspace resource dict.
    """
    workspaces = (
        service.accounts()
        .containers()
        .workspaces()
        .list(parent=container_path)
        .execute()
        .get("workspace", [])
    )

    for ws in workspaces:
        if ws["name"] == name:
            return ws

    return (
        service.accounts()
        .containers()
        .workspaces()
        .create(
            parent=container_path,
            body={"name": name, "description": "Automated GTM configuration for CFB"},
        )
        .execute()
    )


def list_existing_resources(service, workspace_path: str):
    """
    Fetch all existing tags, triggers, and variables in a workspace.

    Returns dict with keys: tags, triggers, variables, built_in_variables (each a list).
    """
    ws = service.accounts().containers().workspaces()

    tags = ws.tags().list(parent=workspace_path).execute().get("tag", [])
    triggers = ws.triggers().list(parent=workspace_path).execute().get("trigger", [])
    variables = ws.variables().list(parent=workspace_path).execute().get("variable", [])
    built_in = (
        ws.built_in_variables()
        .list(parent=workspace_path)
        .execute()
        .get("builtInVariable", [])
    )

    return {
        "tags": tags,
        "triggers": triggers,
        "variables": variables,
        "built_in_variables": built_in,
    }


def enable_built_in_variable(service, workspace_path: str, var_type: str):
    """
    Enable a built-in variable in the GTM workspace.

    Args:
        var_type: The built-in variable type (e.g. 'clickUrl', 'clickText').
    """
    return (
        service.accounts()
        .containers()
        .workspaces()
        .built_in_variables()
        .create(parent=workspace_path, type=var_type)
        .execute()
    )


def find_resource_by_name(resources: list, name: str) -> dict | None:
    """Find a resource (tag/trigger/variable) by its name field."""
    for r in resources:
        if r.get("name") == name:
            return r
    return None


def publish_workspace(service, workspace_path: str, version_name: str, notes: str = ""):
    """
    Create a container version from the workspace and publish it.

    Returns the published version response.
    """
    version_response = (
        service.accounts()
        .containers()
        .workspaces()
        .create_version(
            path=workspace_path,
            body={"name": version_name, "notes": notes},
        )
        .execute()
    )

    container_version = version_response.get("containerVersion")
    if not container_version:
        return version_response

    version_path = container_version["path"]
    fingerprint = container_version.get("fingerprint")

    publish_response = (
        service.accounts()
        .containers()
        .versions()
        .publish(path=version_path, fingerprint=fingerprint)
        .execute()
    )

    return publish_response


# Rate limit: GTM API allows ~30 writes/min. Pace requests to stay under.
_MIN_REQUEST_INTERVAL = 2.5  # seconds between write calls
_last_request_time = 0.0


def api_call_with_retry(request, max_retries: int = 3):
    """
    Execute a GTM API request with rate limiting and retry on 429.
    """
    global _last_request_time

    for attempt in range(max_retries):
        # Pace requests
        elapsed = time.time() - _last_request_time
        if elapsed < _MIN_REQUEST_INTERVAL:
            time.sleep(_MIN_REQUEST_INTERVAL - elapsed)

        try:
            _last_request_time = time.time()
            return request.execute()
        except Exception as e:
            if "429" in str(e) or "rateLimitExceeded" in str(e):
                wait = 15 * (attempt + 1)
                print(f"  [rate limited, waiting {wait}s...]")
                time.sleep(wait)
                continue
            raise

    # Final attempt without catching
    _last_request_time = time.time()
    return request.execute()
