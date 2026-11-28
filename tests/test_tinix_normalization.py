"""Boundary checks for financial/semantic normalization, no database writes."""

import unittest
from decimal import Decimal

from pipelines.tinix.rules import clean, experience, industries, job_type, locations, salary


class TinixRulesTests(unittest.TestCase):
    def test_unicode(self):
        self.assertEqual(clean("  Ha\u0300  Nội  "), "Hà Nội")

    def test_vnd_thousands(self):
        value = salary("10.000.000 - 15.000.000 VNĐ")
        self.assertEqual(value["min_vnd"], Decimal(10000000))
        self.assertIsNone(value["pay_period"])

    def test_million_decimal_and_month(self):
        value = salary("10,5 - 15 triệu/tháng")
        self.assertEqual(value["min_million_vnd"], Decimal("10.5"))
        self.assertEqual(value["pay_period"], "month")

    def test_usd_never_assumes_fx(self):
        value = salary("1,000 - 1,500 USD/tháng (Gross)")
        self.assertEqual(value["max_original"], Decimal(1500))
        self.assertIsNone(value["max_vnd"])
        self.assertEqual(value["gross_net"], "gross")
        self.assertEqual(value["fx_status"], "pending_rate_confirmation")

    def test_negotiable_and_missing(self):
        self.assertEqual(salary("Thỏa thuận")["status"], "negotiable_or_unspecified")
        self.assertIsNone(salary(None)["min_vnd"])

    def test_reversed_and_zero(self):
        self.assertEqual(salary("20 - 10 triệu")["status"], "reversed_bounds")
        self.assertEqual(salary("0 - 10 triệu")["status"], "nonpositive_bound")

    def test_period_not_month_by_default(self):
        self.assertEqual(salary("100 USD/giờ")["pay_period"], "hour")
        self.assertIsNone(salary("1000 USD")["pay_period"])

    def test_currency_not_assumed(self):
        self.assertEqual(salary("1000 - 2000")["status"], "unknown_currency")

    def test_exclusive_bound(self):
        value = salary("Trên 20 triệu")
        self.assertEqual(value["min_million_vnd"], Decimal(20))
        self.assertFalse(value["lower_inclusive"])
        self.assertIsNone(value["max_vnd"])

    def test_semicolon_not_comma(self):
        result = locations("Hà Nội; Hồ Chí Minh; Hà Nội")
        self.assertEqual(len(result["ids"]), 2)
        self.assertEqual(result["display"], "Hà Nội; Hồ Chí Minh")
        address = locations("Quận 1, Hồ Chí Minh")
        self.assertEqual(len(address["segments"]), 1)
        self.assertEqual(address["ids"], [])

    def test_unknown_is_not_no_experience(self):
        self.assertIsNone(experience("Không")["min_years"])
        self.assertEqual(experience("Không yêu cầu kinh nghiệm")["min_years"], 0)

    def test_aliases_deduplicate_without_address_split(self):
        value = locations("HCM; Hồ Chí Minh; Hà Nội")
        self.assertEqual(value["display"], "Hồ Chí Minh; Hà Nội")
        self.assertEqual(locations(" ; ; ")["status"], "missing")

    def test_experience_open_bound_and_reversed(self):
        self.assertFalse(experience("Dưới 1 năm")["upper_inclusive"])
        self.assertEqual(experience("5 - 2 năm")["status"], "unresolved")

    def test_full_time_does_not_infer_onsite(self):
        self.assertIsNone(job_type("Toàn thời gian")["work_mode"])
        self.assertIsNone(job_type("Remote")["contract_type"])

    def test_accounting_label_and_multiindustry(self):
        self.assertEqual(industries("Kế toán / Kiểm toán")["ids"], ["accounting"])
        self.assertEqual(
            industries("Tư vấn/ Chăm sóc khách hàng")["ids"], ["consulting", "customer_service"]
        )
        self.assertEqual(industries("Ngành chưa có dictionary")["status"], "unresolved")


if __name__ == "__main__":
    unittest.main()
