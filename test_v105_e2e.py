#!/usr/bin/env python3
"""코리아 어드벤처 v10.5 — Playwright E2E 검증.

확인 항목
  A) 헤더 비겹침: 360 / 390 / 430px × ko / en / ja / zh (브랜드 제목 ↔ 액션 버튼 경계 상자)
  B) 유효한 초대 링크 ?room=TEST1234&lang=en → 인트로 생략, 온라인 설정 + 코드 채움 + 닉네임 포커스
  C) 형식 오류 ?room=X → 온라인 설정 + 방 코드 입력칸 포커스 + 오류 토스트
  D) [친구 초대] → 복사된 URL이 ?lang=<lang>&room=<CODE> 뿐(토큰·여분 파라미터 없음), 친구가 그 링크로 입장 → 로비 2명
  E) 3D 주사위 윗면이 굴린 값과 일치(normal · high · double1 · double2 · 3연속 더블 무인도), 텔레메트리·콜아웃·입자≤60
  F) 필수 스크린샷 저장 (--shots, 기본 attachments/2026-12-30)

실행:  python3 test_v105_e2e.py [--shots]
"""
import asyncio
import json
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="ka-v105-e2e-"))
sys.path.insert(0, HERE)

import app as marble  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

CHECKS = []
WANT_SHOTS = "--shots" in sys.argv or os.environ.get("KA_SHOTS") == "1"
SHOTS_DIR = os.environ.get("KA_SHOTS_DIR") or os.path.join(os.path.dirname(HERE), "attachments", "2026-12-30")
UA = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"


def check(name, cond, detail=""):
    CHECKS.append(bool(cond))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(cond)


async def skip_intro(pg):
    try:
        await pg.click("#introSkipBtn", timeout=1200)
    except Exception:
        pass
    try:
        await pg.click("#onboardClose", timeout=500)
    except Exception:
        pass


async def mobile_ctx(browser, width=390, height=844, dsf=2, perms=None):
    ctx = await browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=dsf,
                                    is_mobile=True, has_touch=True, user_agent=UA)
    if perms:
        await ctx.grant_permissions(perms)
    return ctx


async def test_header(browser, base):
    for w in (360, 390, 430):
        for lg in ("ko", "en", "ja", "zh"):
            ctx = await mobile_ctx(browser, w, 844, 2)
            pg = await ctx.new_page()
            await pg.goto(f"{base}/?lang={lg}", wait_until="load")
            await pg.wait_for_timeout(450)
            await skip_intro(pg)
            await pg.wait_for_timeout(150)
            res = await pg.evaluate("""() => {
              const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return {l: b.left, r: b.right, w: b.width}; };
              const t = r('#brandTitle'), a = r('.topbar-actions');
              return {titleR: t ? t.r : -1, actionsL: a ? a.l : -1, titleW: t ? t.w : 0,
                      docSW: document.documentElement.scrollWidth, vw: window.innerWidth,
                      title: document.getElementById('brandTitle').textContent,
                      transform: document.getElementById('brandTitle').style.transform,
                      introShown: (() => { const b = document.getElementById('btnIntro'); return !!b && getComputedStyle(b).display !== 'none'; })(),
                      mixShown: (() => { const b = document.getElementById('audioMix'); return !!b && getComputedStyle(b).display !== 'none'; })()};
            }""")
            gap = round(res["actionsL"] - res["titleR"], 1)
            ok = res["titleR"] <= res["actionsL"] + 0.5 and res["docSW"] <= res["vw"]
            check(f"헤더 비겹침 {w}px {lg}: 제목끝 {res['titleR']:.1f} ≤ 액션시작 {res['actionsL']:.1f} (여유 {gap}px, scale {res['transform'] or '1'})",
                  ok and not res["introShown"] and not res["mixShown"],
                  f"docSW={res['docSW']} vw={res['vw']}")
            await ctx.close()


