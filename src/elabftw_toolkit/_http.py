"""Shared helpers for calling the eLabFTW API directly, without the SDK (internal).

Calling requests directly ignores the verify_ssl setting from client() and has no timeout,
so it hangs if the server does not respond. These helpers use the following defaults
(values passed by the caller take precedence).

  verify  : verify_ssl of the client whose api_client is passed (verified if none is passed)
  timeout : DEFAULT_TIMEOUT seconds

GET requests only are retried up to GET_RETRIES times, with a pause in between, on
transient failures (connection error, timeout, 429, 5xx); reads are safe to repeat.
"""
from __future__ import annotations

import json
import time
from typing import Any

import requests

DEFAULT_TIMEOUT = 60
GET_RETRIES = 4
RETRY_STATUS = {429, 500, 502, 503, 504}

CERT_HINT = (
    "The server certificate could not be verified, so nothing was sent. "
    "If the server uses an internal CA or a self-signed certificate, set ELABFTW_VERIFY_SSL (or verify_ssl=) "
    "to the path of its CA certificate (.pem). To connect without checking the certificate, "
    "on a network you trust, set ELABFTW_VERIFY_SSL=0 (or verify_ssl=False)."
)


def is_cert_error(exc: BaseException) -> bool:
    """True if the connection failed because the server certificate could not be verified."""
    return "CERTIFICATE_VERIFY_FAILED" in str(exc)


def cert_error(exc: BaseException) -> requests.exceptions.SSLError:
    """The error to raise for a certificate failure, with what to do about it."""
    return requests.exceptions.SSLError(f"{CERT_HINT} ({exc})")


def verify_of(api_client) -> bool | str:
    """The verify setting of one client: True, False, or the path of its CA certificate."""
    if api_client is None:
        return True
    configuration = api_client.configuration
    if not configuration.verify_ssl:
        return False
    return configuration.ssl_ca_cert or True


def _send(method: str, url: str, **kwargs) -> requests.Response:
    try:
        return requests.request(method, url, **kwargs)
    except requests.exceptions.SSLError as exc:
        if is_cert_error(exc):
            raise cert_error(exc) from exc
        raise


def request(method: str, url: str, *, api_client=None, **kwargs) -> requests.Response:
    """Send an HTTP request with the verify setting of api_client and the default timeout.

    GET requests only are retried up to GET_RETRIES times, with a pause in between, on transient failures
    (a certificate that cannot be verified is not transient and is raised at once).
    """
    kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
    kwargs.setdefault("verify", verify_of(api_client))
    if method.upper() != "GET":
        return _send(method, url, **kwargs)
    for i in range(GET_RETRIES):
        last = i == GET_RETRIES - 1
        try:
            response = _send(method, url, **kwargs)
        except (requests.ConnectionError, requests.Timeout) as exc:
            if last or is_cert_error(exc):
                raise
        else:
            if response.status_code not in RETRY_STATUS or last:
                return response
        time.sleep(2 ** (i + 1))
    raise AssertionError("unreachable")  # pragma: no cover


def get(url: str, **kwargs) -> requests.Response:
    """Send a GET request (transient failures are retried)."""
    return request("GET", url, **kwargs)


def post(url: str, **kwargs) -> requests.Response:
    """Send a POST request."""
    return request("POST", url, **kwargs)


def patch(url: str, **kwargs) -> requests.Response:
    """Send a PATCH request."""
    return request("PATCH", url, **kwargs)


def delete(url: str, **kwargs) -> requests.Response:
    """Send a DELETE request."""
    return request("DELETE", url, **kwargs)


# -- Call API v2 using the host and key of an api_client (elabapi_python.ApiClient)

def base_url(api_client) -> str:
    """Return the api_client's host (the API v2 URL, without a trailing /)."""
    return str(api_client.configuration.host).rstrip("/")


def _headers(api_client) -> dict[str, str]:
    return {
        "Authorization": api_client.configuration.api_key["api_key"],
        "Accept": "application/json",
    }


def _check(response: requests.Response) -> None:
    """On 4xx / 5xx, raise requests.HTTPError including the server's message."""
    if response.status_code < 400:
        return
    try:
        message = response.json().get("message", response.text)
    except (ValueError, AttributeError):
        message = response.text
    raise requests.HTTPError(
        f"{response.request.method} {response.url} -> {response.status_code}: {str(message)[:300]}",
        response=response,
    )


def api_get(api_client, path: str, **params) -> Any:
    """Return the JSON of GET <host>/<path> (e.g. api_get(c, "/items/5"))."""
    response = get(base_url(api_client) + "/" + path.lstrip("/"), headers=_headers(api_client), params=params or None,
                   api_client=api_client)
    _check(response)
    return response.json()


def api_patch(api_client, path: str, body: dict) -> Any:
    """PATCH <host>/<path> and return the response JSON (None if there is no body).

    If body["metadata"] is a dict, it is sent as a JSON string (eLabFTW expects a string).
    """
    body = dict(body)
    if isinstance(body.get("metadata"), dict):
        body["metadata"] = json.dumps(body["metadata"], ensure_ascii=False)
    response = patch(base_url(api_client) + "/" + path.lstrip("/"), headers=_headers(api_client), json=body,
                     api_client=api_client)
    _check(response)
    return response.json() if response.content else None


def api_post(api_client, path: str, body: dict) -> Any:
    """POST <host>/<path> (JSON) and return the response JSON (None if there is no body).

    When creating something, eLabFTW returns no body and puts the new URL in the Location
    header, so without a body this returns {"location": ...} (None if there is no Location either).
    """
    response = post(base_url(api_client) + "/" + path.lstrip("/"), headers=_headers(api_client), json=body,
                    api_client=api_client)
    _check(response)
    if response.content:
        try:
            return response.json()
        except ValueError:
            return None
    location = response.headers.get("Location") if response.headers else None
    return {"location": location} if location else None
