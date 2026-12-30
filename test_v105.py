#!/usr/bin/env python3
"""코리아 어드벤처 v10.5 — 정적·API·3D 주사위 수학 검증 (브라우저 불필요).

확인 항목
  1) 초대 API 오류 분리: 404 not_found / 409 room_full / 409 already_started (+ 재입장 허용, code_exists)
  2) index.html v10.5 마커: 초대 도우미·4개 언어 문구·상단 헤더 수정·주사위 윗면(+Y)·티어 연출·여정 스탬프
  3) sw.js 캐시 이름 ka-pwa-v2
  4) Node 수학 검사: qFinal(1..6)이 굴린 면을 정확히 위(+Y)로 — dot([0,1,0]) > 0.9, 카메라(고도 24°) 쪽,
     다른 어떤 면도 윗면보다 높지 않음, 반대 면 합 7, 입자 예산 ≤ 60
  5) 인라인 <script> 구문 검사(node --check)

실행:  python3 test_v105.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="korea-marble-v105-test-")
sys.path.insert(0, HERE)

import app as marble  # noqa: E402

CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append(bool(cond))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(cond)


def find_node():
    cands = [os.environ.get("NODE"), shutil.which("node"), shutil.which("nodejs"),
             "/workspace/.runtime/node-v20.18.1-linux-x64/bin/node",
             "/workspace/.local/lib/python3.12/site-packages/playwright/driver/node"]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def main():
    app = marble.app
    app.config["TESTING"] = True
    html = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
    sw = open(os.path.join(HERE, "sw.js"), encoding="utf-8").read()

    # ---------- 1. 초대 API 오류 분리 ----------
    c = app.test_client()
    r = c.post("/api/room/create", json={"code": "TEST1234", "name": "호스트"}).get_json()
    check("초대 방 생성(TEST1234) → ok", bool(r.get("ok")) and r.get("code") == "TEST1234")
    check("없는 방 입장 → 404 not_found", (lambda rr: rr.status_code == 404 and (rr.get_json() or {}).get("error") == "not_found")(
        app.test_client().post("/api/room/join", json={"code": "NOPE9999", "name": "x"})))

    for i, nm in enumerate(["가", "나", "다"], start=1):
        j = app.test_client().post("/api/room/join", json={"code": "TEST1234", "name": nm})
        check(f"{i + 1}번째 참가자 입장 → 200", j.status_code == 200 and (j.get_json() or {}).get("ok") is True)
    full = app.test_client().post("/api/room/join", json={"code": "TEST1234", "name": "라"})
    check("정원(4명) 초과 입장 → 409 room_full", full.status_code == 409 and (full.get_json() or {}).get("error") == "room_full",
          f"{full.status_code} {full.get_json()}")
    check("room_unavailable 통합 오류 제거", "room_unavailable" not in open(os.path.join(HERE, "app.py"), encoding="utf-8").read())

    # owner is the creator client (c) — start must be attempted by the owner
    st = c.post("/api/room/start", json={"code": "TEST1234"})
    check("게임 시작 → 200 & phase playing", st.status_code == 200 and ((st.get_json() or {}).get("state") or {}).get("phase") == "playing")
    late = app.test_client().post("/api/room/join", json={"code": "TEST1234", "name": "늦은이"})
    check("시작된 방 입장 → 409 already_started", late.status_code == 409 and (late.get_json() or {}).get("error") == "already_started",
          f"{late.status_code} {late.get_json()}")
    rejoin = c.post("/api/room/join", json={"code": "TEST1234", "name": "호스트"}).get_json()
    check("기존 참가자 재입장은 그대로 허용", bool(rejoin.get("ok")))

    b1 = app.test_client()
    r = b1.post("/api/room/create", json={"code": "ABCD1234", "name": "A"}).get_json()
    check("커스텀 코드 생성 ABCD1234 → ok", bool(r.get("ok")) and r.get("code") == "ABCD1234")
    dup = app.test_client().post("/api/room/create", json={"code": "ABCD1234", "name": "B"})
    check("중복 코드 생성 → 409 code_exists", dup.status_code == 409 and (dup.get_json() or {}).get("error") == "code_exists")
    bad = app.test_client().post("/api/room/create", json={"code": "AB", "name": "B"})
    check("짧은 커스텀 코드 → 400 invalid_code", bad.status_code == 400 and (bad.get_json() or {}).get("error") == "invalid_code")

    # ---------- 2. index.html v10.5 마커 ----------
    check("invite helpers: normalizeInviteCode / readInviteCode / makeInviteUrl / shareInvite",
          all(s in html for s in ["function normalizeInviteCode(value)", "function readInviteCode(search)",
                                  "function makeInviteUrl(href, code, language)", "async function shareInvite(code)"]))
    check("normalizeInviteCode: 4~16자 유니코드 문자/숫자 + 대문자 정규화",
          r"return /\^?[\p{L}\p{N}]{4,16}$/" in html or "/^[\\p{L}\\p{N}]{4,16}$/u.test(code)" in html)
    check("makeInviteUrl: lang + room만 남기고 쿼리/해시 제거(토큰 없음)",
          "url.search = ''; url.hash = '';" in html and "url.searchParams.set('lang', language);" in html
          and "url.searchParams.set('room', normalized);" in html)
    def i18n_items(key):
        mm = re.search(r"^\s*" + re.escape(key) + r":\s*\[(.*)\],\s*$", html, flags=re.M)
        if not mm:
            return []
        return re.split(r"',\s*'", mm.group(1).strip().strip("'"))

    for key in ["inviteBtn", "inviteCopied", "inviteCopyManual", "inviteNotFound", "roomFull", "alreadyStarted",
                "inviteCodeInvalid", "nickRequired", "inviteJoinFailed", "codeExists",
                "doubleTagStreak1", "doubleTagStreak2", "diceCalloutDouble1", "diceCalloutDouble2",
                "diceCalloutDouble2Warn", "diceCalloutIsland", "stampMilestone", "stampFeed"]:
        items = i18n_items(key)
        check(f"i18n key {key} (4개 언어)", len(items) == 4 and all(len(x.strip()) > 0 for x in items), f"{len(items)} items")
    check("404/409/409 4개 언어 문구 정확",
          "'Check the invite code. The room may be gone. Create a new room and invite again.'" in html
          and "'This room is full (4 players max).'" in html
          and "'This game has already started. Create a new room and invite again.'" in html
          and "방이 사라졌을 수 있어요" in html and "방 정원(4명)이 가득 찼어요." in html and "이미 시작된 방이에요." in html)
    check("room_full / already_started / not_found 프론트 매핑 함수",
          "function inviteErrorText(status, error)" in html and "error === 'room_full'" in html
          and "error === 'already_started'" in html and "error === 'not_found'" in html)
    check("로비 [친구 초대] 버튼 + 폴백 inviteUrl 입력칸 + 복사/공유",
          'id="btnInviteFriend"' in html and 'id="inviteUrl"' in html and "shareInvite(st.code)" in html)
    check("?room= 유효 → 인트로 건너뛰고 방 코드 채운 온라인 설정 열기",
          "const invite = readInviteCode(location.search);\n    if (invite) { openSetupModal(invite); return; }" in html)
    check("?room= 형식 오류 → 온라인 설정 + 방 코드 입력칸 포커스",
          "openSetupModal(null, '', roomRaw.trim().toUpperCase().slice(0, 16), { forceOnline: true, focusRoom: true })" in html
          and "if (opts.focusRoom)" in html)
    check("방 만들기 커스텀 코드 검증 + 빈 닉네임 검증 통일(생성/입장 모두)",
          "if (!nick) { showToast(tr('nickRequired')); return; }" in html
          and "customCode = normalizeInviteCode(rawCode);" in html
          and "await createOnlineRoom(nick, selCity, selChar, selRounds, customCode);" in html
          and "const code = normalizeInviteCode(document.getElementById('inpRoomCode').value);" in html)
    check("헤더 390px 수정: 좁은 화면 보조 pill 숨김 + 브랜드 자동 맞춤",
          "#btnIntro, #audioMix { display: none; }" in html and "function fitHeaderBrand()" in html
          and "transform-origin: left center;" in html)
    check("3D 주사위 윗면(+Y) 수정: qFinal → qFromTo(f.n, [0, 1, 0]) + 고도 카메라",
          "return qMul(TILT, qFromTo(f.n, [0, 1, 0]));" in html
          and "const CAM_EL = 0.4189" in html and "function camProject(x, y, z, cx, cy, size)" in html
          and "D.CAM_POS[0] - cW[0]" in html)
    check("주사위 티어 연출: normal/high/double1/double2/island + 보너스 굴림",
          all(k in html for k in ["function diceRollTier(sum, opts)", "'island'", "'double2'", "'double1'", "'high'",
                                  "DICE_SETTLE_BEAT = 120", "DICE_PARTICLE_CAP = 60", "diceCalloutDouble1:",
                                  "diceCalloutDouble2:", "diceCalloutDouble2Warn:", "diceCalloutIsland:",
                                  "bonus-pulse", "launch-burst", "function diceRollParticleBudget(tier, isBonus)"]))
    check("연출이 숫자를 가리지 않음: FX 레이어가 3D 캔버스 뒤(z 2 < 3) + 120ms 정착 비트",
          ".dice-fx-layer { z-index: 2; }" in html and "t >= tSettleEnd + DICE_SETTLE_BEAT" in html)
    check("isBonusRoll / isThreeDoubleIsland / doubleStreak 컨텍스트 전달",
          "doubleStreak: nextStreak, isThreeDoubleIsland, isBonusRoll, isEscapeRoll" in html)
    check("텔레메트리: 마지막 굴림 배지 + 더블 스트릭 표시",
          'id="diceTelemetry"' in html and "function showDiceTelemetry(d1, d2, isDouble)" in html
          and "function updateDoubleTag()" in html and "doubleTagStreak1:" in html and "doubleTagStreak2:" in html)
    check("여정 스탬프(비경제 보너스): 5/10곳 마일스톤 + 내 카드 배지",
          "function addStampFor(p, pos)" in html and "n === 5 || n === 10" in html
          and 'id="myStamp"' in html and "stampMilestone:" in html and "stampFeed:" in html)
    check("sw.js 캐시 이름 ka-pwa-v2", "const CACHE_NAME = 'ka-pwa-v2';" in sw)

    # ---------- 4. Node 수학 검사 ----------
    node = find_node()
    check("node 실행 파일 발견", bool(node), node or "none")
    if node:
        m = re.search(r"const DICE3D = \(function \(\) \{.*?\n\}\)\(\);", html, flags=re.S)
        check("DICE3D IIFE 추출", bool(m), f"{len(m.group(0)) if m else 0} chars")
        if m:
            js = m.group(0) + r"""