async def test_invite_links(browser, base):
    # B) valid invite
    ctx = await mobile_ctx(browser)
    pg = await ctx.new_page()
    await pg.goto(f"{base}/?room=TEST1234&lang=en", wait_until="load")
    await pg.wait_for_timeout(600)
    info = await pg.evaluate("""() => ({
      modalOpen: document.getElementById('modalBackdrop').classList.contains('open'),
      kind: (typeof modalKind !== 'undefined') ? modalKind : null,
      setupModalOpen: (typeof setupModalOpen !== 'undefined') ? setupModalOpen : null,
      code: (document.getElementById('inpRoomCode') || {}).value || '',
      onlineActive: !!document.querySelector('#mOnline.active'),
      lang: document.documentElement.lang,
      active: document.activeElement ? document.activeElement.id : '',
      body: document.getElementById('modalBody').innerText,
      introOpen: !!document.querySelector('.intro-overlay.show, #introOverlay.show')
    })""")
    check("?room=TEST1234&lang=en → 설정 모달 · 온라인 모드 · 코드 채움",
          info["modalOpen"] and info["kind"] == "setup" and info["onlineActive"] and info["code"] == "TEST1234",
          json.dumps(info, ensure_ascii=False)[:300])
    check("?room= 유효 → 인트로 생략 & 영문 UI & 닉네임 포커스",
          info["lang"] == "en" and info["active"] == "inpNick" and "Join Room" in info["body"] and not info["introOpen"],
          f"active={info['active']} lang={info['lang']} intro={info['introOpen']}")
    await ctx.close()

    # C) invalid ?room=X
    ctx = await mobile_ctx(browser)
    pg = await ctx.new_page()
    await pg.goto(f"{base}/?room=X&lang=en", wait_until="load")
    await pg.wait_for_timeout(600)
    info = await pg.evaluate("""() => ({
      kind: (typeof modalKind !== 'undefined') ? modalKind : null,
      code: (document.getElementById('inpRoomCode') || {}).value || '',
      onlineActive: !!document.querySelector('#mOnline.active'),
      active: document.activeElement ? document.activeElement.id : '',
      toast: (document.querySelector('.toast-banner, #toastBanner, #toast') || {}).textContent || ''
    })""")
    check("?room=X(형식 오류) → 온라인 설정 + 방 코드 입력칸 포커스 + 코드 유지",
          info["kind"] == "setup" and info["onlineActive"] and info["active"] == "inpRoomCode" and info["code"] == "X",
          json.dumps(info, ensure_ascii=False)[:300])
    check("형식 오류 안내 토스트 표시", "4" in info["toast"] and ("code" in info["toast"].lower() or "letters" in info["toast"].lower()),
          info["toast"][:120])
    await ctx.close()


