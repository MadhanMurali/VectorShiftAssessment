# hubspot.py

import asyncio
import base64
import httpx
import json
import secrets
import requests
from datetime import datetime
from fastapi import Request, HTTPException
from fastapi.responses import HTMLResponse
from typing import Dict, List, Literal, Any

from app_config import app_secrets
from app_helper import encode_uri_component
from redis_client import add_key_value_redis, get_value_redis, delete_key_redis
from integrations.integration_item import IntegrationItem

scope = "crm.objects.contacts.read crm.objects.contacts.write content hubdb"

CLIENT_ID = app_secrets.hubspot_client_id
CLIENT_SECRET = app_secrets.hubspot_client_secret
REDIRECT_URI = "http://localhost:8000/integrations/hubspot/oauth2callback"
authorization_url = f"https://app.hubspot.com/oauth/authorize?client_id={encode_uri_component(CLIENT_ID)}&scope={encode_uri_component(scope)}&redirect_uri={encode_uri_component(REDIRECT_URI)}"


async def authorize_hubspot(user_id, org_id):
    state_data = {
        "state": secrets.token_urlsafe(32),
        "user_id": user_id,
        "org_id": org_id,
    }
    encoded_state = base64.urlsafe_b64encode(
        json.dumps(state_data).encode("utf-8")
    ).decode("utf-8")

    auth_url = f"{authorization_url}&state={encoded_state}"

    await add_key_value_redis(
        f"hubspot_state:{org_id}:{user_id}", json.dumps(state_data), expire=600
    )

    return auth_url


async def oauth2callback_hubspot(request: Request):
    code = request.query_params.get("code")
    encoded_state = request.query_params.get("state")

    if not code:
        raise HTTPException(status_code=400, detail="Code was not passed.")
    if not encoded_state:
        raise HTTPException(status_code=400, detail="State was not passed.")

    state_data = json.loads(base64.urlsafe_b64decode(encoded_state).decode("utf-8"))

    original_state = state_data.get("state")
    user_id = state_data.get("user_id")
    org_id = state_data.get("org_id")

    saved_state = await get_value_redis(f"hubspot_state:{org_id}:{user_id}")

    if not saved_state or original_state != json.loads(saved_state).get("state"):
        raise HTTPException(status_code=400, detail="State does not match.")

    async with httpx.AsyncClient() as client:
        response, _ = await asyncio.gather(
            client.post(
                "https://api.hubapi.com/oauth/v1/token",
                data={
                    "grant_type": "authorization_code",
                    "client_id": CLIENT_ID,
                    "client_secret": CLIENT_SECRET,
                    "redirect_uri": REDIRECT_URI,
                    "code": code,
                },
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            ),
            delete_key_redis(f"hubspot_state:{org_id}:{user_id}"),
        )

    await add_key_value_redis(
        f"hubspot_credentials:{org_id}:{user_id}",
        json.dumps(response.json()),
        expire=600,
    )

    close_window_script = """
    <html>
        <script>
            window.close();
        </script>
    </html>
    """
    return HTMLResponse(content=close_window_script)


async def get_hubspot_credentials(user_id, org_id):
    credentials = await get_value_redis(f"hubspot_credentials:{org_id}:{user_id}")
    if not credentials:
        raise HTTPException(status_code=400, detail="No credentials found.")
    credentials = json.loads(credentials)
    await delete_key_redis(f"hubspot_credentials:{org_id}:{user_id}")

    return credentials


def create_integration_item_metadata_object(
    response_json: Dict, item_type: Literal["Post", "Blog", "Table"]
):
    if item_type == "Table":
        created = response_json.get("createdAt", None)
        updated = response_json.get("updatedAt", None)
    else:
        created = response_json.get("created", None)
        updated = response_json.get("updated", None)

    creation_time = datetime.fromisoformat(created) if created else None
    last_modified_time = datetime.fromisoformat(updated) if updated else None

    if item_type == "Post":
        return IntegrationItem(
            id=response_json.get("id"),
            type=item_type,
            parent_id=response_json.get("contentGroupId"),
            name=response_json.get("name"),
            creation_time=creation_time,
            last_modified_time=last_modified_time,
            url=response_json.get("url"),
            visibility=response_json.get("currentlyPublished", False),
        )
    elif item_type == "Blog":
        return IntegrationItem(
            id=response_json.get("id"),
            type=item_type,
            name=response_json.get("name"),
            creation_time=creation_time,
            last_modified_time=last_modified_time,
            url=response_json.get("absoluteUrl"),
        )
    elif item_type == "Table":
        columns = response_json.get("columns", None)
        if isinstance(columns, list):
            children = [column.get("id") for column in columns]
        else:
            children = None

        return IntegrationItem(
            id=response_json.get("id"),
            type=item_type,
            name=response_json.get("name"),
            creation_time=creation_time,
            last_modified_time=last_modified_time,
            children=children,
            visibility=response_json.get("deleted"),
        )


def fetch_items(access_token: str, endpoint: str):
    url = endpoint
    aggregated_response: List[Dict[str, Any]] = []

    while url:
        response = requests.get(
            url,
            headers={
                "Authorization": f"Bearer {access_token}",
            },
        )

        if response.status_code != 200:
            break

        res_json: Dict = response.json()
        results = res_json.get("results")

        if isinstance(results, List):
            aggregated_response.extend(results)

        try:
            offset_token = res_json["paging"]["next"]["after"]
            if offset_token:
                url = f"{endpoint}?after={offset_token}"
            else:
                url = ""
        except:
            url = ""

    return aggregated_response


async def get_items_hubspot(credentials):
    credentials = json.loads(credentials)

    access_token: str | None = credentials.get("access_token")
    if not access_token:
        raise HTTPException(status_code=400, detail="No credentials found.")

    items: List[IntegrationItem] = []

    for post in fetch_items(access_token, "https://api.hubapi.com/cms/v3/blogs/posts"):
        items.append(create_integration_item_metadata_object(post, "Post"))
    for blog in fetch_items(
        access_token, "https://api.hubapi.com/cms/v3/blog-settings/settings"
    ):
        items.append(create_integration_item_metadata_object(blog, "Blog"))
    for table in fetch_items(
        access_token, "https://api.hubapi.com/cms/v3/hubdb/tables"
    ):
        items.append(create_integration_item_metadata_object(table, "Table"))

    print(f'list_of_integration_item_metadata: {items}')
    return items
