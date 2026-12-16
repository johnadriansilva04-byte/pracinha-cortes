"""Validates the Instagram token and subscribes the webhook, via API.

Usage: python3 setup.py <public-base-url>
"""

import json
import os
import sys

import httpx

GRAPH = "https://graph.facebook.com/v27.0"


def read_token() -> str:
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if token:
        return token
    path = os.environ.get("TOKEN_FILE", ".token")
    if os.path.exists(path):
        return open(path).read().strip()
    sys.exit("nenhum token: defina IG_ACCESS_TOKEN ou rode o /auth/callback")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("uso: python3 setup.py https://seu-dominio")

    base = sys.argv[1].rstrip("/")
    app_id = os.environ["APP_ID"]
    app_secret = os.environ["APP_SECRET"]
    verify_token = os.environ.get("META_VERIFY_TOKEN", "change-me")
    token = read_token()

    with httpx.Client(timeout=20) as http:
        me = http.get(f"{GRAPH}/me", params={"fields": "id,username", "access_token": token})
        print("me:", me.status_code, me.text[:300])

        perms = http.get(f"{GRAPH}/me/permissions", params={"access_token": token})
        print("permissions:", perms.status_code, perms.text[:600])

        sub = http.post(
            f"{GRAPH}/{app_id}/subscriptions",
            data={
                "object": "instagram",
                "callback_url": f"{base}/webhook",
                "verify_token": verify_token,
                "fields": "messages,comments",
                "access_token": f"{app_id}|{app_secret}",
            },
        )
        print("subscribe:", sub.status_code, sub.text[:400])

        listed = http.get(f"{GRAPH}/{app_id}/subscriptions", params={"access_token": f"{app_id}|{app_secret}"})
        print("subscribed:", json.dumps(listed.json())[:600])


if __name__ == "__main__":
    main()
