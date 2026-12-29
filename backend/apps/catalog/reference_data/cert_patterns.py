from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Any

# Canonical 13-grader verification URLs (kept in sync with slab_and_barcode_rules.csv).
_DEFAULT_CERT_VERIFICATION_URLS: dict[str, str] = {
    "PCGS": "https://www.pcgs.com/cert/{cert}",
    "NGC": "https://www.ngccoin.com/certlookup/{cert}/",
    "PMG": "https://www.pmgnotes.com/certlookup/{cert}/",
    "PCGS_BANKNOTE": "https://www.pcgs.com/banknote/cert/{cert}",
    "CACG": "https://www.cacgrading.com/cert/{cert}",
    "CAC": "https://www.caccoin.com/verify-cert/?cert={cert}",
    "ANACS": "https://www.anacs.com/Verify/CertVerification.aspx?cert={cert}",
    "ICG": "https://www.icgcoin.com/verify-coin/?cert={cert}",
    "PSA": "https://www.psacard.com/cert/{cert}",
    "BGS": "https://www.beckett.com/grading/card-lookup?item_type=BGS&item_id={cert}",
    "CGC": "https://www.cgccards.com/certlookup/{cert}/",
    "SGC": "https://www.gosgc.com/cert-code-lookup?cert={cert}",
    "TAG": "https://my.taggrading.com/card/{cert}",
}

NUMERIC_6_CANDIDATES: tuple[str, ...] = ("ANACS", "ICG")
NUMERIC_AMBIGUOUS_CANDIDATES: tuple[str, ...] = (
    "PCGS",
    "PSA",
    "CACG",
    "ANACS",
    "ICG",
    "BGS",
    "CGC",
    "SGC",
)
HYPHENATED_CANDIDATES: tuple[str, ...] = ("NGC", "PMG")

_SLAB_RULES_CHUNK = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "reference"
    / "compiled"
    / "chunks"
    / "slab_and_barcode_rules.json"
)


@functools.lru_cache(maxsize=1)
def load_slab_and_barcode_rules() -> list[dict[str, Any]]:
    """Load canonical 13-grader rules from compiled slab_and_barcode_rules chunk."""
    rows = json.loads(_SLAB_RULES_CHUNK.read_text(encoding="utf-8"))
    return sorted(rows, key=lambda r: int(r.get("disambiguation_priority") or 999))


CERT_VERIFICATION_URLS: dict[str, str] = {
    **_DEFAULT_CERT_VERIFICATION_URLS,
    **{
        str(r["service_code"]): str(r["verify_url_template"])
        for r in load_slab_and_barcode_rules()
        if r.get("service_code") and r.get("verify_url_template")
    },
}

_NGC_OPAQUE_URL_RE = re.compile(
    r"^https?://(?:www\.)?ngccoin\.com/certlookup/(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{10,24}/?(?:[?#].*)?$",
    re.I,
)
_NGC_CODE128_20_RE = re.compile(r"^\d{20}$")
_NGC_CONTEXT_RE = re.compile(r"(?:\b[CL]?NGC\b|NGCCOIN|NUMISMATIC\s+GUARANTY)", re.I)

_URL_RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (
        str(r["service_code"]),
        re.compile(
            str(r["url_regex"]).replace(r"\d{7,8}", r"\d{6,8}")
            if str(r["service_code"]) in {"NGC", "PMG"}
            else str(r["url_regex"]),
            re.I,
        ),
    )
    for r in load_slab_and_barcode_rules()
    if r.get("service_code") and r.get("url_regex")
)


def build_cert_verification_url(grading_service: str, cert_number: str) -> str | None:
    """Return official third-party cert lookup URL deterministically without API calls."""
    from config.safe_http import encode_cert_number

    srv = (grading_service or "").strip().upper()
    cert = (cert_number or "").strip()
    if not cert or srv not in CERT_VERIFICATION_URLS:
        return None
    try:
        safe_cert = encode_cert_number(cert)
    except ValueError:
        return None
    return CERT_VERIFICATION_URLS[srv].format(cert=safe_cert)


def _disambiguate_from_context(
    candidates: tuple[str, ...],
    context_hint: str,
) -> str | None:
    hint = (context_hint or "").strip().upper()
    if not hint:
        return None
    if candidates == HYPHENATED_CANDIDATES:
        if any(k in hint for k in ("PMG", "BANKNOTE", "PAPER", "CURRENCY", "NOTE")):
            return "PMG"
        if any(k in hint for k in ("NGC", "COIN")):
            return "NGC"
        return None
    for svc in candidates:
        if re.search(rf"\b{re.escape(svc)}\b", hint):
            return svc
    return None