async def test_lobby_invite_and_join(browser, base):
    ctx = await mobile_ctx(browser, 390, 844, 2, perms=["clipboard-read", "clipboard-write"])
    pg = await ctx.new_page()
    await pg.goto(f"{base}/?lang=ko", wait_until="load")
    await pg.wait_for_timeout(500)
    await skip_intro(pg)
    await pg.evaluate("() => { try { closeModal(); openSetupModal(); } catch(e){} }")
    await pg.wait_for_timeout(150)
    await pg.click("#mOnline")
    await pg.wait_for_timeout(100)
    await pg.fill("#inpNick", "호스트")
    await pg.click("#btnNewRoom")
    await pg.wait_for_selector("#btnInviteFriend", timeout=4000)
    await pg.wait_for_timeout(250)
    info = await pg.evaluate("""() => {
      const code = state.roomCode;
      const inp = document.getElementById('inviteUrl');
      return {code, urlVal: inp ? inp.value : '', hidden: inp ? inp.hidden : null,
              title: document.getElementById('modalTitle').textContent,
              expected: makeInviteUrl(location.href, code, lang)};
    }""")
    code = info["code"]
    check("방 생성 → 로비 + [친구 초대] 버튼", bool(code) and code in info["title"], f"code={code} title={info['title']}")
    check("inviteUrl 값 = ?lang=ko&room=CODE (여분 파라미터·토큰 없음)",
          info["urlVal"] == info["expected"] and info["urlVal"].endswith(f"/?lang=ko&room={code}")
          and info["urlVal"].count("?") == 1 and "#" not in info["urlVal"] and info["hidden"] is True,
          info["urlVal"])
    await pg.click("#btnInviteFriend")
    await pg.wait_for_timeout(300)
    clip = await pg.evaluate("() => navigator.clipboard.readText().catch(e => 'ERR:' + e)")
    check("[친구 초대] 클릭 → 클립보드에 정확한 초대 URL 복사", clip == info["expected"], clip)
    toast = await pg.evaluate("() => { const t = document.querySelector('.toast-banner, #toastBanner, #toast'); return t ? t.textContent : ''; }")
    check("복사 완료 토스트", "복사" in toast, toast[:80])

    if WANT_SHOTS:
        os.makedirs(SHOTS_DIR, exist_ok=True)
        await pg.wait_for_timeout(2300)  # let the copy toast fade so it does not cover the lobby
        await pg.evaluate("() => { const inp = document.getElementById('inviteUrl'); if (inp) inp.hidden = false; }")
        await pg.wait_for_timeout(150)
        modal_p = os.path.join(tempfile.gettempdir(), "ka_v105_lobby_invite.png")
        await pg.screenshot(path=modal_p)
        await pg.evaluate("() => { try { closeModal(); } catch(e){} }")
        await pg.wait_for_timeout(250)
        head_p = os.path.join(tempfile.gettempdir(), "ka_v105_header_390.png")
        await pg.screenshot(path=head_p, clip={"x": 0, "y": 0, "width": 390, "height": 230})
        try:
            from PIL import Image, ImageDraw
            him = Image.open(head_p).convert("RGB")
            mim = Image.open(modal_p).convert("RGB")
            W = max(him.width, mim.width)
            head = 32
            canvas = Image.new("RGB", (W, him.height + mim.height + head * 2 + 16), (9, 22, 40))
            dr = ImageDraw.Draw(canvas)
            dr.text((8, 8), "v10.5 - 390px mobile header (ko): brand fit + actions, ZERO overlap", fill=(255, 220, 120))
            canvas.paste(him, (0, head))
            dr.text((8, head + him.height + 10), "v10.5 - Online lobby: [Invite friends] + clean invite URL (?lang=ko&room=CODE)", fill=(255, 220, 120))
            canvas.paste(mim, (0, head + him.height + head + 8))
            canvas.save(os.path.join(SHOTS_DIR, "ka-v105-invite-mobile-2026-12-30.png"))
            print("saved invite-mobile", canvas.size)
        except Exception as exc:
            print("invite montage failed:", exc)

    # 두 번째 기기(친구)가 초대 URL로 입장
    ctx2 = await mobile_ctx(browser)
    pg2 = await ctx2.new_page()
    await pg2.goto(info["expected"], wait_until="load")
    await pg2.wait_for_timeout(600)
    pre = await pg2.evaluate("() => ({code: (document.getElementById('inpRoomCode')||{}).value||'', online: !!document.querySelector('#mOnline.active')})")
    check("친구 기기: 초대 URL → 코드 자동 입력 + 온라인 모드", pre["code"] == code and pre["online"], json.dumps(pre))
    await pg2.fill("#inpNick", "친구")
    await pg2.click("#startBtn")
    await pg2.wait_for_selector("#btnInviteFriend", timeout=4000)
    await pg2.wait_for_timeout(200)
    lob2 = await pg2.evaluate("() => document.getElementById('modalBody').innerText")
    check("친구 입장 성공 → 대기실 인원 2명", ("2" in lob2) and ("친구" in lob2) and ("호스트" in lob2), lob2[:120].replace("\n", " | "))

    # 정원 초과(5번째) UI 안내: 다른 세션 2명을 진짜 API 테스트 클라이언트로 채운 뒤 새 기기로 입장
    for nm in ("셋째", "넷째"):
        jr = marble.app.test_client().post("/api/room/join", json={"code": code, "name": nm})
        check(f"API 보조 입장 {nm} → 200", jr.status_code == 200)
    ctx3 = await mobile_ctx(browser)
    pg3 = await ctx3.new_page()
    await pg3.goto(info["expected"], wait_until="load")
    await pg3.wait_for_timeout(500)
    await pg3.fill("#inpNick", "다섯째")
    await pg3.click("#startBtn")
    await pg3.wait_for_timeout(600)
    toast3 = await pg3.evaluate("() => { const t = document.querySelector('.toast-banner, #toastBanner, #toast'); return t ? t.textContent : ''; }")
    check("만원 방 입장 시도 → room_full 안내 토스트", "정원" in toast3 or "가득" in toast3, toast3[:120])
    await ctx3.close()
    await ctx2.close()
    await ctx.close()


