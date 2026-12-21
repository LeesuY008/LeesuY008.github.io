import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from crop_lib import adm_region, dong_base, haversine_km, locate, ring_centroid  # noqa: E402

GEO = {
    "sgg": {"서울 서초구": [37.47, 127.03], "경기 수원시": [37.28, 127.01], "세종": [36.56, 127.26]},
    "dong": {"서울 서초구": {"양재동": [37.47, 127.04], "신원동": [37.45, 127.06]},
             "경기 수원시": {"세류동": [37.26, 127.02]},
             "세종": {"조치원읍": [36.60, 127.30]}},
}


class T(unittest.TestCase):
    def test_adm_region_cuts_general_gu(self):
        self.assertEqual(adm_region("경기도", "수원시권선구"), ("경기", "수원시"))
        self.assertEqual(adm_region("서울특별시", "서초구"), ("서울", "서초구"))
        self.assertEqual(adm_region("세종특별자치시", "세종시"), ("세종", ""))
        self.assertEqual(adm_region("전남광주통합특별시", "광산구"), ("광주", "광산구"))
        self.assertEqual(adm_region("전남광주통합특별시", "나주시"), ("전남", "나주시"))
        self.assertEqual(adm_region("대구광역시", "군위군"), ("대구", "군위군"))

    def test_dong_base_drops_numbers(self):
        self.assertEqual(dong_base("양재1동"), "양재동")
        self.assertEqual(dong_base("종로1.2.3.4가동"), "종로동")
        self.assertEqual(dong_base("조치원읍"), "조치원읍")
        self.assertEqual(dong_base("신원동"), "신원동")

    def test_ring_centroid_square(self):
        lat, lng = ring_centroid([[127.0, 37.0], [127.2, 37.0], [127.2, 37.2], [127.0, 37.2], [127.0, 37.0]])[:2]
        self.assertAlmostEqual(lat, 37.1, places=6)
        self.assertAlmostEqual(lng, 127.1, places=6)

    def test_haversine(self):
        self.assertAlmostEqual(haversine_km(37.5665, 126.9780, 35.1796, 129.0756), 325, delta=3)

    def test_locate_by_dong_in_text_and_parens(self):
        self.assertEqual(locate("서울특별시 서초구 양재동 372번지", GEO), (37.47, 127.04, "dong"))
        self.assertEqual(locate("서울특별시 서초구 청계산로 195 (신원동,신원동 270-10)", GEO), (37.45, 127.06, "dong"))
        self.assertEqual(locate("경기도 수원시 권선구 세류1동 12", GEO), (37.26, 127.02, "dong"))
        self.assertEqual(locate("세종특별자치시 조치원읍 새내로 1", GEO), (36.60, 127.30, "dong"))

    def test_locate_falls_back_to_sgg_then_none(self):
        self.assertEqual(locate("서울특별시 서초구 반포대로 1", GEO), (37.47, 127.03, "sgg"))
        self.assertIsNone(locate("부산광역시 해운대구 어딘가 1", GEO))
        self.assertIsNone(locate("", GEO))


if __name__ == "__main__":
    unittest.main()
