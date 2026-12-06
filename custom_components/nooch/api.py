"""Small async client for the nooch / FWG shopmanager API."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .const import API_BASE, BRAND, LOCALE


class NoochError(Exception):
    """Generic API error."""


class NoochAuthError(NoochError):
    """Credentials are invalid."""


class NoochApi:
    """Client for the shop API used by www.nooch.ch."""

    def __init__(self, session: aiohttp.ClientSession, email: str, password: str) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._token: str | None = None

    async def login(self) -> None:
        """Log in and keep the JWT for later requests."""
        data = await self._request(
            "post",
            "/shop-api/login",
            params={"locale": LOCALE},
            json={
                "email": self._email,
                "password": self._password,
                "brand": BRAND,
                "userGroup": None,
                "userCoupon": None,
            },
            auth=False,
        )
        token = data.get("token") if isinstance(data, dict) else None
        if not token:
            raise NoochAuthError("Login did not return a token")
        self._token = token

    async def get_me(self) -> dict[str, Any]:
        """Profile, loyalty points and club details."""
        return await self._authed("get", "/shop-api/me", params={"brand": BRAND, "locale": LOCALE})

    async def get_orders(self, limit: int) -> list[dict[str, Any]]:
        """Most recent orders, newest first."""
        data = await self._authed(
            "get",
            "/shop-api/orders",
            params={"brand": BRAND, "limit": limit, "locale": LOCALE},
        )
        return data if isinstance(data, list) else []

    async def get_live_states(self) -> list[dict[str, Any]]:
        """Delivery state of the user's current orders."""
        data = await self._authed(
            "get",
            "/shop-api/delivery-state/state-by-user",
            params={"brand": BRAND, "locale": LOCALE},
        )
        return data if isinstance(data, list) else []

    async def get_coupons(self) -> list[dict[str, Any]]:
        """Coupons available on the account."""
        data = await self._authed(
            "get",
            "/shop-api/me/promotion-coupons",
            params={"brand": BRAND, "locale": LOCALE},
        )
        if isinstance(data, dict):
            return data.get("promotionCoupons") or []
        return []

    async def _authed(self, method: str, path: str, **kwargs: Any) -> Any:
        """Request with the JWT, logging in again once if it expired."""
        if self._token is None:
            await self.login()
        try:
            return await self._request(method, path, **kwargs)
        except NoochAuthError:
            await self.login()
            return await self._request(method, path, **kwargs)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
        auth: bool = True,
    ) -> Any:
        headers = {"Accept": "application/json", "Origin": "https://www.nooch.ch"}
        if auth and self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            async with asyncio.timeout(30):
                resp = await self._session.request(
                    method, API_BASE + path, params=params, json=json, headers=headers
                )
                if resp.status == 401:
                    raise NoochAuthError(await _message(resp))
                if resp.status == 204:
                    return None
                if resp.status >= 400:
                    raise NoochError(f"HTTP {resp.status}: {await _message(resp)}")
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NoochError(f"Connection error: {err}") from err


async def _message(resp: aiohttp.ClientResponse) -> str:
    try:
        data = await resp.json(content_type=None)
        return str(data.get("message", data))
    except (ValueError, aiohttp.ContentTypeError, AttributeError):
        return await resp.text()
