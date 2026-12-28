from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

CERT_VERIFICATION_URLS: dict[str, str] = {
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
    "GENERIC": "https://www.google.com/search?q={service}+cert+{cert}",
}

HYPHENATED_CANDIDATES = ("NGC", "PMG")
NUMERIC_6_CANDIDATES = ("ANACS", "ICG")
NUMERIC_AMBIGUOUS_CANDIDATES = (
    "PCGS",
    "PSA",
    "CACG",
    "ANACS",
    "ICG",
    "BGS",
    "CGC",
    "SGC",
)

URL_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("PCGS_BANKNOTE", re.compile(r"pcgs\.com/banknote/cert/([A-Za-z0-9-]+)", re.I)),
    ("PCGS", re.compile(r"pcgs\.com/cert/(\d{7,9})", re.I)),
    ("NGC", re.compile(r"ngccoin\.com/certlookup/(\d{7,8}(?:-\d{3})?)", re.I)),
    ("PMG", re.compile(r"pmgnotes\.com/certlookup/(\d{7,8}(?:-\d{3})?)", re.I)),
    ("CACG", re.compile(r"cacgrading\.com/cert/(\d{7,10})", re.I)),
    ("CAC", re.compile(r"caccoin\.com/verify-cert/\?cert=(\d{7,10})", re.I)),
    ("ANACS", re.compile(r"anacs\.com/Verify/CertVerification\.aspx\?cert=(\d{6,8})", re.I)),
    ("ICG", re.compile(r"icgcoin\.com/verify-coin/\?cert=(\d{6,10})", re.I)),
    ("PSA", re.compile(r"psacard\.com/cert/(\d{7,10})", re.I)),
    ("BGS", re.compile(r"beckett\.com/grading/card-lookup\?[^#]*item_id=(\d{7,10})", re.I)),
    ("CGC", re.compile(r"cgccards\.com/certlookup/(\d{7,10})", re.I)),
    ("SGC", re.compile(r"gosgc\.com/cert-code-lookup\?cert=(\d{7,10})", re.I)),
    ("TAG", re.compile(r"taggrading\.com/card/([A-Za-z0-9]{4,10})", re.I)),
)

_PCGS_COMPOSITE_RE = re.compile(r"^(\d{3,8})\.(\d{1,2})/(\d{7,9})$")
_HYPHEN_RE = re.compile(r"\b(\d{7,8}-\d{3})\b")
_TAG_ALNUM_RE = re.compile(r"^(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{7,10}$")
_NUMERIC_6_RE = re.compile(r"^\d{6}$")
_NUMERIC_AMBIG_RE = re.compile(r"\b(\d{7,10})\b")


def build_cert_verification_url(service: str, cert_number: str) -> str:
    svc = (service or "").strip().upper()
    cert = re.sub(r"[^A-Za-z0-9-]", "", (cert_number or "").strip())
    if not cert:
        return ""
    tmpl = CERT_VERIFICATION_URLS.get(svc, CERT_VERIFICATION_URLS["GENERIC"])
    return tmpl.format(
        cert=quote(cert, safe=""),
        service=quote(svc or "collectible", safe=""),
    )


def _disambiguate(candidates: tuple[str, ...], context_hint: str) -> str | None:
    hint = (context_hint or "").strip().upper()
    if not hint:
        return None
    if candidates is HYPHENATED_CANDIDATES:
        if re.search(r"(PMG|BANKNOTE|PAPER|CURRENCY|NOTE)", hint):
            return "PMG"
        if re.search(r"(NGC|COIN)", hint):
            return "NGC"
        return None
    for svc in candidates:
        if re.search(rf"\b{svc}\b", hint):
            return svc
    return None


def parse_slab_barcode(raw_code: str, context_hint: str = "") -> dict[str, Any] | None:
    clean = (raw_code or "").strip()
    if not clean:
        return None

    for service, pattern in URL_RULES:
        match = pattern.search(clean)
        if match:
            cert = match.group(1)
            return {
                "grading_service": service,
                "cert_number": cert,
                "barcode_format": "URL",
                "candidate_services": [service],
                "verification_url": build_cert_verification_url(service, cert),
            }

    pcgs_match = _PCGS_COMPOSITE_RE.match(clean)
    if pcgs_match:
        cert = pcgs_match.group(3)
        return {
            "grading_service": "PCGS",
            "cert_number": cert,
            "barcode_format": "PCGS_COMPOSITE",
            "candidate_services": ["PCGS"],
            "verification_url": build_cert_verification_url("PCGS", cert),
            "grade": pcgs_match.group(2),
        }

    hyphen_match = _HYPHEN_RE.search(clean)
    if hyphen_match:
        cert = hyphen_match.group(1)
        resolved = _disambiguate(HYPHENATED_CANDIDATES, context_hint)
        return {
            "grading_service": resolved,
            "cert_number": cert,
            "barcode_format": "HYPHENATED_NGC_PMG",
            "candidate_services": [resolved] if resolved else list(HYPHENATED_CANDIDATES),
            "verification_url": build_cert_verification_url(resolved, cert) if resolved else "",
        }

    if _TAG_ALNUM_RE.match(clean):
        cert = clean.upper()
        return {
            "grading_service": "TAG",
            "cert_number": cert,
            "barcode_format": "TAG_ALNUM",
            "candidate_services": ["TAG"],
            "verification_url": build_cert_verification_url("TAG", cert),
        }

    if _NUMERIC_6_RE.match(clean):
        resolved = _disambiguate(NUMERIC_6_CANDIDATES, context_hint)
        return {
            "grading_service": resolved,
            "cert_number": clean,
            "barcode_format": "NUMERIC_6",
            "candidate_services": [resolved] if resolved else list(NUMERIC_6_CANDIDATES),
            "verification_url": build_cert_verification_url(resolved, clean) if resolved else "",
        }

    num_match = _NUMERIC_AMBIG_RE.search(clean)
    if num_match:
        cert = num_match.group(1)
        resolved = _disambiguate(NUMERIC_AMBIGUOUS_CANDIDATES, context_hint)
        return {
            "grading_service": resolved,
            "cert_number": cert,
            "barcode_format": "NUMERIC_AMBIGUOUS",
            "candidate_services": [resolved] if resolved else list(NUMERIC_AMBIGUOUS_CANDIDATES),
            "verification_url": build_cert_verification_url(resolved, cert) if resolved else "",
        }

    return None
