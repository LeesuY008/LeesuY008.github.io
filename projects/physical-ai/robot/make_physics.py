"""sim_out.json → 웹 뷰어용 physics.json (관절·지면반력·무게중심만 남긴 가벼운 판)
python make_physics.py <출력경로> [입력 sim_out.json]"""
import json, sys
D = json.load(open(sys.argv[2] if len(sys.argv) > 2 else "sim_out.json"))
lane = lambda rec: [dict(j=r["joints"], g=r["grf"], c=r["com"], v=r["vcom"], s=r["stance"], p=r["pitch"]) for r in rec]
json.dump(dict(fps=30, fall_open=D["fall_open"], fall_same=D["fall_same"], push=D["push"], steps=D["steps"],
               fb=lane(D["fb"]), open=lane(D["open"])), open(sys.argv[1], "w"), separators=(",", ":"))
