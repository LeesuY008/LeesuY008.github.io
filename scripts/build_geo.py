"""행정동 경계(vuski/admdongkor, 원자료 통계청 SGIS) → 거리 계산용 중심점 파일 두 개.

  python3 scripts/build_geo.py [geojson 경로]

  data/crops/geo.json     시·도 / 시·군·구 중심점 (crops.html 이 읽음)
  scripts/geo_dong.json   시·군·구 / 읍·면·동 중심점 (update_crop_data.py 가 주소 → 좌표에 씀)

행정구역이 바뀌면 VERSION 을 최신 폴더로 바꿔 다시 돌린다.
"""
import json
import os
import sys
import urllib.request
from datetime import date

from crop_lib import adm_region, dong_base, ring_centroid

VERSION = "ver20261001"
URL = f"https://raw.githubusercontent.com/vuski/admdongkor/master/{VERSION}/HangJeongDong_{VERSION}.geojson"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ATTR = ("통계청 통계지리정보서비스(SGIS) 행정동 경계(공공누리 제1유형)를 가공한 "
        "vuski/admdongkor(CC BY 4.0)의 중심점")


# 자료에 남아 있는 옛 이름 → 지금 이름 (여럿이면 그 평균 위치)
OLD = {
    "인천 서구": ["인천 서해구", "인천 검단구"], "인천 중구": ["인천 제물포구", "인천 영종구"],
    "경기 여주군": ["경기 여주시"], "경남 마산시": ["경남 창원시"], "경남 진해시": ["경남 창원시"],
    "제주 남제주군": ["제주 서귀포시"], "제주 북제주군": ["제주 제주시"], "충남 당진군": ["충남 당진시"],
    "인천 남구": ["인천 미추홀구"], "인천 동구": ["인천 제물포구"], "경북 상주군": ["경북 상주시"],
    "충남 연기군": ["세종"], "충남 세종시": ["세종"], "충북 청원군": ["충북 청주시"],
}


def feature_centroid(geom):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    parts = [ring_centroid(p[0]) for p in polys]
    area = sum(a for _, _, a in parts) or 1.0
    return (sum(la * a for la, _, a in parts) / area, sum(ln * a for _, ln, a in parts) / area, area)


def add(acc, key, lat, lng, area):
    s = acc.setdefault(key, [0.0, 0.0, 0.0])
    s[0] += lat * area
    s[1] += lng * area
    s[2] += area


def done(acc):
    return {k: [round(a / w, 4), round(b / w, 4)] for k, (a, b, w) in acc.items() if w}


def main(argv):
    if len(argv) > 1:
        with open(argv[1], encoding="utf-8") as f:
            data = json.load(f)
    else:
        with urllib.request.urlopen(URL, timeout=120) as r:
            data = json.load(r)
    sido_acc, sgg_acc, dong_acc = {}, {}, {}
    for ft in data["features"]:
        p = ft["properties"]
        sido, sgg = adm_region(p["sidonm"], p["sggnm"])
        if not sido:
            raise RuntimeError(f"시도 인식 실패: {p['adm_nm']}")
        key = f"{sido} {sgg}".strip()
        lat, lng, area = feature_centroid(ft["geometry"])
        add(sido_acc, sido, lat, lng, area)
        add(sgg_acc, key, lat, lng, area)
        add(dong_acc.setdefault(key, {}), dong_base(p["adm_nm"].split()[-1]), lat, lng, area)
    sgg = done(sgg_acc)
    dong = {k: done(v) for k, v in dong_acc.items()}
    for old, new in OLD.items():
        sgg[old] = [round(sum(sgg[n][i] for n in new) / len(new), 4) for i in (0, 1)]
        dong[old] = {d: c for n in new for d, c in dong[n].items()}
    page = {"meta": {"sources": [ATTR], "version": VERSION, "updated": date.today().isoformat()},
            "sido": done(sido_acc), "sgg": sgg}
    with open(os.path.join(ROOT, "data", "crops", "geo.json"), "w", encoding="utf-8") as f:
        json.dump(page, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(ROOT, "scripts", "geo_dong.json"), "w", encoding="utf-8") as f:
        json.dump({"version": VERSION, "sido": page["sido"], "sgg": sgg, "dong": dong},
                  f, ensure_ascii=False, separators=(",", ":"))
    print(f"시도 {len(page['sido'])} · 시군구 {len(sgg)} · 읍면동 {sum(len(v) for v in dong_acc.values())}")


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    main(sys.argv)
