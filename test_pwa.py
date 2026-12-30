#!/usr/bin/env python3
"""코리아 어드벤처 v10.4.3 — PWA 회귀 검증 (Flask test client만 사용, 외부 의존성 없음).

확인 항목
  1) GET /sw.js → 200, Content-Type: application/javascript; charset=utf-8,
     Service-Worker-Allowed: /, Cache-Control: no-cache, no-store, must-revalidate
  2) sw.js 소스가 /api/*, /healthz, /sw.js, 비-GET 요청을 캐시하지 않도록 가드하고 있고
     네비게이션은 network-first, /assets·/chars·manifest는 stale-while-revalidate 인지
  3) /manifest.json: id "/", prefer_related_applications false, display standalone, 아이콘 2개
  4) index.html: 원탭 [앱 설치] 버튼·닫기 가능한 iOS 팁·?install=1 안내·4개 언어 라벨·
     serviceWorker.register('/sw.js') 안전 등록·beforeinstallprompt/appinstalled 처리 포함
  5) 기존 정적 서빙(/healthz, /api/load, /assets/icon-192.png)이 그대로 동작

실행:  python3 test_pwa.py
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TMP_DATA = tempfile.mkdtemp(prefix="korea-marble-pwa-test-")
os.environ["DATA_DIR"] = TMP_DATA
sys.path.insert(0, HERE)

import app as marble  # noqa: E402

CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append(bool(cond))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(cond)


def main():
    app = marble.app
    app.config["TESTING"] = True
    c = app.test_client()

    # ---------- 1. /sw.js ----------
    r = c.get("/sw.js")
    sw = r.get_data(as_text=True)
    check("GET /sw.js → 200", r.status_code == 200, f"{r.status_code} {len(sw)} chars")
    check("sw.js Content-Type application/javascript; charset=utf-8",
          r.headers.get("Content-Type") == "application/javascript; charset=utf-8", str(r.headers.get("Content-Type")))
    check("sw.js Service-Worker-Allowed: /", r.headers.get("Service-Worker-Allowed") == "/",
          str(r.headers.get("Service-Worker-Allowed")))
    check("sw.js Cache-Control no-cache, no-store, must-revalidate",
          r.headers.get("Cache-Control") == "no-cache, no-store, must-revalidate", str(r.headers.get("Cache-Control")))

    # ---------- 2. sw.js 캐시 가드 ----------
    check("sw.js cache name ka-pwa-v2", "const CACHE_NAME = 'ka-pwa-v2'" in sw)
    check("sw.js: /api/* bypass", "pathname.startsWith('/api/')" in sw and "pathname === '/api'" in sw)
    check("sw.js: /healthz bypass", "pathname === '/healthz'" in sw and "pathname === '/sw.js'" in sw)
    check("sw.js: non-GET never intercepted", "if (request.method !== 'GET') return;" in sw)
    check("sw.js: navigation network-first (no-cache revalidate + offline cache fallback)",
          "fetch(request, { cache: 'no-cache' })" in sw and "cache.match('/')" in sw and "OFFLINE_HTML" in sw)
    check("sw.js: static stale-while-revalidate only /assets, /chars, manifest",
          "pathname.startsWith('/assets/')" in sw and "pathname.startsWith('/chars/')" in sw
          and "pathname === '/manifest.json'" in sw and "if (cached) return cached;" in sw)
    # cache.put 이 허용된 핸들러(네비게이션 '/' 저장, 정적 자산) 밖에서 쓰이지 않는지: 총 2곳
    puts = re.findall(r"cache\.put\(", sw)
    check("sw.js: cache.put appears only in the navigation and static handlers (2 call sites)", len(puts) == 2, str(len(puts)))
    check("sw.js: old ka-* caches pruned on activate + clients.claim",
          "k.startsWith(CACHE_PREFIX) && k !== CACHE_NAME" in sw and "self.clients.claim()" in sw)
    check("sw.js: pre-cache list has no API/healthz", "/api/" not in sw.split("const OFFLINE_HTML")[0].split("const PRECACHE_URLS")[1])

    # ---------- 3. manifest.json ----------
    r = c.get("/manifest.json")
    mf = r.get_json() or {}
    check("GET /manifest.json → 200 application/manifest+json",
          r.status_code == 200 and "manifest" in r.content_type, f"{r.status_code} {r.content_type}")
    check("manifest id '/' + prefer_related_applications:false",
          mf.get("id") == "/" and mf.get("prefer_related_applications") is False,
          f"id={mf.get('id')} prefer={mf.get('prefer_related_applications')}")
    check("manifest display standalone, start_url & scope '/', 2 icons",
          mf.get("display") == "standalone" and mf.get("start_url") == "/" and mf.get("scope") == "/"
          and len(mf.get("icons", [])) == 2)
    check("manifest Cache-Control no-cache, must-revalidate",
          r.headers.get("Cache-Control") == "no-cache, must-revalidate", str(r.headers.get("Cache-Control")))

    # ---------- 4. index.html 설치 UI 마커 ----------
    r = c.get("/")
    html = r.get_data(as_text=True)
    check("GET / → 200", r.status_code == 200, f"{len(html)} chars")
    check("install bar markup (btnInstall / installTip / installClose)",
          'id="installBar"' in html and 'id="btnInstall"' in html and 'id="installTip"' in html
          and 'id="installClose"' in html and 'id="installBtnLabel"' in html)
    check("4-language install labels (앱 설치 / Install App / アプリ追加 / 安装应用)",
          "installBtn: ['앱 설치', 'Install App', 'アプリ追加', '安装应用']" in html)
    check("4-language iOS tip (공유 → 홈 화면에 추가)",
          "installTipIos: ['📲 공유 → 홈 화면에 추가'" in html
          and "'📲 Share → Add to Home Screen'" in html
          and "'📲 共有 → ホーム画面に追加'" in html
          and "'📲 分享 → 添加到主屏幕'" in html)
    check("?install=1 emphasis branch + URL cleanup", "params.get('install') === '1'" in html
          and "params.delete('install')" in html and "history.replaceState" in html)
    check("service worker registered safely (https/localhost guard + scope '/')",
          "navigator.serviceWorker.register('/sw.js', { scope: '/' })" in html
          and "location.protocol === 'https:'" in html and "host === 'localhost'" in html)
    check("beforeinstallprompt captured / deferredPrompt.prompt() / appinstalled / standalone hide",
          "beforeinstallprompt" in html and "e.preventDefault()" in html
          and "promptEvt.prompt();" in html and "addEventListener('appinstalled'" in html
          and "'(display-mode: standalone)'" in html and "navigator.standalone === true" in html)
    check("install bar is in-flow (not an overlay) and has no fixed/absolute positioning",
          ".install-bar {\n  display: none;\n  align-items: center;" in html and "position: relative;" in html
          and "body.has-install-bar .onboard-hint" in html)
    check("?lang= diff v3 still applied (URL override not persisted, explicit same-lang selection persists)",
          "new URLSearchParams(location.search).get('lang')" in html
          and "if (!changed) return;\n  lang = code;" in html
          and "b.onclick = () => setLang(b.dataset.lang);" in html)
    # ---------- 4b. v10.5 invite + dice top-face markers ----------
    check("v10.5 invite helpers (normalizeInviteCode / readInviteCode / makeInviteUrl / shareInvite)",
          "function normalizeInviteCode(value)" in html and "function readInviteCode(search)" in html
          and "function makeInviteUrl(href, code, language)" in html and "async function shareInvite(code)" in html)
    check("v10.5 invite URL keeps only lang + room params (no tokens)",
          "url.search = ''; url.hash = '';" in html
          and "url.searchParams.set('lang', language);" in html and "url.searchParams.set('room', normalized);" in html)
    check("v10.5 lobby [친구 초대] button + fallback inviteUrl input",
          'id="btnInviteFriend"' in html and 'id="inviteUrl"' in html and "inviteBtn:" in html)
    check("v10.5 4-lang invite/room error keys (not_found / room_full / already_started)",
          "inviteNotFound:" in html and "roomFull:" in html and "alreadyStarted:" in html
          and "'Check the invite code" in html and "'This room is full (4 players max).'" in html
          and "'This game has already started." in html)
    check("v10.5 invalid ?room= opens online setup focused on room code input",
          "openSetupModal(null, '', roomRaw.trim().toUpperCase().slice(0, 16), { forceOnline: true, focusRoom: true })" in html)
    check("v10.5 dice lands rolled face UP (+Y) with elevated tabletop camera",
          "return qMul(TILT, qFromTo(f.n, [0, 1, 0]));" in html and "const CAM_EL = 0.4189" in html
          and "function camProject(x, y, z, cx, cy, size)" in html)
    check("v10.5 tiered dice callouts (double1 / double2 / island, 4-lang) + settle beat + particle cap",
          "diceCalloutDouble1:" in html and "diceCalloutDouble2:" in html and "diceCalloutIsland:" in html
          and "const DICE_SETTLE_BEAT = 120;" in html and "const DICE_PARTICLE_CAP = 60;" in html)
    check("v10.5 header: narrow-screen pills hidden + brand fit-to-width helper",
          "#btnIntro, #audioMix { display: none; }" in html and "function fitHeaderBrand()" in html)

    # ---------- 5. 기존 서빙 회귀 ----------
    r = c.get("/healthz")
    check("GET /healthz → 200 ok:true", r.status_code == 200 and (r.get_json() or {}).get("ok") is True)
    r = c.get("/api/load")
    check("GET /api/load → 200", r.status_code == 200 and (r.get_json() or {}).get("app_name") == "코리아 어드벤처")
    r = c.get("/assets/icon-192.png")
    check("GET /assets/icon-192.png → 200 image/png", r.status_code == 200 and r.content_type.startswith("image/png"))

    passed = sum(CHECKS)
    print(f"\n{passed}/{len(CHECKS)} PASS")
    sys.exit(0 if passed == len(CHECKS) else 1)


if __name__ == "__main__":
    main()
