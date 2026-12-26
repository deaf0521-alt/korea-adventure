#!/usr/bin/env python3
"""코리아 어드벤처 배포 패키지 자가검증 스크립트.

Flask test client로
  1) 정적 파일 서빙 (/, /assets/bg_table.webp, /chars/boogi.webp, /manifest.json, /assets/og-cover.jpg …)
  2) /api/load, /healthz
  3) 쿠키 기반 사용자 식별 (웹 브라우저 시나리오)
  4) X-User 헤더 기반 식별 (Pickle 런타임/API 클라이언트 시나리오)
  5) 방 생성 → 입장 → 옵션 변경 → 시작 → 롤/결정 반복 → 종료
를 확인합니다. 임시 DATA_DIR을 사용하므로 실제 데이터는 건드리지 않습니다.

실행:  python test_deploy.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TMP_DATA = tempfile.mkdtemp(prefix="korea-marble-test-")
os.environ["DATA_DIR"] = TMP_DATA
os.environ["ALLOW_X_USER"] = "1"  # 기존 헤더 시나리오 유지(게이트웨이 모드)
sys.path.insert(0, HERE)

import app as marble  # noqa: E402

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append((name, bool(cond), detail))
    mark = "PASS" if cond else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        raise AssertionError(f"{name}: {detail}")


def main():
    check("DATA_DIR 환경변수 반영", marble.DB_PATH.startswith(TMP_DATA), marble.DB_PATH)
    app = marble.app
    app.config["TESTING"] = True

    # ---------- 1. 정적 파일 ----------
    c = app.test_client()
    r = c.get("/")
    body = r.get_data()
    check("GET / → 200 text/html", r.status_code == 200 and "text/html" in r.content_type,
          f"{r.status_code} {r.content_type} {len(body)} bytes")
    html = body.decode("utf-8", "replace")
    check("GET / → index.html 내용", "코리아 어드벤처" in html and "assets/bg_table.webp" in html
          and "chars/boogi.webp" in html, f"{len(html)} chars")

    def is_webp(data):
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"

    r = c.get("/assets/bg_table.webp")
    check("GET /assets/bg_table.webp → 200 image/webp (≤350KB)",
          r.status_code == 200 and r.content_type.startswith("image/webp")
          and is_webp(r.get_data()) and len(r.get_data()) <= 350 * 1024,
          f"{r.status_code} {len(r.get_data())} bytes")

    for fn in ["intro_title.webp", "intro_title_alt.webp", "intro_jump.webp", "intro_dice.webp"]:
        r = c.get(f"/assets/{fn}")
        check(f"GET /assets/{fn} → 200 image/webp",
              r.status_code == 200 and r.content_type.startswith("image/webp")
              and is_webp(r.get_data()), f"{r.status_code} {len(r.get_data())} bytes")
    check("원본 PNG/JPG 미참조(WebP 전환 완료)", "bg_table.png" not in html and "intro_title.jpg" not in html
          and "chars/boogi.png" not in html and len([f for f in os.listdir(os.path.join(HERE, "chars")) if f.endswith(".png")]) == 0,
          f"len(html)={len(html)} chars")
    check("index.html v6.0 인트로·데프바·아이템 HUD 포함",
          "introOverlay" in html and "introStartBtn" in html and "defComment" in html
          and "myBadges" in html and "assets/intro_title.webp" in html and "cityNavL" in html,
          f"{len(html)} chars")
    check("index.html v7.0 호핑 이동·플래시·맛집/특산물 단계 포함",
          "btnBgm" in html and "hop-token" in html
          and "hopPlayerTo" in html and "flashTile" in html and "CITY_SPECIALTIES" in html
          and "맛집 🍜" in html and "특산물 가게 🛍️" in html and "명물 본점 🏪" in html
          and "별장 🏠" not in html and "빌딩 🏢" not in html and "호텔 🏨" not in html
          and "Villa 🏠" not in html and "Building 🏢" not in html and "Hotel 🏨" not in html,
          f"{len(html)} chars")
    check("index.html v10.3 오리지널 BGM·SFX(합성 BGM 제거) + preload=none",
          '<audio id="bgmAudio"' in html and 'src="assets/bgm_ka_original.mp3"' in html
          and 'loop' in html and 'preload="none"' in html and 'bgmEnsureLoaded' in html
          and 'startBgm' in html and 'stopBgm' in html
          and 'bgmPlayStep' not in html and 'bgmTone' not in html and 'BGM_CHORDS' not in html
          and "loadAudioVolume('ka_bgm_volume', .28)" in html
          and 'ka_sfx_volume' in html and 'prepareCues' in html,
          f"{len(html)} chars")
    check("index.html v9.0 SEO·OG·Twitter·PWA·접근성 메타",
          '<meta name="description"' in html and 'property="og:title"' in html
          and 'property="og:description"' in html and 'property="og:image"' in html
          and 'https://korea-adventure.onrender.com/assets/og-cover.jpg' in html
          and 'property="og:url"' in html and 'property="og:type"' in html
          and 'name="twitter:card" content="summary_large_image"' in html
          and 'rel="canonical" href="https://korea-adventure.onrender.com/"' in html
          and 'name="theme-color"' in html and '<link rel="manifest" href="/manifest.json">' in html
          and 'user-scalable=no' not in html and 'maximum-scale=1.0' not in html,
          f"{len(html)} chars")
    check("index.html v9.0 공유 버튼·온보딩 힌트·lazy 로딩",
          'toggleShareResult' in html and 'btn-share' in html and 'navigator.share' in html
          and 'clipboard.writeText' in html and 'onboardHint' in html and 'maybeShowOnboardHint' in html
          and 'loading="lazy"' in html and 'shareBtn' in html,
          f"{len(html)} chars")

    mp3_sizes = {"bgm_ka_original.mp3": 320566, "ka_sfx_click.mp3": 5267, "ka_sfx_festival.mp3": 10074,
                 "ka_sfx_hop.mp3": 4640, "ka_sfx_toll.mp3": 7357, "ka_sfx_win.mp3": 7566}
    mp3_ok = True
    mp3_detail = []
    for fn, sz in mp3_sizes.items():
        r = c.get(f"/assets/{fn}")
        mp3 = r.get_data()
        mp3_ok = mp3_ok and r.status_code == 200 and r.content_type.startswith("audio/mpeg") \
            and len(mp3) == sz and mp3[:3] == b"ID3"
        mp3_detail.append(f"{fn}:{r.status_code},{len(mp3)}")
    check("GET /assets/v10.3 MP3 6개 → 200 audio/mpeg + 크기 일치", mp3_ok, " ".join(mp3_detail))

    r = c.get("/chars/boogi.webp")
    check("GET /chars/boogi.webp → 200 image/webp",
          r.status_code == 200 and r.content_type.startswith("image/webp")
          and is_webp(r.get_data()), f"{r.status_code} {len(r.get_data())} bytes")

    for fn in sorted(os.listdir(os.path.join(HERE, "chars"))):
        rr = c.get(f"/chars/{fn}")
        check(f"GET /chars/{fn} → 200 image/webp (≤150KB)",
              rr.status_code == 200 and rr.content_type.startswith("image/webp")
              and is_webp(rr.get_data()) and len(rr.get_data()) <= 150 * 1024,
              f"{rr.status_code} {len(rr.get_data())} bytes")

    r = c.get("/manifest.json")
    try:
        mf = r.get_json() or {}
    except Exception:
        mf = {}
    check("GET /manifest.json → 200 manifest (PWA 기초)",
          r.status_code == 200 and "manifest" in r.content_type and mf.get("name") == "코리아 어드벤처"
          and len(mf.get("icons", [])) == 2, f"{r.status_code} {r.content_type}")
    r = c.get("/assets/og-cover.jpg")
    check("GET /assets/og-cover.jpg → 200 image/jpeg (≤200KB)",
          r.status_code == 200 and r.content_type.startswith("image/jpeg")
          and r.get_data()[:2] == b"\xff\xd8" and len(r.get_data()) <= 200 * 1024,
          f"{r.status_code} {len(r.get_data())} bytes")
    for fn in ["icon-192.png", "icon-512.png"]:
        r = c.get(f"/assets/{fn}")
        check(f"GET /assets/{fn} → 200 image/png",
              r.status_code == 200 and r.content_type.startswith("image/png")
              and r.get_data()[:8] == PNG_MAGIC, f"{r.status_code} {len(r.get_data())} bytes")

    r = c.get("/index.html")
    check("GET /index.html → 200", r.status_code == 200, str(r.status_code))
    r = c.get("/assets/does-not-exist.png")
    check("없는 정적 파일 → 404", r.status_code == 404, str(r.status_code))
    r = c.get("/assets/../app.py")
    check("경로 탈출 시도 차단(404)", r.status_code == 404, str(r.status_code))

    # ---------- 2. /api/load, /healthz ----------
    r = c.get("/api/load")
    d = r.get_json()
    check("GET /api/load → 200", r.status_code == 200 and d.get("app_name") == "코리아 어드벤처",
          f"version={d.get('version')} cities={d.get('city_count')} chars={d.get('character_count')}")
    check("api/load 필드", d.get("version") == "4.0-full-option" and d.get("city_count") == 30
          and d.get("character_count") == 34 and len(d.get("png_characters", [])) == 8,
          f"png={d.get('png_characters')}")

    r = c.get("/healthz")
    d = r.get_json()
    check("GET /healthz → 200", r.status_code == 200 and d.get("ok") is True, str(d))

    # ---------- 3. 쿠키 기반 사용자 식별 (브라우저 시나리오) ----------
    ca = app.test_client()
    cb = app.test_client()
    r = ca.post("/api/room/create", json={"name": "테스터A", "city": "busan", "lang": "ko",
                                          "char": "boogi", "rounds": 10, "code": "COOKIE1"})
    da = r.get_json()
    check("쿠키 A: 방 생성 → 200", r.status_code == 200 and da.get("ok") and da.get("code") == "COOKIE1",
          f"myUid={da.get('myUid')} ver={da.get('ver')}")
    check("쿠키 A: 웹 사용자 id 자동 발급", len(str(da.get("myUid", ""))) >= 16, str(da.get("myUid")))
    sc = r.headers.getlist("Set-Cookie")
    check("쿠키 A: 세션 쿠키 설정", any(h.startswith("session=") for h in sc)
          and ca.get_cookie("session") is not None, str(sc)[:120])

    r = cb.post("/api/room/join", json={"code": "COOKIE1", "name": "테스터B", "char": "sunny"})
    db = r.get_json()
    check("쿠키 B: 방 입장 → 200, 2명",
          r.status_code == 200 and db.get("ok") and len(db["state"]["players"]) == 2,
          f"myUid={db.get('myUid')} players={[p['name'] for p in db['state']['players']]}")
    check("쿠키 A/B 서로 다른 uid", da.get("myUid") != db.get("myUid"),
          f"{da.get('myUid')} vs {db.get('myUid')}")

    r = ca.post("/api/room/join", json={"code": "COOKIE1", "name": "테스터A"})
    da2 = r.get_json()
    check("쿠키 A 재입장: 중복 추가 없음", len(da2["state"]["players"]) == 2 and da2["myUid"] == da.get("myUid"),
          f"players={len(da2['state']['players'])}")

    r = ca.get("/api/room/state?code=COOKIE1")
    d = r.get_json()
    check("GET /api/room/state → 200", r.status_code == 200 and d.get("ok") and d.get("myUid") == da.get("myUid"),
          f"ver={d.get('ver')}")

    # ---------- 4. X-User 헤더 식별 + 옵션 + 403 + 404 ----------
    h1 = {"X-User": "hdr-p1"}
    h2 = {"X-User": "hdr-p2"}
    c1 = app.test_client()
    c2 = app.test_client()
    r = c1.post("/api/room/create", headers=h1, json={"name": "호진", "city": "seoul", "lang": "ko",
                                                      "char": "mori", "rounds": 20, "code": "HDRTEST"})
    d = r.get_json()
    check("헤더 P1: 방 생성 (서울, 20라운드)", r.status_code == 200 and d["myUid"] == marble.public_id("HDRTEST", "hdr-p1")
          and d["state"]["city"] == "seoul" and d["state"]["maxRounds"] == 20, f"code={d.get('code')}")

    r = c2.post("/api/room/join", headers=h2, json={"code": "HDRTEST", "name": "친구", "char": "kkumdori"})
    d = r.get_json()
    check("헤더 P2: 방 입장", r.status_code == 200 and len(d["state"]["players"]) == 2 and d["myUid"] == marble.public_id("HDRTEST", "hdr-p2"),
          f"players={[p['name'] for p in d['state']['players']]}")

    r = c1.post("/api/room/options", headers=h1, json={"code": "HDRTEST", "rounds": 10})
    d = r.get_json()
    check("방장 라운드 옵션 변경 20→10", d["state"]["maxRounds"] == 10, f"ver={d.get('ver')}")
    r = c2.post("/api/room/options", headers=h2, json={"code": "HDRTEST", "rounds": 30})
    d = r.get_json()
    check("비방장 옵션 변경 거부", d["state"]["maxRounds"] == 10, f"maxRounds={d['state']['maxRounds']}")

    r = c1.post("/api/room/action", headers=h1, json={"code": "NOPE99", "action": "roll"})
    check("없는 방 action → 404", r.status_code == 404, str(r.status_code))
    r = c1.get("/api/room/state?code=NOPE99")
    check("없는 방 state → 404", r.status_code == 404, str(r.status_code))

    # ---------- 5. 시작 → 롤 → 종료 ----------
    r = c1.post("/api/room/start", headers=h1, json={"code": "HDRTEST", "fillAI": False})
    d = r.get_json()
    st = d["state"]
    check("방 시작 → phase=playing", r.status_code == 200 and st["phase"] == "playing" and len(st["players"]) == 2,
          f"turnIdx={st['turnIdx']} round={st['round']} maxRounds={st['maxRounds']}")

    r = c2.post("/api/room/action", headers=h2, json={"code": "HDRTEST", "action": "roll"})
    check("내 턴 아닌 사람의 roll → 403", r.status_code == 403 and r.get_json().get("error") == "not_your_turn",
          str(r.status_code))

    clients = {"hdr-p1": c1, "hdr-p2": c2}
    client_of = {p["uid"]: p for p in st["players"]}
    steps = 0
    rolls = 0
    decisions = 0
    pending_types = set()
    dbl_checked = False
    while st["phase"] == "playing":
        steps += 1
        if steps > 5000:
            raise AssertionError("게임이 5000스텝 안에 끝나지 않음")
        cur = st["players"][st["turnIdx"]]
        uid = cur["uid"]
        # AI는 방장(P1) 클라이언트가 대신 조작 (원본 프런트엔드와 동일)
        actor = {marble.public_id("HDRTEST", u): u for u in ("hdr-p1", "hdr-p2")}.get(uid, "hdr-p1")
        hdr = {"X-User": actor}
        pend = st.get("pending")
        if pend is None:
            payload = {"code": "HDRTEST", "action": "roll"}
            rolls += 1
        else:
            decisions += 1
            ptype = pend["type"]
            pending_types.add(ptype)
            if ptype == "festival":
                owned = [t["id"] for t in st["tiles"] if t.get("owner") == cur["id"] and t["type"] == "city"]
                payload = {"code": "HDRTEST", "action": "decide", "tileId": owned[0] if owned else 0}
            elif ptype == "airport":
                payload = {"code": "HDRTEST", "action": "decide", "tileId": 0}
            elif ptype == "buy":
                buy_tile = next(t for t in st["tiles"] if t["id"] == pend["tileId"])
                payload = {"code": "HDRTEST", "action": "decide", "accept": True,
                           "level": 1 if buy_tile["type"] == "city" else 0}
            elif ptype in ("upgrade", "takeover"):
                payload = {"code": "HDRTEST", "action": "decide", "accept": True}
            elif ptype == "islandBail":
                payload = {"code": "HDRTEST", "action": "decide", "accept": False}
            else:
                raise AssertionError(f"알 수 없는 pending: {ptype}")
        payload["ver"] = clients[actor].get("/api/room/state?code=HDRTEST", headers=hdr).get_json()["ver"]
        rr = clients[actor].post("/api/room/action", headers=hdr, json=payload)
        if rr.status_code != 200:
            raise AssertionError(f"action 실패 {rr.status_code}: {rr.get_data()[:200]!r}")
        dd = rr.get_json()
        if not dd.get("ok"):
            raise AssertionError(f"action ok=False: {dd}")
        st = dd["state"]

    win = st.get("winner") or {}
    check("방 게임 종료 → phase=ended + 승자", st["phase"] == "ended" and bool(win.get("name")),
          f"winner={win.get('name')} ({win.get('icon')}) reason={win.get('reason')}")
    check("종료까지 실제 진행(롤·결정·라운드)", rolls > 0 and st["round"] > 10,
          f"steps={steps} rolls={rolls} decisions={decisions} round={st['round']} pending={sorted(pending_types)}")

    # 재조회로 최종 상태 확인 (DB 영속)
    r = c1.get("/api/room/state?code=HDRTEST", headers=h1)
    d = r.get_json()
    check("종료 상태 재조회 일치", r.status_code == 200 and d["state"]["phase"] == "ended"
          and d["state"]["winner"]["name"] == win.get("name"), f"ver={d.get('ver')}")

    # ---------- 6. AI 채우기 시작 변형 ----------
    c3 = app.test_client()
    h3 = {"X-User": "hdr-p3"}
    c3.post("/api/room/create", headers=h3, json={"name": "혼자", "city": "busan", "rounds": 10, "code": "AIFILL"})
    r = c3.post("/api/room/start", headers=h3, json={"code": "AIFILL", "fillAI": True})
    d = r.get_json()
    check("fillAI=True 시작 → 4명(사람1+AI3)", d["state"]["phase"] == "playing"
          and len(d["state"]["players"]) == 4 and sum(1 for p in d["state"]["players"] if p["isAI"]) == 3,
          f"players={[(p['name'], p['isAI']) for p in d['state']['players']]}")

    check("SQLite 파일 생성", os.path.exists(os.path.join(TMP_DATA, "busan_marble.db")),
          os.path.join(TMP_DATA, "busan_marble.db"))

    print(f"\nALL {len(CHECKS)} CHECKS PASSED")


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP_DATA, ignore_errors=True)