const out = [];
const D = DICE3D;
const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
let ok = true;
// opposite faces sum to 7
for (let v = 1; v <= 6; v++) {
  const a = D.FACE_BY_V[v].n, b = D.FACE_BY_V[7 - v].n;
  const d = dot(a, b);
  if (Math.abs(d + 1) > 1e-9) { ok = false; out.push('opposite ' + v + '+' + (7-v) + ' dot=' + d); }
}
const camDir = [0, D.CAM_S, D.CAM_C];
for (let v = 1; v <= 6; v++) {
  const q = D.qFinal(v);
  const n = D.qRot(q, D.FACE_BY_V[v].n);
  const up = dot(n, [0,1,0]);
  const cam = dot(n, camDir);
  // no other face may be more upward than the rolled face
  let maxOther = -9;
  for (let w = 1; w <= 6; w++) {
    if (w === v) continue;
    const nw = D.qRot(q, D.FACE_BY_V[w].n);
    maxOther = Math.max(maxOther, dot(nw, [0,1,0]));
  }
  out.push(JSON.stringify({v, up: +up.toFixed(4), cam: +cam.toFixed(4), maxOther: +maxOther.toFixed(4),
    camUp: cam > 0.5, topIsHighest: up > maxOther + 0.1, upGt09: up > 0.9}));
  if (!(up > 0.9)) ok = false;
  if (!(cam > 0.5)) ok = false;
  if (!(up > maxOther + 0.1)) ok = false;
}
// projection sanity: top face center (y=0.5) is drawn above die center at the same x
const p0 = D.camProject(0, 0, 0, 100, 100, 40);
const pTop = D.camProject(0, 0.5, 0.5, 100, 100, 40);
const topAbove = pTop[1] < p0[1];
if (!topAbove) ok = false;
console.log(JSON.stringify({ok, faces: out.map(s => JSON.parse(s)), topAbove}));
process.exit(ok ? 0 : 1);
"""
            tmp = tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False, encoding="utf-8")
            tmp.write(js)
            tmp.close()
            r = subprocess.run([node, tmp.name], capture_output=True, text=True)
            try:
                data = json.loads((r.stdout or "{}").strip().splitlines()[-1])
            except Exception:
                data = {}
            check("Node: qFinal(1..6) 윗면 +Y (dot > 0.9) · 카메라 고도 24° · 윗면이 가장 위 · 반대면 합 7",
                  r.returncode == 0 and data.get("ok") is True, r.stderr.strip()[:300] or json.dumps(data)[:400])
            for f in data.get("faces", []):
                check(f"  face {f['v']}: up={f['up']} cam={f['cam']} (top is highest: {f['topIsHighest']})",
                      f.get("upGt09") and f.get("camUp") and f.get("topIsHighest"))
            os.unlink(tmp.name)
        # syntax check inline scripts + sw.js
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, flags=re.S | re.I)
        ok_all = True
        for i, s in enumerate(scripts):
            p = os.path.join(tempfile.gettempdir(), f"ka_v105_inline_{i}.js")
            open(p, "w", encoding="utf-8").write(s)
            rr = subprocess.run([node, "--check", p], capture_output=True, text=True)
            ok_all = ok_all and rr.returncode == 0
            if rr.returncode != 0:
                print("   syntax error:", rr.stderr[:400])
        rr = subprocess.run([node, "--check", os.path.join(HERE, "sw.js")], capture_output=True, text=True)
        check("node --check: index.html 인라인 스크립트 + sw.js 구문 통과", ok_all and rr.returncode == 0)

    passed = sum(CHECKS)
    print(f"\n{passed}/{len(CHECKS)} PASS")
    sys.exit(0 if passed == len(CHECKS) else 1)


if __name__ == "__main__":
    main()
