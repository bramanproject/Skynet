import unittest
import xml.etree.ElementTree as ET

from eis_soap import (EIS_NS, SOAP_NS, RegionQuery, build_region_request,
                      extract_archive_url)


class EISSoapTests(unittest.TestCase):
    def test_builds_expected_request_shape_and_escapes_token(self):
        query = RegionQuery("77", "PRIZ", "epNotificationEF2020", "2026-12-16")
        xml = build_region_request("token<&>", query, request_id="fixed-id",
                                   created_at="2026-12-17T10:00:00+00:00")
        root = ET.fromstring(xml)
        token = next(el for el in root.iter() if el.tag == "individualPerson_token")
        self.assertEqual(token.text, "token<&>")
        operation = next(el for el in root.iter()
                         if el.tag == f"{{{EIS_NS}}}getDocsByOrgRegionRequest")
        self.assertIsNotNone(operation)
        names = [el.tag.rsplit("}", 1)[-1] for el in operation.iter()]
        self.assertLess(names.index("orgRegion"), names.index("subsystemType"))
        self.assertLess(names.index("subsystemType"), names.index("documentType44"))
        self.assertEqual(root.tag, f"{{{SOAP_NS}}}Envelope")

    def test_rejects_bad_query_and_missing_token(self):
        with self.assertRaises(ValueError):
            build_region_request("", RegionQuery("77", "PRIZ", "doc", "2026-12-16"))
        with self.assertRaises(ValueError):
            build_region_request("x", RegionQuery("7", "PRIZ", "doc", "2026-12-16"))
        with self.assertRaises(ValueError):
            build_region_request("x", RegionQuery("77", "PRIZ", "doc", "not-a-date"))

    def test_extracts_archive_url_without_namespace_assumptions(self):
        payload = b'''<s:Envelope xmlns:s="urn:soap" xmlns:x="urn:eis"><s:Body>
        <x:getDocsByOrgRegionResponse><x:dataInfo><x:archiveUrl>https://example.test/a.zip</x:archiveUrl>
        </x:dataInfo></x:getDocsByOrgRegionResponse></s:Body></s:Envelope>'''
        self.assertEqual(extract_archive_url(payload), "https://example.test/a.zip")

    def test_reports_soap_fault_and_missing_url(self):
        with self.assertRaisesRegex(ValueError, "SOAP Fault"):
            extract_archive_url(b'<Envelope><Body><Fault><faultstring>bad token</faultstring></Fault></Body></Envelope>')
        with self.assertRaisesRegex(ValueError, "archiveUrl"):
            extract_archive_url(b'<Envelope><Body><Response /></Body></Envelope>')


if __name__ == "__main__":
    unittest.main()
