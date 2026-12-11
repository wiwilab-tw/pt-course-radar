from __future__ import annotations

import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scraper.sources.community import _find_first_url, _parse_issue_form_fields
from scraper.taxonomy import (
    classify_course,
    extract_credits,
    extract_eligibility,
    extract_location_tags,
    normalize_price,
    parse_date_range,
)

ROOT = Path(__file__).resolve().parent.parent


class TestPTTaxonomy(unittest.TestCase):
    def test_date_parsing_roc_and_ad(self) -> None:
        self.assertEqual(parse_date_range("2027年1月17~18日，上午9:00"), ("2027-01-17", "2027-01-18"))
        self.assertEqual(parse_date_range("116.01.16_物理治療師骨科術後"), ("2027-01-16", "2027-01-16"))
        self.assertEqual(parse_date_range("2027-01-01 ~ 2027-01-31"), ("2027-01-01", "2027-01-31"))
        self.assertEqual(parse_date_range("2026/11/04 (三) ~ 12/30 (三)"), ("2026-11-04", "2026-12-30"))
        self.assertEqual(parse_date_range("116/2/20"), ("2027-02-20", "2027-02-20"))
        self.assertEqual(parse_date_range("【2027.07.17-20】ScarWork Level 1+2"), ("2027-07-17", "2027-07-20"))
        self.assertEqual(parse_date_range("DNS Strength Training-1 _2027.10.5-7"), ("2027-10-05", "2027-10-07"))

    def test_doctor_only_no_false_positive_for_pt(self) -> None:
        doc_only = extract_eligibility("DGSA板機點乾針課程(限醫師，2026.12.12)")
        self.assertTrue(doc_only.doctor_only)

        needle_knife = extract_eligibility("小針刀療法-腰椎 【台北場】")
        self.assertTrue(needle_knife.doctor_only)

        co_taught = extract_eligibility(
            "物理治療師於骨科術後專業增能課程",
            "本課程由骨科楊醫師與物理治療師主講，對象：限物理治療師、醫師參加",
        )
        self.assertFalse(co_taught.doctor_only)

        student = extract_eligibility("肌能系貼紮學生專案（物理治療系學生優惠）")
        self.assertTrue(student.student_ok)
        self.assertFalse(student.doctor_only)

    def test_price_member_free_vs_public_free(self) -> None:
        p_min, mem_free, is_free = normalize_price("本會會員 0 元／其他身分 300 元")
        self.assertEqual(p_min, 300)
        self.assertTrue(mem_free)
        self.assertFalse(is_free)

        p_min2, mem_free2, is_free2 = normalize_price("免費報名參加")
        self.assertEqual(p_min2, 0)
        self.assertTrue(is_free2)

        p_min3, mem_free3, is_free3 = normalize_price("本會會員全額補助／其他身分 NT$ 2,000")
        self.assertEqual(p_min3, 2000)
        self.assertTrue(mem_free3)
        self.assertFalse(is_free3)

    def test_credits_mandatory_and_online_ce(self) -> None:
        c = extract_credits(
            "116年1月_Clean Hands, Safe Rehab：復健物理治療場域手部衛生新視角(網路繼續教育)",
            "1點（專業品質包括感染管制議題） l 長照人員 繼續教育積分1點（專業品質包括感染管制議題）",
            location_tags=["online"],
        )
        self.assertTrue(c.has_pt_credit)
        self.assertTrue(c.has_mandatory_category)
        self.assertTrue(c.has_ltc_credit)
        self.assertEqual(c.ltc_points, 1.0)
        self.assertTrue(c.is_online_ce)

        c2 = extract_credits(
            "(PT11602) 外髖部與轉子疼痛之動作解決策略",
            "專業16.8點(申請中)",
            location_tags=["taipei"],
        )
        self.assertEqual(c2.pt_pro, 16.8)
        self.assertEqual(c2.pt_total, 16.8)
        self.assertTrue(c2.has_pt_credit)
        self.assertFalse(c2.is_online_ce)

        # International Level 1+2 courses must NOT falsely match 長照 Level I/II/III
        c3 = extract_credits("【2027.07.17-20】ScarWork Level 1+2 (疤痕手療學)", "", "")
        self.assertFalse(c3.has_ltc_credit)

    def test_location_and_classification(self) -> None:
        self.assertIn("online", extract_location_tags("網路繼續教育（線上）"))
        self.assertIn("taipei", extract_location_tags("陽明大學生醫工程館六樓教室，台北市北投區"))
        self.assertIn("taipei", extract_location_tags("某活動中心教室", "PNF 基礎本體感覺誘發【台北場】"))
        doms, mets = classify_course("肌能系貼紮技術 運動傷害肌肉骨骼專題班")
        self.assertIn("sports", doms)
        self.assertIn("taping", mets)

    def test_community_issue_form_parser(self) -> None:
        sample = (
            "### 投稿類型\n\n投稿單堂課程\n\n"
            "### 課程網址或報名表單連結\n\nhttps://forms.gle/1QD6UCfPK9DmFknN9\n\n"
            "### 課程名稱\n\n_No response_\n\n"
            "### 開課單位或講師\n\n癒健物理治療所\n"
        )
        parsed = _parse_issue_form_fields(sample)
        self.assertEqual(parsed["投稿類型"], "投稿單堂課程")
        self.assertNotIn("課程名稱", parsed)
        self.assertEqual(_find_first_url(parsed["課程網址或報名表單連結"]), "https://forms.gle/1QD6UCfPK9DmFknN9")


