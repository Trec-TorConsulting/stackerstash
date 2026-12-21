"""Unified grading-service certificate authority registry and adapters.

All outbound requests validate ``cert_number`` against ``^[A-Za-z0-9-]{4,24}$``,
enforce per-adapter HTTPS host allowlists, disable redirects, route through the
Redis-backed circuit breaker (``resilient_get``), and degrade gracefully to
``UNVERIFIED`` on HTTP 401/403/429, CAPTCHA/bot challenges, timeouts, or outages.
No CAPTCHA, Cloudflare, or undocumented auth gates are ever bypassed.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Protocol
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone

from apps.catalog.reference_data.cert_patterns import build_cert_verification_url
from config.safe_http import encode_cert_number

logger = logging.getLogger(__name__)

_STRICT_CERT_RE = re.compile(r"^[A-Za-z0-9-]{4,24}$")
_YEAR_RE = re.compile(r"\b(1\d{3}|20\d{2})\b")
_DETAILS_RE = re.compile(r"\b(DETAILS|GENUINE|UNC\s+DETAILS|AU\s+DETAILS|CLEANED|DAMAGED)\b", re.I)

_CHALLENGE_MARKERS = (
    "cf-browser-verification",
    "just a moment",
    "captcha",
    "recaptcha",
    "hcaptcha",
    "turnstile",
    "access denied",
)

_DENOM_ALIASES: dict[str, str] = {
    "$1": "dollar",
    "1 dollar": "dollar",
    "one dollar": "dollar",
    "dollar": "dollar",
    "1$": "dollar",
    "10c": "dime",
    "10 cents": "dime",
    "one dime": "dime",
    "dime": "dime",
    "$0.10": "dime",
    "50c": "half_dollar",
    "50 cents": "half_dollar",
    "half dollar": "half_dollar",
    "$0.50": "half_dollar",
    "25c": "quarter",
    "25 cents": "quarter",
    "quarter": "quarter",
    "quarter dollar": "quarter",
    "$0.25": "quarter",
    "5c": "nickel",
    "5 cents": "nickel",
    "five cents": "nickel",
    "nickel": "nickel",
    "$0.05": "nickel",
    "1c": "cent",
    "1 cent": "cent",
    "one cent": "cent",
    "cent": "cent",
    "penny": "cent",
    "$0.01": "cent",
}

_PROVIDER_TOKEN_CONFIG: dict[str, tuple[str, str]] = {
    "PCGS": ("PCGS", "PLATFORM_PCGS_API_TOKEN"),
    "PSA": ("PSA_API_TOKEN", "PLATFORM_PSA_API_TOKEN"),
    "NGC": ("NGC", "PLATFORM_NGC_API_TOKEN"),
}

SUPPORTED_GRADER_CODES: tuple[str, ...] = (
    "PCGS",
    "NGC",
    "CACG",
    "PMG",
    "PCGS_BANKNOTE",
    "ANACS",
    "ICG",
    "PSA",
    "CGC",
    "BGS",
    "SGC",
    "TAG",
)


class CertVerificationStatus(StrEnum):
    VERIFIED = "VERIFIED"
    NOT_FOUND = "NOT_FOUND"
    MISMATCH = "MISMATCH"
    UNVERIFIED = "UNVERIFIED"


@dataclass
class CertVerificationResult:
    status: CertVerificationStatus
    grading_service: str
    cert_number: str
    source: str = ""
    verification_url: str = ""
    title: str = ""
    year: str = ""
    denomination: str = ""
    mint_mark: str = ""
    series: str = ""
    variety: str = ""
    grade: str = ""
    designation: str = ""
    is_details_grade: bool = False
    country: str = ""
    composition: str = ""
    metal_type: str = ""
    weight: str = ""
    gross_weight_grams: Decimal | None = None
    diameter_mm: Decimal | None = None
    mintage: int | None = None
    designer: str = ""
    edge_type: str = ""
    catalog_numbers: dict[str, str] = field(default_factory=dict)
    population: int | None = None
    population_higher: int | None = None
    official_images: list[str] = field(default_factory=list)
    set_name: str = ""
    card_number: str = ""
    market_value: Decimal | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)
    discrepancies: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checked_at: datetime | None = None

    def to_public_identity_dict(self) -> dict[str, Any]:
        """Return safe non-price authority facts suitable for PublicCertIdentity."""
        data: dict[str, Any] = {
            "grade": self.grade,
            "designation": self.designation,
            "year": self.year,
            "denomination": self.denomination,
            "title": self.title,
            "mint_mark": self.mint_mark,
            "series": self.series,
            "variety": self.variety,
            "country": self.country,
            "composition": self.composition,
            "metal_type": self.metal_type,
            "weight": self.weight,
            "catalog_numbers": dict(self.catalog_numbers),
            "population": self.population,
            "population_higher": self.population_higher,
            "official_images": list(self.official_images),
            "verification_status": (
                CertVerificationStatus.NOT_FOUND.value
                if self.status == CertVerificationStatus.NOT_FOUND
                else CertVerificationStatus.VERIFIED.value
            ),
            "verification_source": self.source,
            "verification_url": self.verification_url,
        }
        return {k: v for k, v in data.items() if v not in ("", {}, [], None)}

    def to_cache_payload(self) -> dict[str, Any]:
        """Return workspace-scoped cache payload (includes market_value & raw)."""
        legacy = self.to_legacy_dict()
        if self.market_value is not None:
            legacy["market_value"] = str(self.market_value)
        specs = dict(legacy.get("specs") or {})
        for k, v in list(specs.items()):
            if isinstance(v, Decimal):
                specs[k] = str(v)
        legacy["specs"] = specs
        return legacy

    def to_legacy_dict(self) -> dict[str, Any]:
        """Serialize to backwards-compatible dict used by providers/vision/appraisal."""
        specs: dict[str, Any] = {}
        for attr in (
            "mint_mark",
            "mintage",
            "variety",
            "composition",
            "gross_weight_grams",
            "diameter_mm",
            "edge_type",
            "designer",
            "set_name",
            "card_number",
            "series",
            "designation",
            "country",
            "metal_type",
            "weight",
        ):
            val = getattr(self, attr)
            if val not in (None, ""):
                specs[attr] = val
        if self.catalog_numbers:
            specs["catalog_numbers"] = dict(self.catalog_numbers)
        if self.population is not None:
            specs["population"] = self.population
            specs["total_population"] = self.population
        if self.population_higher is not None:
            specs["population_higher"] = self.population_higher
        if self.official_images:
            specs["official_images"] = list(self.official_images)
        if self.is_details_grade:
            specs["is_details_grade"] = True
        if self.grading_service == "PSA":
            specs["psa_pop"] = self.population
            specs["psa_pop_higher"] = self.population_higher
            if self.raw_payload.get("SpecID") is not None:
                specs["psa_spec_id"] = self.raw_payload["SpecID"]
            if self.raw_payload.get("LabelType"):
                specs["psa_label_type"] = str(self.raw_payload["LabelType"]).strip()
            if self.raw_payload.get("Qualifier"):
                specs["psa_qualifier"] = str(self.raw_payload["Qualifier"]).strip()
        out: dict[str, Any] = {
            "source": self.source or self.grading_service,
            "grading_service": self.grading_service,
            "cert_number": self.cert_number,
            "verification_url": self.verification_url,
            "cert_verification_status": self.status.value,
            "cert_verification_source": self.source or self.grading_service,
            "cert_verification_url": self.verification_url,
            "market_value": self.market_value,
            "title": self.title,
            "year": self.year,
            "denomination": self.denomination,
            "mint_mark": self.mint_mark,
            "series": self.series,
            "variety": self.variety,
            "grade": self.grade,
            "designation": self.designation,
            "is_details_grade": self.is_details_grade,
            "country": self.country,
            "composition": self.composition,
            "metal_type": self.metal_type,
            "weight": self.weight,
            "catalog_numbers": dict(self.catalog_numbers),
            "population": self.population,
            "population_higher": self.population_higher,
            "official_images": list(self.official_images),
            "discrepancies": list(self.discrepancies),
            "warnings": list(self.warnings),
            "specs": specs,
            "raw": dict(self.raw_payload),
        }
        return out


def is_valid_authority_cert(cert_number: str) -> bool:
    """Validate cert number strictly against ^[A-Za-z0-9-]{4,24}$."""
    return bool(_STRICT_CERT_RE.fullmatch((cert_number or "").strip()))


def _norm_grade(value: str) -> str:
    cleaned = re.sub(r"[\s\-._]+", "", (value or "").strip().upper())
    return cleaned


def _norm_year(value: str) -> str:
    match = _YEAR_RE.search(str(value or ""))
    return match.group(1) if match else ""


def _norm_mint_mark(value: str) -> str:
    return (value or "").strip().upper()


def _norm_denomination(value: str) -> str:
    key = re.sub(r"\s+", " ", (value or "").strip().lower())
    return _DENOM_ALIASES.get(key, key)


def reconcile_claimed_vs_authority(
    claimed: dict[str, Any] | None,
    result: CertVerificationResult,
) -> CertVerificationResult:
    """Compare claimed candidate/item fields against VERIFIED authority facts."""
    if result.status == CertVerificationStatus.NOT_FOUND:
        msg = f"{result.grading_service} reported certification number {result.cert_number} was not found."
        if msg not in result.warnings:
            result.warnings.append(msg)
        return result
    if result.status != CertVerificationStatus.VERIFIED or not claimed:
        return result

    checks = (
        ("grade", _norm_grade, result.grade),
        ("year", _norm_year, result.year),
        ("denomination", _norm_denomination, result.denomination),
        ("mint_mark", _norm_mint_mark, result.mint_mark),
    )
    discrepancies: list[dict[str, str]] = []
    warnings: list[str] = list(result.warnings)
    for field_name, normalizer, auth_val in checks:
        claimed_raw = str(claimed.get(field_name) or "").strip()
        auth_raw = str(auth_val or "").strip()
        if not claimed_raw or not auth_raw:
            continue
        if normalizer(claimed_raw) != normalizer(auth_raw):
            discrepancies.append(
                {
                    "field": field_name,
                    "claimed": claimed_raw,
                    "authoritative": auth_raw,
                }
            )
            warnings.append(
                f"Cert mismatch on {field_name}: claimed '{claimed_raw}', "
                f"{result.grading_service} reports '{auth_raw}'."
            )
    if discrepancies:
        result.status = CertVerificationStatus.MISMATCH
        result.discrepancies = discrepancies
        result.warnings = warnings
    return result


def resolve_grader_token(
    grading_service: str,
    *,
    workspace: Any = None,
    explicit_token: str | None = None,
) -> tuple[str | None, str]:
    """Resolve grader token in order: explicit -> workspace BYOK -> platform env -> NONE."""
    cleaned_explicit = (explicit_token or "").strip()
    if cleaned_explicit:
        return cleaned_explicit, "EXPLICIT"

    svc = (grading_service or "").strip().upper()
    cfg = _PROVIDER_TOKEN_CONFIG.get(svc)
    if cfg is None:
        return None, "NONE"

    provider_key, env_setting = cfg
    if workspace is not None:
        from apps.accounts.models import resolve_workspace_secret

        byok = (resolve_workspace_secret(workspace, provider_key) or "").strip()
        if byok:
            return byok, "BYOK"

    platform_tok = str(getattr(settings, env_setting, "") or "").strip()
    if platform_tok:
        return platform_tok, "PLATFORM"

    return None, "NONE"


def _is_challenge_body(text: str) -> bool:
    low = (text or "").lower()
    return any(marker in low for marker in _CHALLENGE_MARKERS)


def _safe_authority_get(
    url: str,
    *,
    allowed_hosts: frozenset[str],
    provider_name: str,
    headers: dict[str, str] | None = None,
    timeout: float = 6.0,
) -> tuple[str, dict[str, Any] | None]:
    """Execute a strict HTTPS allowlisted GET routed through resilient_get."""
    from apps.valuation.providers import resilient_get

    parsed = urlparse(url)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if parsed.scheme != "https" or host not in allowed_hosts:
        return "DISALLOWED_HOST", None

    try:
        from apps.valuation import providers as _providers_mod

        client_cls = _providers_mod.httpx.Client
        with client_cls(timeout=timeout, follow_redirects=False, trust_env=False) as client:
            resp = resilient_get(
                client,
                url,
                provider_name=provider_name,
                max_retries=1,
                headers=headers or {},
            )
    except Exception as exc:
        logger.warning("Authority lookup error for %s: %s", provider_name, type(exc).__name__)
        return "ERROR", None

    if resp is None:
        return "CIRCUIT_OPEN", None

    status_code = getattr(resp, "status_code", 200)
    if status_code in {301, 302, 303, 307, 308}:
        location = (getattr(resp, "headers", {}).get("location") or "").strip()
        loc_host = (urlparse(location).hostname or "").strip().lower().rstrip(".")
        if not loc_host or loc_host not in allowed_hosts:
            return "BLOCKED_REDIRECT", None
        return "REDIRECT_UNFOLLOWED", None

    if status_code in {401, 403, 429}:
        return "BLOCKED", None

    if status_code == 404:
        return "NOT_FOUND", None

    if status_code >= 500:
        return "ERROR", None

    if status_code != 200:
        return "UNEXPECTED", None

    body_text = getattr(resp, "text", "") or ""
    if _is_challenge_body(body_text):
        return "BLOCKED", None

    try:
        data = resp.json()
    except ValueError:
        return "ERROR", None
    if not isinstance(data, dict):
        return "ERROR", None
    return "OK", data


def _to_int(val: Any) -> int | None:
    if val in (None, ""):
        return None
    try:
        return int(str(val).replace(",", "").strip())
    except (ValueError, TypeError):
        return None


def _to_decimal(val: Any, places: str = "0.01") -> Decimal | None:
    if val in (None, ""):
        return None
    try:
        return Decimal(str(val).replace(",", "").strip()).quantize(Decimal(places))
    except Exception:
        return None


def _extract_images(raw: dict[str, Any]) -> list[str]:
    images: list[str] = []
    for key in ("Images", "TrueView", "images", "official_images"):
        val = raw.get(key)
        if isinstance(val, str) and val.startswith("https://"):
            images.append(val)
        elif isinstance(val, list):
            for entry in val:
                if isinstance(entry, str) and entry.startswith("https://"):
                    images.append(entry)
                elif isinstance(entry, dict):
                    img_url = str(entry.get("Url") or entry.get("url") or "").strip()
                    if img_url.startswith("https://"):
                        images.append(img_url)
    return list(dict.fromkeys(images))


def _unverified(service: str, cert: str, *, source: str = "", warning: str = "") -> CertVerificationResult:
    return CertVerificationResult(
        status=CertVerificationStatus.UNVERIFIED,
        grading_service=service,
        cert_number=cert,
        source=source or service,
        verification_url=build_cert_verification_url(service, cert) or "",
        warnings=[warning] if warning else [],
        checked_at=timezone.now(),
    )


def _not_found(service: str, cert: str, *, source: str) -> CertVerificationResult:
    return CertVerificationResult(
        status=CertVerificationStatus.NOT_FOUND,
        grading_service=service,
        cert_number=cert,
        source=source,
        verification_url=build_cert_verification_url(service, cert) or "",
        warnings=[f"{service} reported certification number {cert} was not found."],
        checked_at=timezone.now(),
    )


class CertAuthorityAdapter(Protocol):
    service_codes: tuple[str, ...]
    allowed_hosts: frozenset[str]
    supports_public_lookup: bool

    def verify(
        self,
        service: str,
        cert_number: str,
        *,
        token: str | None = None,
        timeout: float = 6.0,
    ) -> CertVerificationResult: ...


class PCGSAdapter:
    service_codes: tuple[str, ...] = ("PCGS",)
    allowed_hosts: frozenset[str] = frozenset({"api.pcgs.com"})
    supports_public_lookup: bool = False

    def verify(
        self,
        service: str,
        cert_number: str,
        *,
        token: str | None = None,
        timeout: float = 6.0,
    ) -> CertVerificationResult:
        if not token:
            return _unverified("PCGS", cert_number, source="PCGS")
        encoded = encode_cert_number(cert_number)
        url = f"https://api.pcgs.com/publicapi/coindetails/GetCoinFactsByCertNo/{encoded}"
        outcome, data = _safe_authority_get(
            url,
            allowed_hosts=self.allowed_hosts,
            provider_name="pcgs_cert",
            headers={"Authorization": f"bearer {token}", "Accept": "application/json"},
            timeout=timeout,
        )
        if outcome == "NOT_FOUND":
            return _not_found("PCGS", cert_number, source="PCGS_API")
        if outcome != "OK" or data is None:
            return _unverified("PCGS", cert_number, source="PCGS_API")

        if data.get("IsValidRequest") is False or (
            str(data.get("ServerMessage") or "").lower().find("not found") >= 0
        ):
            return _not_found("PCGS", cert_number, source="PCGS_API")

        grade = str(data.get("Grade") or data.get("GradeName") or "").strip()
        title = str(data.get("Name") or data.get("CoinName") or "").strip()
        year = str(data.get("Year") or "").strip()
        pcgs_no = str(data.get("PCGSNo") or "").strip()
        raw_price = data.get("PriceGuideValue") or data.get("PCGSPriceGuide")
        mv = _to_decimal(raw_price, "0.01")
        if mv is not None and mv <= Decimal("0"):
            mv = None
        if not any((grade, title, year, pcgs_no, mv)):
            return _not_found("PCGS", cert_number, source="PCGS_API")

        catalog_numbers = {"PCGS": pcgs_no} if pcgs_no else {}
        return CertVerificationResult(
            status=CertVerificationStatus.VERIFIED,
            grading_service="PCGS",
            cert_number=cert_number,
            source="PCGS",
            verification_url=build_cert_verification_url("PCGS", cert_number) or "",
            title=title[:200],
            year=year[:16],
            denomination=str(data.get("Denomination") or "").strip()[:64],
            mint_mark=str(data.get("MintMark") or "").strip()[:16],
            series=str(data.get("SeriesName") or "").strip()[:120],
            variety=str(data.get("Variety") or "").strip()[:120],
            grade=grade[:32],
            designation=str(data.get("Designation") or "").strip()[:64],
            is_details_grade=bool(_DETAILS_RE.search(grade)),
            country=str(data.get("Country") or "").strip()[:100],
            composition=str(data.get("Composition") or data.get("MetalContent") or "").strip()[:120],
            edge_type=str(data.get("Edge") or "").strip()[:64],
            gross_weight_grams=_to_decimal(data.get("Weight"), "0.0001"),
            diameter_mm=_to_decimal(data.get("Diameter"), "0.01"),
            mintage=_to_int(data.get("Mintage")),
            designer=str(data.get("Designer") or "").strip()[:120],
            catalog_numbers=catalog_numbers,
            population=_to_int(data.get("Population")),
            population_higher=_to_int(data.get("PopHigher")),
            official_images=_extract_images(data),
            market_value=mv,
            raw_payload=data,
            checked_at=timezone.now(),
        )


class PSAAdapter:
    service_codes: tuple[str, ...] = ("PSA",)
    allowed_hosts: frozenset[str] = frozenset({"api.psacard.com"})
    supports_public_lookup: bool = False

    def verify(
        self,
        service: str,
        cert_number: str,
        *,
        token: str | None = None,
        timeout: float = 6.0,
    ) -> CertVerificationResult:
        if not token:
            return _unverified("PSA", cert_number, source="PSA")
        encoded = encode_cert_number(cert_number)
        url = f"https://api.psacard.com/publicapi/cert/GetByCertNumber/{encoded}"
        outcome, data = _safe_authority_get(
            url,
            allowed_hosts=self.allowed_hosts,
            provider_name="psa_cert",
            headers={"Authorization": f"bearer {token}", "Accept": "application/json"},
            timeout=timeout,
        )
        if outcome == "NOT_FOUND":
            return _not_found("PSA", cert_number, source="PSA_API")
        if outcome != "OK" or data is None:
            return _unverified("PSA", cert_number, source="PSA_API")

        psa_cert = data.get("PSACert") if isinstance(data.get("PSACert"), dict) else data
        if data.get("IsValidRequest") is False or not psa_cert.get("CertNumber"):
            return _not_found("PSA", cert_number, source="PSA_API")

        subject = str(psa_cert.get("Subject") or "").strip()
        brand = str(psa_cert.get("Brand") or "").strip()
        year = str(psa_cert.get("Year") or "").strip()
        card_num = str(psa_cert.get("CardNumber") or "").strip()
        grade = str(psa_cert.get("GradeDescription") or psa_cert.get("CardGrade") or "").strip()
        spec_id = str(psa_cert.get("SpecID") or "").strip()
        label_type = str(psa_cert.get("LabelType") or "").strip()
        qualifier = str(psa_cert.get("Qualifier") or "").strip()
        designation = " ".join(p for p in (label_type, qualifier) if p).strip()
        title = " ".join(p for p in (year, brand, subject, f"#{card_num}" if card_num else "") if p)
        return CertVerificationResult(
            status=CertVerificationStatus.VERIFIED,
            grading_service="PSA",
            cert_number=cert_number,
            source="PSA",
            verification_url=build_cert_verification_url("PSA", cert_number) or "",
            title=title[:200],
            year=year[:16],
            series=brand[:120],
            variety=str(psa_cert.get("Variety") or "").strip()[:120],
            grade=grade[:32],
            designation=designation[:64],
            is_details_grade=bool(_DETAILS_RE.search(grade)),
            set_name=brand[:120],
            card_number=card_num[:64],
            catalog_numbers={"PSA_SPEC": spec_id} if spec_id else {},
            population=_to_int(psa_cert.get("TotalPopulation")),
            population_higher=_to_int(psa_cert.get("PopulationHigher")),
            official_images=_extract_images(psa_cert),
            raw_payload=psa_cert,
            checked_at=timezone.now(),
        )


class NGCAdapter:
    service_codes: tuple[str, ...] = ("NGC",)
    allowed_hosts: frozenset[str] = frozenset({"api.ngccoin.com", "www.ngccoin.com"})
    supports_public_lookup: bool = False

    def verify(
        self,
        service: str,
        cert_number: str,
        *,
        token: str | None = None,
        timeout: float = 6.0,
    ) -> CertVerificationResult:
        if not token:
            return _unverified("NGC", cert_number, source="NGC")
        encoded = encode_cert_number(cert_number)
        url = f"https://api.ngccoin.com/v1/cert/{encoded}"
        outcome, data = _safe_authority_get(
            url,
            allowed_hosts=self.allowed_hosts,
            provider_name="ngc_cert",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            timeout=timeout,
        )
        if outcome == "NOT_FOUND":
            return _not_found("NGC", cert_number, source="NGC_API")
        if outcome != "OK" or data is None:
            return _unverified("NGC", cert_number, source="NGC_API")

        grade = str(data.get("grade") or data.get("Grade") or "").strip()
        title = str(data.get("title") or data.get("description") or data.get("Name") or "").strip()
        year = str(data.get("year") or data.get("Year") or "").strip()
        if not any((grade, title, year)):
            return _not_found("NGC", cert_number, source="NGC_API")

        cats = data.get("catalog_numbers") if isinstance(data.get("catalog_numbers"), dict) else {}
        return CertVerificationResult(
            status=CertVerificationStatus.VERIFIED,
            grading_service="NGC",
            cert_number=cert_number,
            source="NGC",
            verification_url=build_cert_verification_url("NGC", cert_number) or "",
            title=title[:200],
            year=year[:16],
            denomination=str(data.get("denomination") or "").strip()[:64],
            mint_mark=str(data.get("mint_mark") or "").strip()[:16],
            series=str(data.get("series") or "").strip()[:120],
            variety=str(data.get("variety") or "").strip()[:120],
            grade=grade[:32],
            designation=str(data.get("designation") or "").strip()[:64],
            is_details_grade=bool(_DETAILS_RE.search(grade)),
            country=str(data.get("country") or "").strip()[:100],
            composition=str(data.get("composition") or "").strip()[:120],
            metal_type=str(data.get("metal_type") or "").strip()[:16],
            weight=str(data.get("weight") or "").strip()[:64],
            catalog_numbers={str(k): str(v) for k, v in cats.items() if v not in (None, "")},
            population=_to_int(data.get("population")),
            population_higher=_to_int(data.get("population_higher")),
            official_images=_extract_images(data),
            raw_payload=data,
            checked_at=timezone.now(),
        )


class SanctionedFallbackAdapter:
    """Adapter for graders without a configured live API; supports optional public endpoint."""

    def __init__(
        self,
        service_code: str,
        allowed_hosts: frozenset[str],
        public_endpoint_template: str | None = None,
    ) -> None:
        self.service_codes = (service_code,)
        self.allowed_hosts = allowed_hosts
        self.public_endpoint_template = public_endpoint_template
        self.supports_public_lookup = bool(public_endpoint_template)

    def verify(
        self,
        service: str,
        cert_number: str,
        *,
        token: str | None = None,
        timeout: float = 6.0,
    ) -> CertVerificationResult:
        if not self.public_endpoint_template:
            return _unverified(service, cert_number, source=service)
        encoded = encode_cert_number(cert_number)
        url = self.public_endpoint_template.format(cert=encoded)
        outcome, data = _safe_authority_get(
            url,
            allowed_hosts=self.allowed_hosts,
            provider_name=f"{service.lower()}_cert",
            timeout=timeout,
        )
        if outcome == "NOT_FOUND":
            return _not_found(service, cert_number, source=f"{service}_PUBLIC")
        if outcome != "OK" or data is None:
            return _unverified(service, cert_number, source=f"{service}_PUBLIC")

        grade = str(data.get("grade") or "").strip()
        title = str(data.get("title") or "").strip()
        if not grade and not title:
            return _not_found(service, cert_number, source=f"{service}_PUBLIC")
        return CertVerificationResult(
            status=CertVerificationStatus.VERIFIED,
            grading_service=service,
            cert_number=cert_number,
            source=f"{service}_PUBLIC",
            verification_url=build_cert_verification_url(service, cert_number) or "",
            title=title[:200],
            year=str(data.get("year") or "").strip()[:16],
            denomination=str(data.get("denomination") or "").strip()[:64],
            grade=grade[:32],
            designation=str(data.get("designation") or "").strip()[:64],
            is_details_grade=bool(_DETAILS_RE.search(grade)),
            population=_to_int(data.get("population")),
            population_higher=_to_int(data.get("population_higher")),
            raw_payload=data,
            checked_at=timezone.now(),
        )


def _result_from_cache(service: str, cert: str, cached: dict[str, Any]) -> CertVerificationResult:
    status_str = str(cached.get("verification_status") or cached.get("cert_verification_status") or "VERIFIED").upper()
    if status_str == CertVerificationStatus.NOT_FOUND.value:
        return _not_found(service, cert, source=str(cached.get("verification_source") or "CACHE"))
    specs = cached.get("specs") if isinstance(cached.get("specs"), dict) else {}
    raw = cached.get("raw") if isinstance(cached.get("raw"), dict) else {}
    mv = _to_decimal(cached.get("market_value"), "0.01") if cached.get("market_value") is not None else None
    grade = str(cached.get("grade") or raw.get("Grade") or raw.get("GradeName") or "").strip()
    catalog = cached.get("catalog_numbers") or specs.get("catalog_numbers") or {}
    return CertVerificationResult(
        status=CertVerificationStatus.VERIFIED,
        grading_service=service,
        cert_number=cert,
        source=str(cached.get("source") or cached.get("verification_source") or service),
        verification_url=str(
            cached.get("verification_url") or build_cert_verification_url(service, cert) or ""
        ),
        title=str(cached.get("title") or specs.get("title") or raw.get("Name") or raw.get("CoinName") or "").strip(),
        year=str(cached.get("year") or specs.get("year") or raw.get("Year") or "").strip(),
        denomination=str(cached.get("denomination") or raw.get("Denomination") or "").strip(),
        mint_mark=str(cached.get("mint_mark") or specs.get("mint_mark") or raw.get("MintMark") or "").strip(),
        series=str(cached.get("series") or specs.get("series") or "").strip(),
        variety=str(cached.get("variety") or specs.get("variety") or "").strip(),
        grade=grade,
        designation=str(cached.get("designation") or specs.get("designation") or raw.get("Designation") or "").strip(),
        is_details_grade=bool(specs.get("is_details_grade") or _DETAILS_RE.search(grade)),
        country=str(cached.get("country") or specs.get("country") or "").strip(),
        composition=str(cached.get("composition") or specs.get("composition") or "").strip(),
        metal_type=str(cached.get("metal_type") or specs.get("metal_type") or "").strip(),
        weight=str(cached.get("weight") or specs.get("weight") or "").strip(),
        gross_weight_grams=_to_decimal(specs.get("gross_weight_grams"), "0.0001"),
        diameter_mm=_to_decimal(specs.get("diameter_mm"), "0.01"),
        mintage=_to_int(specs.get("mintage")),
        designer=str(specs.get("designer") or "").strip(),
        edge_type=str(specs.get("edge_type") or "").strip(),
        catalog_numbers={str(k): str(v) for k, v in catalog.items() if v not in (None, "")} if isinstance(catalog, dict) else {},
        population=_to_int(cached.get("population") if cached.get("population") is not None else specs.get("total_population")),
        population_higher=_to_int(cached.get("population_higher") if cached.get("population_higher") is not None else specs.get("population_higher")),
        official_images=list(cached.get("official_images") or specs.get("official_images") or []),
        set_name=str(specs.get("set_name") or "").strip(),
        card_number=str(specs.get("card_number") or "").strip(),
        market_value=mv,
        raw_payload=raw,
        checked_at=timezone.now(),
    )


class CertAuthorityRegistry:
    """Registry dispatching slab cert verification across all supported graders."""

    def __init__(self, adapters: list[CertAuthorityAdapter] | None = None) -> None:
        self._adapters: dict[str, CertAuthorityAdapter] = {}
        for adapter in adapters or _default_adapters():
            for code in adapter.service_codes:
                self._adapters[code.upper()] = adapter

    def get_adapter(self, grading_service: str) -> CertAuthorityAdapter | None:
        return self._adapters.get((grading_service or "").strip().upper())

    def registered_services(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters.keys()))

    def verify(
        self,
        grading_service: str,
        cert_number: str,
        *,
        workspace: Any = None,
        explicit_token: str | None = None,
        timeout: float = 6.0,
        claimed: dict[str, Any] | None = None,
        bypass_cache: bool = False,
        require_price: bool = False,
    ) -> CertVerificationResult:
        service = (grading_service or "").strip().upper()
        cert = (cert_number or "").strip()
        if not service or service == "NONE" or not is_valid_authority_cert(cert):
            return _unverified(service, cert)

        from apps.vision.cache import (
            lookup_cert_cache,
            lookup_public_cert_identity,
            store_cert_cache,
            store_cert_not_found,
        )

        if not bypass_cache:
            cached = (
                lookup_cert_cache(service, cert, workspace=workspace)
                if workspace is not None
                else lookup_public_cert_identity(service, cert)
            )
            if isinstance(cached, dict) and cached:
                cached_res = _result_from_cache(service, cert, cached)
                if not require_price or cached_res.market_value is not None or cached_res.status == CertVerificationStatus.NOT_FOUND:
                    return reconcile_claimed_vs_authority(claimed, cached_res)

        adapter = self.get_adapter(service)
        if adapter is None:
            return _unverified(service, cert)

        token, _tier = resolve_grader_token(service, workspace=workspace, explicit_token=explicit_token)
        result = adapter.verify(service, cert, token=token, timeout=timeout)

        if result.status == CertVerificationStatus.VERIFIED:
            store_cert_cache(
                service,
                cert,
                result.to_cache_payload(),
                source=result.source or service,
                workspace=workspace,
                public_identity=result.to_public_identity_dict(),
            )
        elif result.status == CertVerificationStatus.NOT_FOUND:
            store_cert_not_found(
                service,
                cert,
                source=result.source or service,
                verification_url=result.verification_url,
            )

        return reconcile_claimed_vs_authority(claimed, result)


_FALLBACK_GRADER_HOSTS: dict[str, frozenset[str]] = {
    "CACG": frozenset({"www.cacgrading.com", "api.cacgrading.com"}),
    "PMG": frozenset({"www.pmgnotes.com", "api.pmgnotes.com"}),
    "PCGS_BANKNOTE": frozenset({"www.pcgs.com", "api.pcgs.com"}),
    "ANACS": frozenset({"www.anacs.com"}),
    "ICG": frozenset({"www.icgcoin.com"}),
    "CGC": frozenset({"www.cgccards.com", "api.cgccards.com"}),
    "BGS": frozenset({"www.beckett.com"}),
    "SGC": frozenset({"www.gosgc.com"}),
    "TAG": frozenset({"my.taggrading.com", "api.taggrading.com"}),
}


def _default_adapters() -> list[CertAuthorityAdapter]:
    adapters: list[CertAuthorityAdapter] = [PCGSAdapter(), PSAAdapter(), NGCAdapter()]
    for code, hosts in _FALLBACK_GRADER_HOSTS.items():
        adapters.append(SanctionedFallbackAdapter(code, hosts))
    return adapters


DEFAULT_CERT_AUTHORITY_REGISTRY = CertAuthorityRegistry()
