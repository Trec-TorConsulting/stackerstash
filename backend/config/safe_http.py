from __future__ import annotations

import ipaddress
import re
import socket
import typing
from urllib.parse import quote

import httpcore
import httpx

_CERT_NUMBER_RE = re.compile(r"^[A-Za-z0-9.-]{3,32}$")


class SSRFBlockedError(ValueError):
    """Raised when an outbound HTTP target violates SSRF or host/port policy."""


def is_global_ip(raw_ip: str) -> bool:
    """Return True only when raw_ip resolves to a globally routable unicast address."""
    cleaned = (raw_ip or "").strip().split("%", 1)[0]
    try:
        ip = ipaddress.ip_address(cleaned)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
    )


def validate_and_resolve_host(
    host: str,
    port: int,
    *,
    allowed_hosts: set[str] | None = None,
    allowed_ports: set[int] | None = None,
) -> str:
    """Validate host/port policy, resolve DNS once, and return the pinned IP string."""
    normalized = (host or "").strip().lower().rstrip(".")
    if not normalized:
        raise SSRFBlockedError("Target hostname is empty.")
    if allowed_ports is not None and port not in allowed_ports:
        raise SSRFBlockedError(f"Port {port} is not in allowed ports.")

    explicitly_allowed = bool(allowed_hosts and normalized in allowed_hosts)
    if not explicitly_allowed and (
        normalized in {"localhost", "localhost.localdomain"}
        or normalized.endswith((".localhost", ".local", ".internal", ".svc", ".cluster.local", ".metadata"))
    ):
        raise SSRFBlockedError(f"Blocked internal host: {normalized}")

    try:
        addrinfo = socket.getaddrinfo(normalized, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise SSRFBlockedError(f"Could not resolve host '{normalized}': {exc}") from exc

    if not addrinfo:
        raise SSRFBlockedError(f"No IP addresses resolved for host '{normalized}'.")

    pinned_ip: str | None = None
    for entry in addrinfo:
        sockaddr = entry[4]
        if not sockaddr:
            continue
        candidate_ip = str(sockaddr[0])
        if not explicitly_allowed and not is_global_ip(candidate_ip):
            raise SSRFBlockedError(f"Blocked non-global IP address for host '{normalized}'.")
        if pinned_ip is None:
            pinned_ip = candidate_ip

    if pinned_ip is None:
        raise SSRFBlockedError(f"No usable socket address resolved for host '{normalized}'.")
    return pinned_ip


class PinnedSSRFSafeBackend(httpcore.SyncBackend):
    """Sync network backend that pins TCP connections to DNS-validated IPs."""

    def __init__(
        self,
        *,
        allowed_hosts: set[str] | None = None,
        allowed_ports: set[int] | None = None,
    ) -> None:
        super().__init__()
        self.allowed_hosts = allowed_hosts
        self.allowed_ports = allowed_ports

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: typing.Iterable[typing.Any] | None = None,
    ) -> httpcore.NetworkStream:
        try:
            pinned_ip = validate_and_resolve_host(
                host,
                port,
                allowed_hosts=self.allowed_hosts,
                allowed_ports=self.allowed_ports,
            )
        except SSRFBlockedError as exc:
            raise httpcore.ConnectError(str(exc)) from exc
        return super().connect_tcp(
            pinned_ip,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )


class PinnedSSRFSafeTransport(httpx.HTTPTransport):
    """httpx transport enforcing DNS-pinned SSRF validation at TCP connect time."""

    def __init__(
        self,
        *,
        allowed_hosts: set[str] | None = None,
        allowed_ports: set[int] | None = None,
        verify: bool = True,
    ) -> None:
        super().__init__(verify=verify, trust_env=False)
        self._pool._network_backend = PinnedSSRFSafeBackend(
            allowed_hosts=allowed_hosts,
            allowed_ports=allowed_ports,
        )


def create_safe_httpx_client(
    *,
    timeout: float = 10.0,
    allowed_hosts: set[str] | None = None,
    allowed_ports: set[int] | None = None,
) -> httpx.Client:
    """Return an httpx.Client with redirects disabled, env proxies ignored, and SSRF pinning."""
    return httpx.Client(
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,
        transport=PinnedSSRFSafeTransport(
            allowed_hosts=allowed_hosts,
            allowed_ports=allowed_ports,
        ),
    )


def read_bounded_response(resp: httpx.Response, max_bytes: int) -> bytes:
    """Stream an httpx response up to max_bytes, raising ValueError if exceeded."""
    content_length = resp.headers.get("content-length")
    if content_length:
        try:
            parsed_len = int(content_length)
        except ValueError:
            parsed_len = None
        if parsed_len is not None and parsed_len > max_bytes:
            raise ValueError(f"Response exceeds {max_bytes} byte limit.")

    buf = bytearray()
    for chunk in resp.iter_bytes():
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise ValueError(f"Response exceeds {max_bytes} byte limit.")
    return bytes(buf)


def validate_cert_number(cert: str) -> str:
    """Validate grading certificate numbers against path-traversal and query injection."""
    cleaned = (cert or "").strip()
    if not cleaned or ".." in cleaned or not _CERT_NUMBER_RE.fullmatch(cleaned):
        raise ValueError("Invalid certification number format.")
    return cleaned


def encode_cert_number(cert: str) -> str:
    """Validate and URL-encode a certification number for safe URL path/query interpolation."""
    return quote(validate_cert_number(cert), safe="")