class TestBuiltSiteOutputs(unittest.TestCase):
    def test_courses_json_and_artifacts_exist_and_clean(self) -> None:
        courses_path = ROOT / "site" / "data" / "courses.json"
        health_path = ROOT / "site" / "data" / "health.json"
        feed_path = ROOT / "site" / "feed.xml"
        index_path = ROOT / "site" / "index.html"
        share_dir = ROOT / "site" / "i"

        self.assertTrue(courses_path.exists())
        self.assertTrue(health_path.exists())
        self.assertTrue(feed_path.exists())
        self.assertTrue(index_path.exists())
        self.assertTrue(share_dir.is_dir())

        data = json.loads(courses_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(data["stats"]["sources_count"], 38)
        self.assertGreaterEqual(data["stats"]["total_courses"], 320)

        source_ids = {s["id"] for s in data["sources"]}
        for required_sid in (
            "lta_empower", "tlpta", "newtaipeipt", "kaohsiungpt", "yilanpt", "hualienpt", "taspt",
            "fm_taiwan", "hong_heart", "cmtat", "balanspine", "movement_pilates", "smartcare_pilates", "tmed", "community",
        ):
            self.assertIn(required_sid, source_ids)
        lta_2027 = [it for it in data["items"] if it["source_id"] == "lta_empower" and it.get("event_date", "") >= "2027-01-01"]
        self.assertGreaterEqual(len(lta_2027), 12)

        # Every source must have a localized icon file on disk
        for src in data["sources"]:
            self.assertTrue(src.get("icon"), f"Missing icon path for {src['id']}")
            self.assertTrue((ROOT / "site" / src["icon"]).exists(), f"Missing icon file {src['icon']}")

        # Regression checks for known bugs
        for it in data["items"]:
            # 1. TPTA titles must NOT be generic section heading
            self.assertNotEqual(it["title"], "課程教育 / 主辦課程")
            self.assertNotEqual(it["title"], "最新訊息 / 訊息轉知")
            # 2. HNL cart NT$ 0 must not leak as course fee
            if it["source_id"] == "hnl":
                self.assertNotEqual(it["price_raw"], "NT$ 0")
            # 3. LTA source must not pull public consumer fitness group classes
            if it["source_id"] == "lta_empower":
                self.assertNotIn("GYROKINESIS", it["title"].upper())
            # 4. Every item has a matching static share page
            self.assertTrue((share_dir / f"{it['id']}.html").exists(), f"Missing share page for {it['id']}")

        # RSS must be well-formed XML
        tree = ET.parse(feed_path)
        self.assertEqual(tree.getroot().tag, "rss")

        # index.html must contain injected JSON-LD
        index_html = index_path.read_text(encoding="utf-8")
        self.assertIn("application/ld+json", index_html)
        self.assertIn("近期物理治療繼續教育課程與工作坊", index_html)


if __name__ == "__main__":
    unittest.main()
