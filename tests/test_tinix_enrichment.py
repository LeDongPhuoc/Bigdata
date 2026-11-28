"""Semantic regressions for source-evidenced multi-industry enrichment."""

import unittest
from decimal import Decimal

from pipelines.tinix.enrichment_rules import (
    extract_skills,
    resolve_industries,
    resolve_job_type,
    resolve_locations,
    resolve_salary,
)


class EnrichmentTests(unittest.TestCase):
    def test_address_with_city_prefix(self):
        result = resolve_locations("Số 8 đường A, Thành phố Hà Nội, Việt Nam")
        self.assertEqual(result["labels"], ["Hà Nội"])
        self.assertEqual(result["status"], "resolved_explicit")

    def test_street_name_is_not_province(self):
        self.assertEqual(resolve_locations("12 đường Hà Nội, Phường 1")["labels"], [])
        self.assertEqual(resolve_locations("159 Điện Biên Phủ, TP.HCM")["labels"], ["Hồ Chí Minh"])
        self.assertEqual(resolve_locations("94 Nguỵ Như Kon Tum, Hà Nội")["labels"], ["Hà Nội"])
        self.assertEqual(resolve_locations("47 Điện Biên Phủ")["labels"], [])

    def test_semicolon_and_pipe_preserve_commas(self):
        result = resolve_locations("Số 1, TP HCM | Số 2, Hà Nội; Đà Nẵng")
        self.assertEqual(len(result["labels"]), 3)
        self.assertEqual(result["segments"][0], "Số 1, TP HCM")
        self.assertNotIn("|", result["display"])

    def test_ambiguous_places_not_silently_selected(self):
        self.assertEqual(resolve_locations("Hà Nội và Hồ Chí Minh")["status"], "ambiguous")
        self.assertEqual(resolve_locations("Hà Nội và Hồ Chí Minh")["labels"], [])

    def test_address_without_province_stays_unresolved(self):
        self.assertEqual(resolve_locations("15 Lê Thánh Tôn, Quận 1")["labels"], [])
        self.assertEqual(resolve_locations(None)["status"], "missing")

    def test_multi_industry_and_unknown_token(self):
        self.assertEqual(resolve_industries("Kế toán / Kiểm toán")["ids"], ["accounting"])
        result = resolve_industries("Giáo dục - Đào tạo / Biên phiên dịch")
        self.assertEqual(result["ids"], ["education", "translation"])
        self.assertEqual(resolve_industries("Marketing / abcxyz")["status"], "partial")

    def test_explicit_month_not_inferred(self):
        result = resolve_salary("10000000 - 15000000 VND MONTH")
        self.assertEqual(result["min_million_vnd"], Decimal(10))
        self.assertEqual(result["pay_period"], "month")
        self.assertIsNone(resolve_salary("10 - 15 triệu")["pay_period"])
        self.assertEqual(resolve_salary("0 - 15 triệu")["status"], "nonpositive_bound")

    def test_usd_preserved(self):
        result = resolve_salary("1,000 - 1,500 USD MONTH")
        self.assertEqual(result["min_original"], Decimal(1000))
        self.assertIsNone(result["min_vnd"])

    def test_contract_not_work_mode(self):
        result = resolve_job_type("Toàn thời gian, Remote")
        self.assertEqual(result["contract_types"], ["full_time"])
        self.assertEqual(result["work_modes"], ["remote"])
        self.assertEqual(resolve_job_type("Toàn thời gian")["work_modes"], [])

    def test_skill_boundaries_negation_and_evidence(self):
        result = extract_skills(
            "JavaScript, MySQL. Không yêu cầu Python. Cần Excel và ReactJS.", None
        )
        ids = {r["skill_id"] for r in result}
        self.assertNotIn("java", ids)
        self.assertNotIn("sql", ids)
        self.assertIn("javascript", ids)
        python = next(r for r in result if r["skill_id"] == "python")
        self.assertEqual(python["polarity"], "negated")
        self.assertEqual(python["alias"], "Python")
        self.assertEqual(extract_skills("Không có thuật ngữ phù hợp", ""), [])


if __name__ == "__main__":
    unittest.main()