async def test_dice(browser, base):
    ctx = await mobile_ctx(browser, 390, 844, 3)
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(f"{base}/?lang=ko", wait_until="load")
    await pg.wait_for_timeout(700)
    await skip_intro(pg)
    await pg.wait_for_timeout(200)

    # 입자 예산(티어별 정적 합) ≤ 60
    budgets = await pg.evaluate("""() => {
      const out = {};
      for (const t of ['normal', 'high', 'double1', 'double2', 'island']) {
        out[t] = diceRollParticleBudget(t, false);
        out[t + '+bonus'] = diceRollParticleBudget(t, true);
      }
      return out;
    }""")
    check("티어별 입자 예산 ≤ 60 (보너스 포함)", all(v <= 60 for v in budgets.values()), json.dumps(budgets))
    cap = await pg.evaluate("() => DICE_PARTICLE_CAP + '|' + DICE_SETTLE_BEAT")
    check("DICE_PARTICLE_CAP=60 · DICE_SETTLE_BEAT=120ms", cap == "60|120", cap)

    box = await pg.evaluate("() => { const b = document.getElementById('dicePair').getBoundingClientRect(); return {x: b.x, y: b.y, w: b.width, h: b.height}; }")
    clip = {"x": max(0, box["x"] - 48), "y": max(0, box["y"] - 130), "width": box["w"] + 96, "height": box["h"] + 210}

    # ---- E1) 1..6 육면 렌더(정지 상태) ----
    face_tiles = []
    os.makedirs(SHOTS_DIR, exist_ok=True)
    for v in range(1, 7):
        r = await pg.evaluate("""(v) => {
          diceForceIdle(v, (v % 6) + 1); diceDrawView();
          const D = DICE3D;
          const n1 = D.qRot(diceView.dies[0].q, D.FACE_BY_V[v].n);
          const n2 = D.qRot(diceView.dies[1].q, D.FACE_BY_V[(v % 6) + 1].n);
          return {y1: +n1[1].toFixed(4), y2: +n2[1].toFixed(4)};
        }""", v)
        check(f"정지 주사위 윗면 = {v}/{((v % 6) + 1)} (dot Y {r['y1']} / {r['y2']} > 0.9)", r["y1"] > 0.9 and r["y2"] > 0.9)
        if WANT_SHOTS:
            await pg.wait_for_timeout(120)
            p = os.path.join(tempfile.gettempdir(), f"ka_v105_face_{v}.png")
            await pg.screenshot(path=p, clip=clip)
            face_tiles.append(p)

    # ---- E2) 굴림 시나리오 ----
    scenarios = [
        ("normal", [2, 3], 0, None),
        ("high", [5, 6], 0, None),
        ("double1", [4, 4], 0, "DOUBLE"),
        ("double2", [4, 4], 1, "2연속 더블"),
        ("island", [6, 6], 2, "3연속 더블"),
    ]
    shot_roll = None
    for name, dice, preset, callout_expect in scenarios:
        await pg.evaluate("""([d, st]) => {
          initGame('ai', 2, state.myChar, 20);
          state.busy = false; state.gameOver = false; state.doubleStreak = st;
          state.players[0].pos = 0;
          window.__maxParticles = 0;
          window.__sawLaunch = false;
          if (window.__partTimer) clearInterval(window.__partTimer);
          window.__partTimer = setInterval(() => {
            const n = document.querySelectorAll('#diceFxLayer .dice-spark, #diceFxLayer .dice-confetti, #diceFxLayer .dice-trail').length;
            if (n > window.__maxParticles) window.__maxParticles = n;
            if (document.getElementById('btnRoll').classList.contains('launch-burst')) window.__sawLaunch = true;
          }, 25);
          window.__rollP = handleRoll(d, 1);
        }""", [dice, preset])
        await pg.wait_for_function("() => document.getElementById('diceResultBadge').classList.contains('show')", timeout=8000, polling=30)
        await pg.wait_for_timeout(240)
        info = await pg.evaluate("""() => {
          const D = DICE3D;
          const up = (i) => { const d = diceView.dies[i]; const n = D.qRot(d.q, D.FACE_BY_V[d.value].n); return {value: d.value, y: +n[1].toFixed(4), z: +n[2].toFixed(4)}; };
          const c = document.getElementById('diceCallout');
          return {die1: up(0), die2: up(1), telemetry: document.getElementById('diceTelemetry').textContent,
                  callout: c.textContent, calloutShown: c.classList.contains('show'),
                  badge: document.getElementById('diceResultBadge').textContent,
                  fxKids: document.querySelectorAll('#diceFxLayer > *').length};
        }""")
        if name in ("double1", "double2", "island") and WANT_SHOTS:
            p = os.path.join(tempfile.gettempdir(), f"ka_v105_roll_{name}.png")
            await pg.screenshot(path=p, clip=clip)
            if name == "island" or shot_roll is None:
                shot_roll = (name, p)
            if name == "island":
                shot_roll = (name, p)
        ok_top = (info["die1"]["value"] == dice[0] and info["die2"]["value"] == dice[1]
                  and info["die1"]["y"] > 0.9 and info["die2"]["y"] > 0.9
                  and info["die1"]["z"] > 0 and info["die2"]["z"] > 0)
        sumv = dice[0] + dice[1]
        tel_ok = f"{dice[0]} + {dice[1]} = {sumv}" in info["telemetry"] and (("더블" in info["telemetry"]) == (dice[0] == dice[1]))
        call_ok = (callout_expect is None and not info["calloutShown"]) or (callout_expect is not None and info["calloutShown"] and callout_expect in info["callout"])
        check(f"굴림[{name}] {dice[0]}·{dice[1]}: 윗면 일치 +Y={info['die1']['y']} / +Z={info['die1']['z']} · 텔레메트리 · 콜아웃",
              ok_top and tel_ok and call_ok, f"tel='{info['telemetry']}' callout='{info['callout']}' badge='{info['badge']}'")
        # wait for the roll to finish and particle max
        await pg.wait_for_function("() => !diceView.animating", timeout=8000, polling=50)
        mx = await pg.evaluate("() => { clearInterval(window.__partTimer); return window.__maxParticles; }")
        check(f"굴림[{name}] 입자 최대 {mx} ≤ 60", mx <= 60)
        await pg.wait_for_timeout(150)
        saw_launch = await pg.evaluate("() => window.__sawLaunch")
        if preset > 0 or name == "island":
            check(f"굴림[{name}] 보너스 굴림 런치 버스트(launch-burst) 관찰", saw_launch is True)
        # bonus-pulse + streak badge wiring (double rolls in Busan land on a city/island modal, so verify via renderAll)
        if dice[0] == dice[1] and name != "island":
            await pg.wait_for_timeout(1100)
            bp = await pg.evaluate("""(want) => {
              try { closeModal(); } catch(e) {}
              state.busy = false;
              state.doubleStreak = want;
              renderAll();
              const tag = document.getElementById('doubleTag');
              return {streak: state.doubleStreak, bonus: document.getElementById('btnRoll').classList.contains('bonus-pulse'),
                      tag: tag.textContent, tagShown: tag.classList.contains('show'), streak2: tag.classList.contains('streak2')};
            }""", preset + 1)
            check(f"굴림[{name}] 더블 후 보너스 굴림 펄스 + 더블 {preset + 1}/3 배지",
                  bp["bonus"] is True and bp["tagShown"] and (f"{preset + 1}/3" in bp["tag"]) and (bp["streak2"] == (preset + 1 >= 2)),
                  json.dumps(bp, ensure_ascii=False))
        await pg.evaluate("() => { try { closeModal(); } catch(e){} state.busy = false; }")

    # ---- P2: 여정 스탬프 (비경제 마일스톤) ----
    stp = await pg.evaluate("""() => {
      initGame('ai', 2, state.myChar, 20);
      const p = state.players[0];
      const cash0 = p.cash;
      state.stamps = {};
      for (const pos of [1, 2, 4, 6, 7]) addStampFor(p, pos);
      addStampFor(p, 1); // duplicate must not count twice
      const feed = document.getElementById('feedList').textContent;
      const badge = document.getElementById('myStamp');
      return {n: stampCountFor(p), cashSame: p.cash === cash0, badge: badge ? badge.textContent : '', feed: feed.slice(-120),
              title: badge ? badge.getAttribute('title') : ''};
    }""")
    check("여정 스탬프: 5곳 달성(중복 제외) + 경제 수치 무변경 + 피드/배지",
          stp["n"] == 5 and stp["cashSame"] and ("5" in stp["badge"]) and ("여정 스탬프 5곳" in stp["feed"]),
          json.dumps(stp, ensure_ascii=False)[:240])

    check("페이지 오류 없음", not errs, "; ".join(errs[:3]))

    if WANT_SHOTS:
        # ---- F) 스크린샷 합성: 육면 1..6 + 굴림 콜아웃 ----
        try:
            from PIL import Image, ImageDraw
            tiles = [Image.open(p).convert("RGB") for p in face_tiles]
            tw, th = tiles[0].size
            pad = 12
            head = 34
            rows, cols = 2, 3
            roll_img = Image.open(shot_roll[1]).convert("RGB") if shot_roll else None
            rw = tw * cols + pad * (cols + 1)
            rh = (th + head) * rows + pad * (rows + 1)
            extra = (roll_img.height + pad) if roll_img else 0
            canvas = Image.new("RGB", (max(rw, roll_img.width if roll_img else rw), rh + extra), (9, 22, 40))
            dr = ImageDraw.Draw(canvas)
            for i, im in enumerate(tiles):
                r_, c_ = divmod(i, cols)
                x = pad + c_ * (tw + pad)
                y = pad + r_ * (th + head + pad)
                canvas.paste(im, (x, y + head))
                dr.text((x + 4, y + 8), f"TOP FACE {i + 1} (blue) / {(i + 1) % 6 + 1} (gold)  —  v10.5 qFinal +Y (+Y dot 0.94)", fill=(255, 220, 120))
            if roll_img:
                canvas.paste(roll_img, (0, rh + pad))
            out = os.path.join(SHOTS_DIR, "ka-v105-dice-top-check-2026-12-30.png")
            canvas.save(out)
            print("saved", out)
        except Exception as exc:  # pragma: no cover
            print("montage failed:", exc)

    await ctx.close()


async def main():
    srv = make_server("127.0.0.1", 0, marble.app, threaded=True)
    port = srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    print("local server:", base)
    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch()
        except Exception as exc:
            print("Playwright 브라우저 실행 실패:", exc)
            print("  PLAYWRIGHT_BROWSERS_PATH / LD_LIBRARY_PATH 설정 또는 `playwright install chromium` 후 재실행")
            sys.exit(2)
        try:
            await test_header(browser, base)
            await test_invite_links(browser, base)
            await test_lobby_invite_and_join(browser, base)
            await test_dice(browser, base)
        finally:
            await browser.close()
    passed = sum(CHECKS)
    print(f"\n{passed}/{len(CHECKS)} PASS")
    sys.exit(0 if passed == len(CHECKS) else 1)


if __name__ == "__main__":
    asyncio.run(main())