def parse_slab_barcode(raw_code: str, *, context_hint: str = "") -> dict[str, Any] | None:
    """
    Parse a scanned 1D/2D barcode, DataMatrix, or verification URL from a grading slab.

    Returns ambiguity-honest results:
    - Exact service when URL, PCGS composite slash format, or TAG alphanumeric matches.
    - ``grading_service=None`` + ``candidate_services`` when numeric/hyphenated format is
      ambiguous without ``context_hint`` (never blindly defaults to PSA or NGC).
    """
    cleaned = (raw_code or "").strip()
    if not cleaned:
        return None

    # 1. Exact verification URLs across all 13 services.
    for service, pattern in _URL_RULES:
        match = pattern.search(cleaned)
        if match:
            cert = match.group(1)
            return {
                "grading_service": service,
                "cert_number": cert,
                "barcode_format": "URL",
                "candidate_services": [service],
                "verification_url": build_cert_verification_url(service, cert) or "",
            }

    # 1b. NGC Gen 6+ reverse opaque alphanumeric QR URL.
    if _NGC_OPAQUE_URL_RE.fullmatch(cleaned):
        return {
            "grading_service": "NGC",
            "cert_number": "",
            "barcode_format": "URL_OPAQUE",
            "candidate_services": ["NGC"],
            "verification_url": cleaned,
        }

    # 1c. NGC 20-digit Code 128 barcode (only when NGC context is present).
    if _NGC_CODE128_20_RE.fullmatch(cleaned) and _NGC_CONTEXT_RE.search(context_hint or ""):
        invoice = cleaned[10:17].lstrip("0")
        line = cleaned[17:20]
        if len(invoice) >= 6 and int(line) > 0:
            cert = f"{invoice}-{line}"
            return {
                "grading_service": "NGC",
                "cert_number": cert,
                "barcode_format": "NGC_CODE128",
                "candidate_services": ["NGC"],
                "verification_url": build_cert_verification_url("NGC", cert) or "",
            }

    # 2. PCGS composite slab format: <spec>.<grade>/<cert> (e.g. 7226.64/12345678).
    m_pcgs = re.search(r"\b\d{3,7}\.\d{1,2}/(\d{7,9})\b", cleaned)
    if m_pcgs:
        cert = m_pcgs.group(1)
        return {
            "grading_service": "PCGS",
            "cert_number": cert,
            "barcode_format": "PCGS_COMPOSITE",
            "candidate_services": ["PCGS"],
            "verification_url": build_cert_verification_url("PCGS", cert) or "",
        }

    # 3. Literal hyphenated NGC / PMG format (e.g. 1234567-001 or 317860-048).
    m_hyphen = re.search(r"\b(\d{6,8}-\d{3})\b", cleaned)
    if m_hyphen:
        cert = m_hyphen.group(1)
        resolved = _disambiguate_from_context(HYPHENATED_CANDIDATES, context_hint)
        return {
            "grading_service": resolved,
            "cert_number": cert,
            "barcode_format": "HYPHENATED_NGC_PMG",
            "candidate_services": [resolved] if resolved else list(HYPHENATED_CANDIDATES),
            "verification_url": build_cert_verification_url(resolved, cert) or "" if resolved else "",
        }

    # 4. TAG alphanumeric format (7-10 chars containing at least one ASCII letter).
    if re.fullmatch(r"(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{7,10}", cleaned):
        cert = cleaned.upper()
        return {
            "grading_service": "TAG",
            "cert_number": cert,
            "barcode_format": "TAG_ALNUM",
            "candidate_services": ["TAG"],
            "verification_url": build_cert_verification_url("TAG", cert) or "",
        }

    # 5. Plain 6-digit numeric cert (ANACS Soapbox / ICG).
    m_six = re.fullmatch(r"\d{6}", cleaned)
    if m_six:
        cert = m_six.group(0)
        resolved = _disambiguate_from_context(NUMERIC_6_CANDIDATES, context_hint)
        return {
            "grading_service": resolved,
            "cert_number": cert,
            "barcode_format": "NUMERIC_6",
            "candidate_services": [resolved] if resolved else list(NUMERIC_6_CANDIDATES),
            "verification_url": build_cert_verification_url(resolved, cert) or "" if resolved else "",
        }

    # 6. Plain 7-10 digit numeric barcode (ambiguous across coin & card graders).
    m_num = re.search(r"\b(\d{7,10})\b", cleaned)
    if m_num:
        cert = m_num.group(1)
        resolved = _disambiguate_from_context(NUMERIC_AMBIGUOUS_CANDIDATES, context_hint)
        return {
            "grading_service": resolved,
            "cert_number": cert,
            "barcode_format": "NUMERIC_AMBIGUOUS",
            "candidate_services": [resolved] if resolved else list(NUMERIC_AMBIGUOUS_CANDIDATES),
            "verification_url": build_cert_verification_url(resolved, cert) or "" if resolved else "",
        }

    return None
