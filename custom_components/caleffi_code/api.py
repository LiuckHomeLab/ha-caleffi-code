"""Async client for the Caleffi CODE cloud API.

API shape from static analysis of the official Android app
(com.caleffi.code): base https://connect.caleffi.com/api/v4/,
login POST user/login {email, password} -> {token, refresh_token},
Bearer auth, refresh POST token with header x-refresh-tkn.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from .const import API_BASE_URL, APP_VERSION, TOKEN_LIFESPAN_SEC

_LOGGER = logging.getLogger(__name__)


class CaleffiError(Exception):
    """Base error."""


class CaleffiAuthError(CaleffiError):
    """Invalid credentials."""


class CaleffiConnectionError(CaleffiError):
    """Network or server error."""


class CaleffiTlsError(CaleffiConnectionError):
    """TLS error, possibly client-certificate (mTLS) required."""


def parse_temperature(value: Any) -> float | None:
    """Parse a Caleffi temperature.

    The app stores temperatures as Long, almost certainly tenths of a
    degree (205 = 20.5 C) like the ModBus registers. Values above 40
    are divided by 10; smaller values are taken as degrees already.
    """
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if abs(number) > 40:
        return number / 10.0
    return number


def encode_temperature(celsius: float) -> int:
    """Encode a setpoint as tenths of a degree (assumption, see above)."""
    return int(round(celsius * 10))


def parse_zone(raw: dict[str, Any], code_sn: str) -> dict[str, Any]:
    """Normalize a raw zone payload from GET code/{sn}/zone."""
    from .const import QUICK_FUN_BY_VALUE

    quick_raw = raw.get("quick_function", raw.get("quick_fun"))
    if isinstance(quick_raw, dict):
        quick_value = quick_raw.get("quick_fun", quick_raw.get("value"))
    else:
        quick_value = quick_raw
    try:
        quick_value = int(quick_value) if quick_value is not None else None
    except (TypeError, ValueError):
        quick_value = None
    alarms = raw.get("alarms") or raw.get("warnings") or []
    if isinstance(alarms, dict):
        alarms = list(alarms.values())
    return {
        "code_sn": code_sn,
        "zone_id": str(raw.get("zone", raw.get("id", raw.get("zone_id", "")))),
        "name": raw.get("name") or raw.get("room") or "Zona",
        "room": raw.get("room"),
        "temp_room": parse_temperature(raw.get("temp_room")),
        "temp_set": parse_temperature(raw.get("temp_set")),
        "quick_fun_value": quick_value,
        "quick_fun": QUICK_FUN_BY_VALUE.get(quick_value),
        "summer": bool(raw.get("summer")),
        "alarms": alarms,
        "alarms_known": "alarms" in raw or "warnings" in raw,
        "dev_count": raw.get("dev_count"),
        "raw": raw,
    }


def extract_tokens(data):
    """Extract (token, refresh_token) from login/refresh payloads.

    Real payload (verified 2026-12-15): {user: {...}, refresh_token: ...,
    jwt: {token: ...}}. Also accept flat token/refresh variants.
    """
    if not isinstance(data, dict):
        return None, None
    token = data.get("token")
    if isinstance(token, dict):
        token = token.get("token") or token.get("access_token")
    jwt = data.get("jwt")
    if not token and isinstance(jwt, dict):
        token = jwt.get("token") or jwt.get("access_token")
    if not token and isinstance(jwt, str):
        token = jwt
    refresh = data.get("refresh_token") or data.get("refreshToken")
    if not refresh and isinstance(jwt, dict):
        refresh = jwt.get("refresh_token") or jwt.get("refreshToken")
    return token, refresh


def parse_quick_value(data):
    """Extract a quick_fun integer from varied payload shapes."""
    if isinstance(data, (int, float)):
        return int(data)
    if isinstance(data, dict):
        for key in ("quick_fun", "quick_function", "value"):
            if key in data:
                return parse_quick_value(data[key])
    return None


class CaleffiClient:
    """Minimal async client with token refresh on 401."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
        base_url: str = API_BASE_URL,
    ) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._base = base_url.rstrip("/") + "/"
        self._token: str | None = None
        self._refresh_token: str | None = None
        self._lock = asyncio.Lock()

    @property
    def email(self) -> str:
        return self._email

    def _headers(self, auth: bool = True) -> dict[str, str]:
        headers = {
            "User-Agent": "Android",
            "x-app-version": APP_VERSION,
            "Accept": "application/json",
        }
        if auth and self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def _request_raw(
        self, method: str, path: str, *, auth: bool = True, **kwargs: Any
    ) -> tuple[int, Any]:
        url = self._base + path.lstrip("/")
        try:
            async with self._session.request(
                method, url, headers=self._headers(auth), **kwargs
            ) as resp:
                try:
                    data = await resp.json(content_type=None)
                except Exception:  # noqa: BLE001 - non-JSON body
                    data = await resp.text()
                return resp.status, data
        except aiohttp.ClientSSLError as err:
            raise CaleffiTlsError(
                "Errore TLS verso il cloud Caleffi: possibile certificato "
                f"client (mTLS) richiesto dal server ({err})"
            ) from err
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.warning("Caleffi network error %s %s: %r", method, url, err)
            raise CaleffiConnectionError(f"Errore di rete Caleffi: {err}") from err

    async def login(self) -> None:
        """Log in and store tokens. Raises CaleffiAuthError on 401/403."""
        status, data = await self._request_raw(
            "POST",
            f"user/login?tokenLivespan={TOKEN_LIFESPAN_SEC}",
            auth=False,
            json={"email": self._email, "password": self._password},
        )
        if status in (401, 403):
            raise CaleffiAuthError("Credenziali Caleffi non valide")
        token, refresh = extract_tokens(data)
        if status >= 400 or not token:
            _LOGGER.warning(
                "Caleffi login failed HTTP %s, payload keys: %s",
                status,
                list(data.keys()) if isinstance(data, dict) else type(data).__name__,
            )
            raise CaleffiConnectionError(
                f"Login Caleffi fallito (HTTP {status})"
            )
        self._token = token
        self._refresh_token = refresh

    async def _refresh(self) -> bool:
        if not self._refresh_token:
            return False
        headers = self._headers(auth=False)
        headers["x-refresh-tkn"] = "true"
        url = self._base + f"token?tokenLivespan={TOKEN_LIFESPAN_SEC}"
        try:
            async with self._session.post(
                url,
                headers=headers,
                json={"email": self._email, "refresh_token": self._refresh_token},
            ) as resp:
                if resp.status >= 400:
                    return False
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return False
        token, refresh = extract_tokens(data)
        if token:
            self._token = token
            self._refresh_token = refresh or self._refresh_token
            return True
        return False

    async def request(self, method: str, path: str, **kwargs: Any) -> Any:
        """Authenticated request with one refresh/relogin retry on 401."""
        async with self._lock:
            if not self._token:
                await self.login()
            status, data = await self._request_raw(method, path, **kwargs)
            if status == 401:
                if not await self._refresh():
                    await self.login()
                status, data = await self._request_raw(method, path, **kwargs)
            if status in (401, 403):
                raise CaleffiAuthError("Sessione Caleffi non autorizzata")
            if status >= 400:
                raise CaleffiConnectionError(
                    f"API Caleffi HTTP {status} su {method} {path}"
                )
            return data

    async def async_get_gateways(self) -> list[dict[str, Any]]:
        data = await self.request("GET", "code", params={"my": "true"})
        if isinstance(data, dict):
            items = data.get("items") or data.get("codes") or data.get("data") or []
        else:
            items = data or []
        gateways = []
        for item in items:
            if not isinstance(item, dict):
                continue
            sn = (
                item.get("code_sn")
                or item.get("codeSn")
                or item.get("serial")
                or item.get("sn")
                or item.get("id")
            )
            if sn is None:
                continue
            gateways.append(
                {
                    "code_sn": str(sn),
                    "name": item.get("name") or f"Gateway {sn}",
                    "raw": item,
                }
            )
        return gateways

    async def async_get_zones(self, code_sn: str) -> list[dict[str, Any]]:
        data = await self.request("GET", f"code/{code_sn}/zone")
        if isinstance(data, dict):
            items = data.get("zones") or data.get("items") or data.get("data") or []
        else:
            items = data or []
        return [parse_zone(z, code_sn) for z in items if isinstance(z, dict)]

    async def async_set_zone(
        self,
        code_sn: str,
        zone_id: str,
        *,
        temp_set_c: float | None = None,
        quick_fun_value: int | None = None,
    ) -> Any:
        body: dict[str, Any] = {}
        if temp_set_c is not None:
            body["temp_set"] = encode_temperature(temp_set_c)
        if quick_fun_value is not None:
            body["quick_fun"] = quick_fun_value
        return await self.request(
            "PUT",
            f"code/{code_sn}/zone/{zone_id}",
            params={"force": "false", "skip_online_check": "false"},
            json=body,
        )


    async def async_get_gateway_quick(self, code_sn: str) -> int | None:
        """Gateway-wide quick function value, or None if unavailable."""
        try:
            data = await self.request("GET", f"code/{code_sn}/quickFun")
        except CaleffiError:
            return None
        return parse_quick_value(data)

    async def async_set_gateway_quick(
        self, code_sn: str, quick_fun_value: int
    ) -> Any:
        """Set the quick function on every zone of a gateway."""
        # editPref dell'app: PUT code/{sn} con JGlobalQuickFunReq.
        return await self.request(
            "PUT",
            f"code/{code_sn}",
            params={"force": "false", "skip_online_check": "false"},
            json={
                "global_quickFun": {
                    "quick_fun": quick_fun_value,
                    "temp_set": 0,
                    "duration_sec": 0,
                    "start_date": None,
                }
            },
        )
