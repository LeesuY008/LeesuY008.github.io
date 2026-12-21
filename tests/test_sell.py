import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from crop_lib import market_place, parse_auctions, parse_markets, parse_nh  # noqa: E402

GEO = {
    "sgg": {"서울 송파구": [37.50, 127.11], "서울 강서구": [37.56, 126.82], "경기 수원시": [37.28, 127.01],
            "경남 창원시": [35.23, 128.64], "대구 북구": [35.90, 128.58], "충남 공주시": [36.45, 127.12]},
    "sido": {"서울": [37.55, 126.99], "대구": [35.87, 128.60], "울산": [35.55, 129.24]},
    "dong": {"서울 송파구": {"가락동": [37.49, 127.12]}, "서울 강서구": {"가양동": [37.56, 126.85]}},
}


class T(unittest.TestCase):
    def test_market_place(self):
        self.assertEqual(market_place("서울가락동농수산물도매시장", GEO), ("서울", "송파구", 37.49, 127.12, False))
        self.assertEqual(market_place("서울강서농산물도매시장", GEO), ("서울", "강서구", 37.56, 126.82, True))
        self.assertEqual(market_place("수원농수산물도매시장", GEO), ("경기", "수원시", 37.28, 127.01, True))
        self.assertEqual(market_place("창원팔용농산물도매시장", GEO), ("경남", "창원시", 35.23, 128.64, True))
        self.assertEqual(market_place("울산농수산물도매시장", GEO), ("울산", "", 35.55, 129.24, True))
        self.assertIsNone(market_place("어딘가도매시장", GEO))

    def test_parse_markets_keeps_produce_only(self):
        rows = [{"구분": "공영", "시장명": "수원농수산물도매시장", "개장일": "1999-01-01", "홈페이지": "www.a.kr",
                 "부지규모(제곱미터)": "1,000", "입주법인수": "3"},
                {"구분": "일반법정", "시장명": "서울노량진수산물도매시장", "홈페이지": ""},
                {"구분": "일반법정", "시장명": "대구축산도매시장", "홈페이지": ""}]
        out = parse_markets(rows)
        self.assertEqual([m["name"] for m in out], ["수원농수산물도매시장"])
        self.assertEqual(out[0]["homepage"], "https://www.a.kr")
        self.assertEqual((out[0]["kind"], out[0]["site_m2"], out[0]["firms"]), ("공영", 1000, 3))

    def test_parse_auctions_adds_sido_to_address(self):
        rows = [{"부류": "청과", "소재지": "충남", "공판장 명칭": "공주농협", "주소": "공주시 금성길 19",
                 "개장년도": "1957", "거래실적(19년도)(백만원)": "1310"},
                {"부류": "수산", "소재지": "경남", "공판장 명칭": "x수협", "주소": "통영시 1"}]
        out = parse_auctions(rows)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["addr"], "충청남도 공주시 금성길 19")
        self.assertEqual((out[0]["cat"], out[0]["sales_m"]), ("청과", 1310))
        self.assertEqual((out[0]["sido"], out[0]["sigungu"]), ("충남", "공주시"))

    def test_parse_nh_skips_livestock_and_marks_branch(self):
        rows = [{"농협명": "신현농협", "농협전화번호": "055.632.0040", "농협주소": "경상남도 거제시 고현로 1", "농축협 구분": "농협"},
                {"농협명": "신현농협 장평지점", "농협전화번호": "", "농협주소": "경상남도 거제시 장평로 1", "농축협 구분": "농협"},
                {"농협명": "거제축협", "농협전화번호": "1", "농협주소": "경상남도 거제시 1", "농축협 구분": "축협"}]
        out = parse_nh(rows)
        self.assertEqual([(x["name"], x["tel"], x["branch"]) for x in out],
                         [("신현농협", "055-632-0040", False), ("신현농협 장평지점", "", True)])
        self.assertEqual((out[0]["sido"], out[0]["sigungu"]), ("경남", "거제시"))


if __name__ == "__main__":
    unittest.main()
