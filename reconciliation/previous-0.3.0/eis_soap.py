"""Offline helpers for the EIS getDocsIP SOAP integration.

This module deliberately does not send network requests. The request builder is
based on the publicly documented getDocsByOrgRegionRequest shape; validate it
against the current official XSD and TEST endpoint before production use.
"""
from __future__ import annotations

import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
EIS_NS = "http://zakupki.gov.ru/fz44/get-docs-ip/ws"
DEFAULT_ENDPOINT = "https://int.zakupki.gov.ru/eis-integration/services/getDocsIP"
TOKEN_HEADER = "individualPerson_token"

ET.register_namespace("soapenv", SOAP_NS)
ET.register_namespace("ws", EIS_NS)


@dataclass(frozen=True)
class RegionQuery:
    region: str
    subsystem_type: str
    document_type: str
    exact_date: str
    mode: str = "TEST"

    def validate(self) -> None:
        if not self.region.isdigit() or len(self.region) not in (2, 3):
            raise ValueError("region must be a 2- or 3-digit KLADR region code")
        if not self.subsystem_type.strip():
            raise ValueError("subsystem_type is required")
        if not self.document_type.strip():
            raise ValueError("document_type is required")
        datetime.strptime(self.exact_date, "%Y-%m-%d")
        if self.mode not in {"TEST", "PROD"}:
            raise ValueError("mode must be TEST or PROD")


def build_region_request(token: str, query: RegionQuery, *, request_id: Optional[str] = None,
                         created_at: Optional[str] = None) -> bytes:
    """Build SOAP XML. Never prints or persists the supplied token."""
    if not token or not token.strip():
        raise ValueError("EIS token is required")
    query.validate()
    request_id = request_id or str(uuid.uuid4())
    created_at = created_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    envelope = ET.Element(f"{{{SOAP_NS}}}Envelope")
    header = ET.SubElement(envelope, f"{{{SOAP_NS}}}Header")
    ET.SubElement(header, TOKEN_HEADER).text = token.strip()
    body = ET.SubElement(envelope, f"{{{SOAP_NS}}}Body")
    operation = ET.SubElement(body, f"{{{EIS_NS}}}getDocsByOrgRegionRequest")
    index = ET.SubElement(operation, "index")
    ET.SubElement(index, "id").text = request_id
    ET.SubElement(index, "createDateTime").text = created_at
    ET.SubElement(index, "mode").text = query.mode
    selection = ET.SubElement(operation, "selectionParams")
    ET.SubElement(selection, "orgRegion").text = query.region
    ET.SubElement(selection, "subsystemType").text = query.subsystem_type
    ET.SubElement(selection, "documentType44").text = query.document_type
    period = ET.SubElement(selection, "periodInfo")
    ET.SubElement(period, "exactDate").text = query.exact_date
    return ET.tostring(envelope, encoding="utf-8", xml_declaration=True)


def extract_archive_url(response_xml: bytes | str) -> str:
    """Extract archiveUrl namespace-independently; reject SOAP faults/empty data."""
    try:
        root = ET.fromstring(response_xml)
    except ET.ParseError as exc:
        raise ValueError("EIS response is not valid XML") from exc

    faults = [el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "Fault"]
    if faults:
        fault_text = " ".join((node.text or "").strip() for node in faults[0].iter() if node.text)
        raise ValueError("EIS SOAP Fault: " + (fault_text or "unspecified fault"))

    urls = [el.text.strip() for el in root.iter()
            if el.tag.rsplit("}", 1)[-1] == "archiveUrl" and el.text and el.text.strip()]
    if len(urls) != 1:
        raise ValueError(f"Expected exactly one archiveUrl, got {len(urls)}")
    return urls[0]
