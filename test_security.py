#!/usr/bin/env python3
"""권한·재접속·중복 턴 회귀 테스트.  실행: python test_security.py"""
import json, os, sys, tempfile, threading

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="ka-sec-")
os.environ.pop("ALLOW_X_USER", None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as m  # noqa: E402

FAILS = []


def check(name, cond):
    print(("[PASS] " if cond else "[FAIL] ") + name)
    if not cond:
        FAILS.append(name)


a, b, evil = (m.app.test_client() for _ in range(3))
r = a.post("/api/room/create", json={"code": "SEC1", "name": "A"}).get_json()
a_pub = r["myUid"]
b.post("/api/room/join", json={"code": "SEC1", "name": "B"})
s = a.post("/api/room/start", json={"code": "SEC1"}).get_json()
with a.session_transaction() as sess:
    real = sess["player_id"]

seen = json.dumps(evil.get("/api/room/state?code=SEC1").get_json())
check("상태 응답에 원본 uid 미노출", real not in seen)
ver = s["ver"]
for label, forged in (("공개 id", a_pub), ("원본 uid", real)):
    r = evil.post("/api/room/action", headers={"X-User": forged}, json={"code": "SEC1", "action": "roll", "ver": ver})
    check(f"X-User 위조({label}) 거부", r.status_code == 403)
r = b.post("/api/room/action", json={"code": "SEC1", "action": "roll", "ver": ver})
check("내 턴 아닌 참가자 거부", r.status_code == 403)
for label, bad in (("없음", None), ("문자열", str(ver)), ("이전 값", ver - 1)):
    r = a.post("/api/room/action", json={"code": "SEC1", "action": "roll", "ver": bad})
    check(f"ver {label} → 409", r.status_code == 409)

cookie = a.get_cookie("session").value
codes = []


def roll():
    c = m.app.test_client()
    c.set_cookie("session", cookie)
    codes.append(c.post("/api/room/action", json={"code": "SEC1", "action": "roll", "ver": ver}).status_code)


ts = [threading.Thread(target=roll) for _ in range(8)]
for t in ts:
    t.start()
for t in ts:
    t.join()
check(f"동시 roll 8건 중 정확히 1건 처리 {sorted(codes)}", codes.count(200) == 1 and codes.count(409) + codes.count(403) == 7)

again = a.get("/api/room/state?code=SEC1").get_json()
check("재접속: 같은 쿠키 → 같은 id·좌석", again["myUid"] == a_pub and again["state"]["players"][0]["uid"] == a_pub)
j = a.post("/api/room/join", json={"code": "SEC1", "name": "A"}).get_json()
check("진행 중 재입장 허용, 인원 그대로", j["ok"] and len(j["state"]["players"]) == 2)
check("진행 중 외부인 입장 거부", evil.post("/api/room/join", json={"code": "SEC1"}).status_code == 409)

print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
