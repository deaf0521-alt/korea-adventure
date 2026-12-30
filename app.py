import copy
import hashlib
import hmac
import json
import mimetypes
import os
import random
import sqlite3
import secrets
from pathlib import Path
from flask import Flask, jsonify, request, session, send_from_directory

from city_tiles import CITY_TILES, CITY_NAMES

# 일부 런타임 mimetypes DB에 webp가 없어 octet-stream으로 서빙되는 것을 막는다
mimetypes.add_type("image/webp", ".webp")

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", str(ROOT / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
app = Flask(__name__, static_folder=None)
_secret = os.environ.get("SECRET_KEY")
if not _secret:
    secret_path = DATA_DIR / ".session-key"
    try:
        fd = os.open(secret_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    _secret = secret_path.read_text().strip()
app.secret_key = _secret
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
                  MAX_CONTENT_LENGTH=16384)

@app.get("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.get("/index.html")
def index_html():
    return send_from_directory(ROOT, "index.html")

@app.get("/manifest.json")
def manifest():
    resp = send_from_directory(ROOT, "manifest.json", mimetype="application/manifest+json")
    resp.headers["Cache-Control"] = "no-cache, must-revalidate"
    return resp


@app.get("/sw.js")
def service_worker():
    # PWA service worker: must be served from the root scope with no HTTP caching.
    resp = send_from_directory(ROOT, "sw.js", mimetype="application/javascript")
    resp.headers["Content-Type"] = "application/javascript; charset=utf-8"
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return resp


@app.get("/healthz")
def healthz():
    return jsonify(ok=True, app="korea-adventure")

@app.get("/assets/<path:name>")
def assets(name):
    return send_from_directory(ROOT / "assets", name)

@app.get("/chars/<path:name>")
def chars(name):
    return send_from_directory(ROOT / "chars", name)

DB_PATH = str(DATA_DIR / "busan_marble.db")

LANGS = ["ko", "en", "ja", "zh"]
CITY_IDS = list(CITY_TILES.keys())
PLAYER_COLORS = ["#ff4757", "#1e90ff", "#2ed573", "#ffa502"]
SEA_IDS = [5, 7, 10, 13, 22, 25, 28, 29, 31]

CHARS = [
    {"id": "boogi", "icon": "🐦", "short": ["부기", "Bugi", "プギ", "布吉"], "passive": {"startBonus": 5}},
    {"id": "bukangi", "icon": "🦈", "short": ["부캉이", "Bukangi", "ブカンイ", "布坎吉"], "passive": {"doubleBonus": 10}},
    {"id": "sunny", "icon": "☀️", "short": ["써니", "Sunny", "サニー", "桑尼"], "passive": {"seaTollMult": 1.25}},
    {"id": "mori", "icon": "🌊", "short": ["모리", "Mori", "モリ", "莫里"], "passive": {"festivalBonus": 15}},
    {"id": "jagalchi", "icon": "🐟", "short": ["아지매", "Ajimae", "アジメ", "阿姨"], "passive": {"takeoverMult": 0.85}},
    {"id": "haechi", "icon": "🦁", "short": ["해치", "Haechi", "ヘチ", "獬豸"], "passive": {"buildMult": 0.85}},
    {"id": "kkumdori", "icon": "🌟", "short": ["꿈돌이", "Kkumdori", "クムドリ", "梦想小子"], "passive": {"chanceBonus": 20}},
    {"id": "dodalssu", "icon": "🍎", "short": ["도달쑤", "Dodalssu", "ドダルス", "道达苏"], "passive": {"turnFlat": 3}},
    {"id": "jeonju", "icon": "🏮", "short": ["한옥이", "Hanoki", "ハノギ", "韩屋小子"], "passive": {"buyMult": 0.9}},
    {"id": "jeju", "icon": "🍊", "short": ["돌이&소리", "Dol-i & Sori", "トルイ＆ソリ", "石儿与松儿"], "passive": {"islandBailMult": 0.5}},
    {"id": "gyeongju", "icon": "🏛️", "short": ["금이&관이", "Geum-i & Gwan-i", "クミ＆グァニ", "金儿与官儿"], "passive": {"salaryMult": 1.3}},
    {"id": "gangneung", "icon": "☕", "short": ["솔향이", "Solhyangi", "ソルヒャンイ", "松香儿"], "passive": {"resortTollMult": 1.25}},
    {"id": "yeosu", "icon": "🚢", "short": ["오동이", "Odongi", "オドンイ", "梧桐儿"], "passive": {"islandTurnReduce": 1}},
    {"id": "incheon", "icon": "✈️", "short": ["버미&애이니", "Beomi & Aini", "ボミ＆エイニ", "波米与爱妮"], "passive": {"airportBonus": 15}},
    {"id": "sokcho", "icon": "🦑", "short": ["오징이", "Ojingi", "オジンイ", "鱿鱼小子"], "passive": {"tollPaidMult": 0.85}},
    {"id": "gwangju", "icon": "🌟", "short": ["빛돌이", "Bitdori", "ピットリ", "光儿"], "passive": {"turnFlat": 5}},
    {"id": "suwon", "icon": "🏯", "short": ["수원이", "Suwoni", "スウォニ", "秀原儿"], "passive": {"upgradeMult": 0.8}},
    {"id": "ulsan", "icon": "🐋", "short": ["해울이", "Haeuli", "ヘウリ", "海蔚儿"], "passive": {"seaTollMult": 1.2}},
    {"id": "chuncheon", "icon": "🛶", "short": ["호반이", "Hobani", "ホバンイ", "湖畔儿"], "passive": {"startCash": 60}},
    {"id": "andong", "icon": "🎭", "short": ["하회탈이", "Hahoetal", "ハフェタル", "河回假面"], "passive": {"takeoverMult": 0.9}},
    {"id": "tongyeong", "icon": "⚓", "short": ["동피랑이", "Dongpirangi", "トンピランイ", "东皮郎儿"], "passive": {"festivalBonus": 20}},
    {"id": "geoje", "icon": "🏝️", "short": ["바다이", "Badai", "バダイ", "大海儿"], "passive": {"islandEscapeBonus": 25}},
    {"id": "pohang", "icon": "🌅", "short": ["불빛이", "Bulbichi", "プルビチ", "火光儿"], "passive": {"doubleBonus": 15}},
    {"id": "mokpo", "icon": "🚢", "short": ["유달이", "Yudali", "ユダルイ", "儒达儿"], "passive": {"startBonus": 8}},
    {"id": "suncheon", "icon": "🌿", "short": ["갈대이", "Galdaei", "カルデイ", "芦苇儿"], "passive": {"taxMult": 0.7}},
    {"id": "buyeo", "icon": "🏺", "short": ["백제이", "Baekjei", "ペクチェイ", "百济儿"], "passive": {"buildMult": 0.9}},
    {"id": "gongju", "icon": "🐻", "short": ["곰돌이", "Gomdoli", "コムドリ", "小熊儿"], "passive": {"startAngel": True}},
    {"id": "danyang", "icon": "⛰️", "short": ["고수이", "Gosui", "コスイ", "仙人儿"], "passive": {"chanceBonus": 15}},
    {"id": "jecheon", "icon": "🌼", "short": ["약초이", "Yakchoi", "ヤクチョイ", "草药儿"], "passive": {"landmarkTollMult": 1.25}},
    {"id": "wonju", "icon": "📜", "short": ["한지이", "Hanji", "ハンジイ", "韩纸儿"], "passive": {"chanceBonus": 25}},
    {"id": "yangyang", "icon": "🏄", "short": ["서핑이", "Surfi", "サーフィン", "冲浪儿"], "passive": {"seaTollMult": 1.15}},
    {"id": "namhae", "icon": "🏖️", "short": ["보리암이", "Boriami", "ポリアムイ", "菩提庵儿"], "passive": {"islandBailMult": 0.75}},
    {"id": "jinju", "icon": "🏰", "short": ["남강이", "Namgangi", "ナムガンイ", "南江儿"], "passive": {"cityTollMult": 1.1}},
    {"id": "changwon", "icon": "🌺", "short": ["불꽃이", "Fireworks", "花火", "烟花儿"], "passive": {"doubleBonus": 8}},
]
CHAR_IDS = [c["id"] for c in CHARS]
CHAR_MAP = {c["id"]: c for c in CHARS}
ROUND_OPTIONS = (10, 15, 20, 30, 0)  # 0 = unlimited
ZONE_SUM_WEIGHTS = {
    "low": {2: 5, 3: 5, 4: 5, 5: 5, 6: 1.5, 7: 0.8, 8: 0.4, 9: 0.15, 10: 0.1, 11: 0.05, 12: 0.02},
    "mid": {2: 0.15, 3: 0.4, 4: 0.8, 5: 1.5, 6: 5, 7: 5, 8: 5, 9: 1.5, 10: 0.8, 11: 0.4, 12: 0.15},
    "high": {2: 0.02, 3: 0.05, 4: 0.1, 5: 0.15, 6: 0.4, 7: 0.8, 8: 1.5, 9: 5, 10: 5, 11: 5, 12: 5},
}
ZONES = ("low", "mid", "high", "golden")


def passive_of(p):
    c = CHAR_MAP.get(p.get("char")) or {}
    return c.get("passive") or {}


def pv(p, key, default=0):
    v = passive_of(p).get(key)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    return default


def island_bail_cost(p):
    return max(1, round(20 * pv(p, "islandBailMult", 1)))


def island_turns_for(p):
    return max(1, 3 - pv(p, "islandTurnReduce", 0))


def salary_for(p):
    return round(30 * pv(p, "salaryMult", 1))


def tax_mult_for(p):
    return pv(p, "taxMult", 1) or 1


def roll_dice_for_zone(zone):
    """Gauge-stop zone dice: low 2-5 / mid 6-8 / high 9-12 / golden double zone."""
    if zone == "golden":
        if random.random() < 0.55:
            d = random.randint(1, 6)
            return d, d
        return random.randint(1, 6), random.randint(1, 6)
    w = ZONE_SUM_WEIGHTS.get(zone)
    if not w:
        return random.randint(1, 6), random.randint(1, 6)
    outcomes = []
    total = 0.0
    for a in range(1, 7):
        for b in range(1, 7):
            wt = w.get(a + b, 0.01)
            outcomes.append((a, b, wt))
            total += wt
    r = random.random() * total
    for a, b, wt in outcomes:
        r -= wt
        if r <= 0:
            return a, b
    return outcomes[-1][0], outcomes[-1][1]

LOG = {
    "room_open": ["🎮 온라인 방이 열렸습니다! (최대 4명 참가 가능)", "🎮 Online room opened! (up to 4 players)",
                  "🎮 オンラインルームが開きました！（最大4人）", "🎮 联机房间已开启！（最多4人）"],
    "room_open_last": ["🎮 온라인 방이 열렸습니다! 친구를 초대하거나 시작하세요.", "🎮 Online room opened! Invite friends or start.",
                       "🎮 オンラインルームが開きました！友達を招待するか開始してください。", "🎮 联机房间已开启！邀请好友或开始游戏。"],
    "joined": ["👋 {icon} {name}님이 입장했습니다! ({n}/4)", "👋 {icon} {name} joined! ({n}/4)",
               "👋 {icon} {name}さんが参加しました！（{n}/4）", "👋 {icon} {name} 加入了！（{n}/4）"],
    "start_game": ["🎲 {n}인 {city} 코리아 어드벤처 시작!", "🎲 {n}-player {city} Korea Adventure started!",
                   "🎲 {n}人 {city}コリア・アドベンチャー開始！", "🎲 {n}人 {city}韩国大冒险开始！"],
    "dice_roll": ["{icon} {name}: 주사위 {d1}+{d2}={steps}칸{dbl}", "{icon} {name}: Dice {d1}+{d2}={steps} steps{dbl}",
                  "{icon} {name}: サイコロ {d1}+{d2}={steps}マス{dbl}", "{icon} {name}: 骰子 {d1}+{d2}={steps}格{dbl}"],
    "dbl_tag": [" (DOUBLE!)", " (DOUBLE!)", "（ダブル！）", "（双骰！）"],
    "pass_start": ["🚉 {icon} {name}: {start} 통과 +{x}", "🚉 {icon} {name}: Passed {start} +{x}",
                   "🚉 {icon} {name}: {start}通過 +{x}", "🚉 {icon} {name}: 经过{start} +{x}"],
    "island_esc_double": ["🎲 {icon} {name}: 더블({d1}+{d2})로 무인도 탈출!", "🎲 {icon} {name}: Escaped island with double ({d1}+{d2})!",
                          "🎲 {icon} {name}: ダブル({d1}+{d2})で無人島脱出！", "🎲 {icon} {name}: 双骰({d1}+{d2})逃出无人岛！"],
    "island_pay": ["🏝️ {icon} {name}: {x} 내고 무인도 탈출!", "🏝️ {icon} {name}: Paid {x} to leave the island!",
                   "🏝️ {icon} {name}: {x}を払って無人島脱出！", "🏝️ {icon} {name}: 支付{x}离开无人岛！"],
    "island_rest": ["🏝️ {icon} {name}: 무인도 휴식 ({n}턴 남음)", "🏝️ {icon} {name}: Resting on island ({n} turns left)",
                    "🏝️ {icon} {name}: 無人島で休憩（残り{n}ターン）", "🏝️ {icon} {name}: 无人岛休息（剩{n}回合）"],
    "triple_double": ["🏝️ {icon} {name}: 3연속 더블로 무인도 직행!", "🏝️ {icon} {name}: 3 doubles in a row → island!",
                      "🏝️ {icon} {name}: 3連続ダブルで無人島直行！", "🏝️ {icon} {name}: 连续3次双骰直达无人岛！"],
    "airport_arrive": ["✈️ {icon} {name}: {airport} 도착! 다음 턴 원하는 곳으로 직행!", "✈️ {icon} {name}: Reached {airport}! Next turn fly anywhere!",
                       "✈️ {icon} {name}: {airport}到着！次のターン好きな場所へ！", "✈️ {icon} {name}: 到达{airport}！下回合飞往任意地点！"],
    "island_arrive": ["🏝️ {icon} {name}: 무인도 도착! 3턴 휴식.", "🏝️ {icon} {name}: Reached the island! Rest 3 turns.",
                      "🏝️ {icon} {name}: 無人島到着！3ターン休憩。", "🏝️ {icon} {name}: 到达无人岛！休息3回合。"],
    "festival_ai": ["🎆 {icon} {name}: {tile} 통행료 {mult}배 축제!", "🎆 {icon} {name}: {tile} toll x{mult} festival!",
                    "🎆 {icon} {name}: {tile} 通行料{mult}倍のお祭り！", "🎆 {icon} {name}: {tile} 通行费{mult}倍庆典！"],
    "festival_pick": ["🎆 {name}님, 축제를 열 내 도시를 탭하세요!", "🎆 {name}, tap one of your cities for the festival!",
                      "🎆 {name}さん、お祭りを開く自分の街をタップ！", "🎆 {name}，点击要举办庆典的自己的城市！"],
    "festival_none": ["🎆 {icon} {name}: {festival} 도착 (보유 도시 없음)", "🎆 {icon} {name}: Reached {festival} (no cities owned)",
                      "🎆 {icon} {name}: {festival}到着（所有都市なし）", "🎆 {icon} {name}: 到达{festival}（没有城市）"],
    "tax_reason": ["국세청 세금", "Tax office", "国税庁の税金", "国税厅税金"],
    "toll_reason": ["{tile} 통행료", "{tile} toll", "{tile} 通行料", "{tile} 通行费"],
    "storm_reason": ["태풍 수리비", "Typhoon repair", "台風修理費", "台风维修费"],
    "chance_angel": ["👼 {icon} {name}: 천사 카드 획득! (통행료 1회 면제)", "👼 {icon} {name}: Angel card! (next toll waived)",
                     "👼 {icon} {name}: 天使カード獲得！（通行料1回免除）", "👼 {icon} {name}: 获得天使卡！（下次通行费免一次）"],
    "chance_grant": ["💰 {icon} {name}: {city} 지원금 +{x}!", "💰 {icon} {name}: {city} grant +{x}!",
                     "💰 {icon} {name}: {city}支援金 +{x}！", "💰 {icon} {name}: {city}补贴 +{x}！"],
    "chance_bonus": ["🎁 {icon} {name}: {city} 불꽃 보너스 +{x}!", "🎁 {icon} {name}: {city} fireworks bonus +{x}!",
                     "🎁 {icon} {name}: {city}花火ボーナス +{x}！", "🎁 {icon} {name}: {city}烟花奖励 +{x}！"],
    "chance_airport": ["✈️ {icon} {name}: {airport} 초대권으로 이동!", "✈️ {icon} {name}: Moved by {airport} ticket!",
                       "✈️ {icon} {name}: {airport}招待券で移動！", "✈️ {icon} {name}: 凭{airport}邀请券移动！"],
    "chance_storm": ["🌪️ {icon} {name}: 태풍 수리비 -{x}!", "🌪️ {icon} {name}: Typhoon repair -{x}!",
                     "🌪️ {icon} {name}: 台風修理費 -{x}！", "🌪️ {icon} {name}: 台风维修费 -{x}！"],
    "buy": ["🏠 {icon} {name}: {tile} 구매 (-{cost})", "🏠 {icon} {name}: Bought {tile} (-{cost})",
            "🏠 {icon} {name}: {tile}購入（-{cost}）", "🏠 {icon} {name}: 购入{tile}（-{cost}）"],
    "upgrade": ["🏗️ {icon} {name}: {tile} 업그레이드! (-{cost})", "🏗️ {icon} {name}: Upgraded {tile}! (-{cost})",
                "🏗️ {icon} {name}: {tile}アップグレード！（-{cost}）", "🏗️ {icon} {name}: 升级{tile}！（-{cost}）"],
    "takeover": ["⚡ {icon} {name}: {tile} 인수 성공! (-{cost})", "⚡ {icon} {name}: Took over {tile}! (-{cost})",
                 "⚡ {icon} {name}: {tile}買収成功！（-{cost}）", "⚡ {icon} {name}: 成功收购{tile}！（-{cost}）"],
    "toll": ["💸 {icon} {name} → {to} {reason} {x}", "💸 {icon} {name} → {to}: paid {reason} {x}",
             "💸 {icon} {name} → {to} {reason} {x}", "💸 {icon} {name} → {to} 支付{reason} {x}"],
    "bank": ["은행", "Bank", "銀行", "银行"],
    "angel_waive": ["👼 {icon} {name}: 천사 카드로 {tile} 통행료 {toll} 면제!", "👼 {icon} {name}: Angel card waived {tile} toll {toll}!",
                    "👼 {icon} {name}: 天使カードで{tile}通行料{toll}免除！", "👼 {icon} {name}: 天使卡免除{tile}通行费{toll}！"],
    "emergency_sell": ["{icon} {name}: {tile} 긴급 매각 (+{x})", "{icon} {name}: Emergency sold {tile} (+{x})",
                       "{icon} {name}: {tile}を緊急売却（+{x}）", "{icon} {name}: 紧急出售{tile}（+{x}）"],
    "bankrupt": ["💥 {icon} {name} 파산!", "💥 {icon} {name} is bankrupt!", "💥 {icon} {name}破産！", "💥 {icon} {name} 破产！"],
    "airport_pick": ["✈️ {name}님, 이동할 칸을 탭하세요!", "✈️ {name}, tap a tile to fly to!",
                     "✈️ {name}さん、移動先のマスをタップ！", "✈️ {name}，点击要前往的格子！"],
    "skill_boogi": ["🚉 {icon} {name}: 부기 보너스! {start} +{x}", "🚉 {icon} {name}: Bugi bonus! {start} +{x}",
                    "🚉 {icon} {name}: プギボーナス！{start} +{x}", "🚉 {icon} {name}: 布吉奖励！{start} +{x}"],
    "skill_bukangi": ["🦈 {icon} {name}: 부캉이 더블 보너스 +{x}", "🦈 {icon} {name}: Bukangi double bonus +{x}",
                      "🦈 {icon} {name}: ブカンイダブルボーナス +{x}", "🦈 {icon} {name}: 布坎吉双骰奖励 +{x}"],
    "skill_mori": ["💧 {icon} {name}: 모리 축제 지원금 +{x}", "💧 {icon} {name}: Mori festival grant +{x}",
                   "💧 {icon} {name}: モリお祭り支援金 +{x}", "💧 {icon} {name}: 莫里庆典补贴 +{x}"],
    "skill_dodalssu": ["🏦 {icon} {name}: 도달쑤 턴 이자 +{x}", "🏦 {icon} {name}: Dodalssu turn interest +{x}",
                       "🏦 {icon} {name}: ドダルス ターン利息 +{x}", "🏦 {icon} {name}: 道达苏回合利息 +{x}"],
    "skill_kkumdori": ["🌟 {icon} {name}: 꿈돌이 찬스 보너스 +{x}", "🌟 {icon} {name}: Kkumdori chance bonus +{x}",
                       "🌟 {icon} {name}: クムドリチャンスボーナス +{x}", "🌟 {icon} {name}: 梦想小子机会奖励 +{x}"],
    "win_last": ["🏆 최후의 승자 (상대 파산)!", "🏆 Last one standing (rivals bankrupt)!",
                 "🏆 最後の勝者（相手が破産）！", "🏆 最后的赢家（对手破产）！"],
    "win_color": ["🎨 트리플 컬러 독점 승리!", "🎨 Triple Color Monopoly Victory!",
                  "🎨 トリプルカラー独占勝利！", "🎨 三色垄断胜利！"],
    "win_resort": ["🌊 {city} 관광지 독점 승리!", "🌊 {city} Resort Monopoly Victory!",
                   "🌊 {city}観光地独占勝利！", "🌊 {city}景点垄断胜利！"],
    "win_line": ["🛣️ 한 줄(라인) 독점 승리!", "🛣️ Line Monopoly Victory!",
                 "🛣️ 1ライン独占勝利！", "🛣️ 一线垄断胜利！"],
    "win_round": ["⏱️ {n}라운드 종료! 최고 자산가 승리!", "⏱️ {n} rounds over! Richest player wins!",
                  "⏱️ {n}ラウンド終了！最高資産家の勝利！", "⏱️ {n}回合结束！最高资产者获胜！"],
    "skill_start": ["🚉 {icon} {name}: 출발지 보너스! {start} +{x}", "🚉 {icon} {name}: Start bonus! {start} +{x}",
                    "🚉 {icon} {name}: スタートボーナス！{start} +{x}", "🚉 {icon} {name}: 起点奖励！{start} +{x}"],
    "skill_double": ["🎲 {icon} {name}: 더블 보너스 +{x}", "🎲 {icon} {name}: Double bonus +{x}",
                     "🎲 {icon} {name}: ダブルボーナス +{x}", "🎲 {icon} {name}: 双骰奖励 +{x}"],
    "skill_festival": ["🎆 {icon} {name}: 축제 지원금 +{x}", "🎆 {icon} {name}: Festival grant +{x}",
                       "🎆 {icon} {name}: お祭り支援金 +{x}", "🎆 {icon} {name}: 庆典补贴 +{x}"],
    "skill_chance": ["🌟 {icon} {name}: 찬스 보너스 +{x}", "🌟 {icon} {name}: Chance bonus +{x}",
                     "🌟 {icon} {name}: チャンスボーナス +{x}", "🌟 {icon} {name}: 机会奖励 +{x}"],
    "skill_turn": ["🏦 {icon} {name}: 턴 이자 +{x}", "🏦 {icon} {name}: Turn interest +{x}",
                   "🏦 {icon} {name}: ターン利息 +{x}", "🏦 {icon} {name}: 回合利息 +{x}"],
    "skill_airport": ["✈️ {icon} {name}: 공항 도착 보너스 +{x}", "✈️ {icon} {name}: Airport arrival bonus +{x}",
                      "✈️ {icon} {name}: 空港到着ボーナス +{x}", "✈️ {icon} {name}: 到达机场奖励 +{x}"],
    "skill_island_escape": ["🏝️ {icon} {name}: 무인도 더블 탈출 보너스 +{x}", "🏝️ {icon} {name}: Island double-escape bonus +{x}",
                            "🏝️ {icon} {name}: 無人島ダブル脱出ボーナス +{x}", "🏝️ {icon} {name}: 无人岛双骰逃出奖励 +{x}"],
    "bail_ask": ["🏝️ {icon} {name}: 보석금 {x}을 내고 무인도에서 탈출할까요?", "🏝️ {icon} {name}: Pay {x} bail to escape the island?",
                 "🏝️ {icon} {name}: 保釈金{x}を払って無人島を脱出しますか？", "🏝️ {icon} {name}: 支付{x}保释金离开无人岛吗？"],
}


def li(lang):
    return LANGS.index(lang) if lang in LANGS else 0


def tname(t, lang):
    names = t.get("name")
    if isinstance(names, list):
        return names[li(lang)].replace("\n", " ")
    return str(names or "").replace("\n", " ")


def L(st, key, **kw):
    s = LOG[key][li(st.get("lang", "ko"))]
    if kw:
        s = s.format(**kw)
    return s


def get_db(write=True):
    conn = sqlite3.connect(DB_PATH, timeout=8)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS rooms (code TEXT PRIMARY KEY, state_json TEXT NOT NULL, ver INTEGER NOT NULL DEFAULT 1)"
    )
    # Serialize room mutations within a transaction.
    if write:
        conn.execute("BEGIN IMMEDIATE")
    return conn


def get_user_id():
    # X-User is client-controlled: trust it only behind a gateway that sets it (ALLOW_X_USER=1).
    if os.environ.get("ALLOW_X_USER") == "1":
        hdr = (request.headers.get("X-User") or "").strip()
        if hdr:
            return hdr
    if "player_id" not in session:
        session["player_id"] = secrets.token_urlsafe(24)
    return session["player_id"]


def public_id(code, uid):
    """Per-room opaque id. The real uid is a credential and never leaves the server."""
    if not uid or str(uid).startswith("ai-"):
        return uid
    key = str(app.secret_key).encode()
    return "p-" + hmac.new(key, f"{code}:{uid}".encode(), hashlib.sha256).hexdigest()[:20]


def view(st, code, uid):
    out = copy.deepcopy(st)
    for p in out.get("players", []):
        p["uid"] = public_id(code, p.get("uid"))
    if out.get("owner"):
        out["owner"] = public_id(code, out["owner"])
    return {"state": out, "myUid": public_id(code, uid)}


def tile_value(t):
    if t["type"] == "resort":
        return t["price"]
    if t["type"] != "city":
        return 0
    return t["price"] + t.get("level", 0) * round(t["price"] * 0.6)


def tile_toll(t, tiles, players=None):
    base = t.get("toll", 0)
    if t["type"] == "city":
        mults = [1, 2.2, 4.5, 8.5, 16]
        base = round(t["toll"] * mults[t.get("level", 0)])
        grp = [x for x in tiles if x.get("group") == t.get("group")]
        if grp and all(x.get("owner") == t.get("owner") for x in grp):
            base *= 2
    elif t["type"] == "resort":
        cnt = sum(1 for x in tiles if x["type"] == "resort" and x.get("owner") == t.get("owner"))
        base = t["toll"] * max(1, cnt)
    if players and t.get("owner") is not None and 0 <= t["owner"] < len(players):
        owner = players[t["owner"]]
        pvo = passive_of(owner)
        if pvo.get("seaTollMult") and t.get("id") in SEA_IDS:
            base = round(base * pvo["seaTollMult"])
        if pvo.get("resortTollMult") and t["type"] == "resort":
            base = round(base * pvo["resortTollMult"])
        if pvo.get("cityTollMult") and t["type"] == "city":
            base = round(base * pvo["cityTollMult"])
        if pvo.get("landmarkTollMult") and t["type"] == "city" and t.get("level", 0) == 4:
            base = round(base * pvo["landmarkTollMult"])
    return base * t.get("mult", 1)


def build_discount(p):
    return pv(p, "buildMult", 1) or 1.0


def buy_cost(p, t, lv):
    if t["type"] == "city":
        base = t["price"] + (lv - 1) * round(t["price"] * 0.5)
        return round(base * (pv(p, "buildMult", 1) or 1.0) * (pv(p, "buyMult", 1) or 1.0))
    return round(t["price"] * (pv(p, "buyMult", 1) or 1.0))


def upgrade_cost(p, t, nxt):
    return round(t["price"] * (0.9 if nxt == 4 else 0.5) * (pv(p, "buildMult", 1) or 1.0) * (pv(p, "upgradeMult", 1) or 1.0))


def takeover_cost(p, t):
    c = round(tile_value(t) * 1.8)
    tm = pv(p, "takeoverMult", 1) or 1.0
    if tm != 1:
        c = round(c * tm)
    return c


def total_assets(p, tiles):
    return p["cash"] + sum(tile_value(t) for t in tiles if t.get("owner") == p["id"])


def check_monopoly(p, tiles):
    groups = set(t.get("group") for t in tiles if t["type"] == "city")
    full_groups = 0
    for g in groups:
        gt = [t for t in tiles if t.get("group") == g]
        if gt and all(t.get("owner") == p["id"] for t in gt):
            full_groups += 1
    if full_groups >= 3:
        return "win_color"
    resorts = [t for t in tiles if t["type"] == "resort"]
    if resorts and all(t.get("owner") == p["id"] for t in resorts):
        return "win_resort"
    sides = [[1, 2, 3, 4, 5, 6, 7], [9, 10, 11, 12, 13, 14, 15], [17, 18, 19, 20, 21, 22, 23], [25, 26, 27, 28, 29, 30, 31]]
    for side in sides:
        own = [i for i in side if i < len(tiles) and tiles[i]["type"] in ("city", "resort")]
        if own and all(tiles[i].get("owner") == p["id"] for i in own):
            return "win_line"
    return None


def push_log(st, msg):
    st["logs"].insert(0, msg)
    st["logs"] = st["logs"][:25]
    st["lastMsg"] = msg


def char_short(cid, lang):
    c = CHAR_MAP.get(cid) or CHARS[0]
    return c["short"][li(lang)]


def pick_char(st, want=None):
    used = {p.get("char") for p in st["players"]}
    if want in CHAR_IDS and want not in used:
        return want
    for cid in CHAR_IDS:
        if cid not in used:
            return cid
    return CHAR_IDS[len(st["players"]) % len(CHAR_IDS)]


def make_player(st, idx, uid, name, is_ai, want_char=None):
    cid = pick_char(st, want_char)
    lang = st.get("lang", "ko")
    if not name:
        name = char_short(cid, lang) + ("(AI)" if is_ai else "")
    pvo = (CHAR_MAP.get(cid) or {}).get("passive") or {}
    return {
        "id": idx,
        "uid": uid,
        "name": name,
        "char": cid,
        "isAI": is_ai,
        "color": PLAYER_COLORS[idx % 4],
        "icon": CHAR_MAP[cid]["icon"],
        "pos": 0,
        "cash": 300 + pvo.get("startCash", 0),
        "islandTurns": 0,
        "airportReady": False,
        "angel": bool(pvo.get("startAngel")),
        "bankrupt": False,
    }


def normalize_state(st):
    if not isinstance(st.get("city"), str) or st["city"] not in CITY_TILES:
        st["city"] = "busan"
    if st.get("lang") not in LANGS:
        st["lang"] = "ko"
    if st.get("maxRounds") not in ROUND_OPTIONS:
        st["maxRounds"] = 20
    if not isinstance(st.get("tiles"), list) or len(st.get("tiles", [])) != 32:
        st["tiles"] = [dict(t) for t in CITY_TILES[st["city"]]]
    for i, p in enumerate(st.get("players", [])):
        if p.get("char") not in CHAR_IDS:
            used = {q.get("char") for q in st["players"] if q is not p}
            p["char"] = next((c for c in CHAR_IDS if c not in used), "boogi")
            p["icon"] = CHAR_MAP[p["char"]]["icon"]
    return st


def charge_player(st, p, amount, to_p, reason):
    tiles = st["tiles"]
    lang = st["lang"]
    if p["cash"] < amount:
        owned = sorted([t for t in tiles if t.get("owner") == p["id"]], key=tile_value)
        for t in owned:
            if p["cash"] >= amount:
                break
            refund = round(tile_value(t) * 0.8)
            p["cash"] += refund
            t.pop("owner", None)
            t.pop("level", None)
            t.pop("mult", None)
            push_log(st, L(st, "emergency_sell", icon=p["icon"], name=p["name"], tile=tname(t, lang), x=refund))
    if p["cash"] < amount:
        if to_p:
            to_p["cash"] += p["cash"]
        p["cash"] = 0
        p["bankrupt"] = True
        push_log(st, L(st, "bankrupt", icon=p["icon"], name=p["name"]))
    else:
        p["cash"] -= amount
        if to_p:
            to_p["cash"] += amount
        target = to_p["name"] if to_p else L(st, "bank")
        push_log(st, L(st, "toll", icon=p["icon"], name=p["name"], to=target, reason=reason, x=amount))


def check_end(st):
    alive = [p for p in st["players"] if not p["bankrupt"]]
    if len(alive) == 1:
        st["phase"] = "ended"
        st["winner"] = {"name": alive[0]["name"], "icon": alive[0]["icon"], "reason": L(st, "win_last")}
        return True
    for p in alive:
        mk = check_monopoly(p, st["tiles"])
        if mk:
            st["phase"] = "ended"
            if mk == "win_resort":
                reason = L(st, "win_resort", city=CITY_NAMES[st["city"]][li(st["lang"])])
            else:
                reason = L(st, mk)
            st["winner"] = {"name": p["name"], "icon": p["icon"], "reason": reason}
            return True
    if st.get("maxRounds", 20) > 0 and st["round"] > st["maxRounds"]:
        best = max(alive, key=lambda x: total_assets(x, st["tiles"]))
        st["phase"] = "ended"
        st["winner"] = {"name": best["name"], "icon": best["icon"], "reason": L(st, "win_round", n=st["maxRounds"])}
        return True
    return False


def apply_turn_interest(st, p):
    if p and not p["bankrupt"]:
        amt = pv(p, "turnFlat", 0)
        if amt:
            p["cash"] += amt
            push_log(st, L(st, "skill_turn", icon=p["icon"], name=p["name"], x=amt))


def advance_turn(st, is_double):
    if st["phase"] == "ended":
        return
    cur = st["players"][st["turnIdx"]]
    if is_double and not cur["bankrupt"]:
        st["pending"] = None
        return
    nxt = st["turnIdx"]
    for _ in range(len(st["players"])):
        nxt = (nxt + 1) % len(st["players"])
        if nxt <= st["turnIdx"]:
            st["round"] += 1
        if not st["players"][nxt]["bankrupt"]:
            break
    st["turnIdx"] = nxt
    st["doubleStreak"] = 0
    st["pending"] = None
    if not check_end(st):
        apply_turn_interest(st, st["players"][st["turnIdx"]])


def new_room_state(code, owner_uid, owner_name, city="busan", lang="ko", char=None, rounds=20):
    if city not in CITY_TILES:
        city = "busan"
    if lang not in LANGS:
        lang = "ko"
    if rounds not in ROUND_OPTIONS:
        rounds = 20
    st = {
        "code": code,
        "phase": "lobby",
        "owner": owner_uid,
        "city": city,
        "lang": lang,
        "players": [],
        "tiles": [dict(t) for t in CITY_TILES[city]],
        "turnIdx": 0,
        "round": 1,
        "maxRounds": rounds,
        "doubleStreak": 0,
        "dice": [1, 1],
        "pending": None,
        "winner": None,
        "logs": [],
        "lastMsg": "",
    }
    p = make_player(st, 0, owner_uid, (owner_name or "").strip()[:12], False, char)
    st["players"].append(p)
    push_log(st, L(st, "room_open"))
    st["lastMsg"] = L(st, "room_open_last")
    return st


@app.get("/api/load")
def load():
    png_ids = [c["id"] for c in CHARS if c["id"] in ("boogi", "bukangi", "sunny", "mori", "jagalchi", "haechi", "kkumdori", "dodalssu")]
    return jsonify(app_name="코리아 어드벤처", version="4.0-full-option", city_count=len(CITY_IDS),
                   cities=CITY_IDS, languages=LANGS, characters=CHAR_IDS, character_count=len(CHAR_IDS),
                   png_characters=png_ids, city_mascots=len(CHAR_IDS) - len(png_ids),
                   rounds_options=list(ROUND_OPTIONS),
                   features=["3d_tilt_toggle", "dice_gauge_zone_rolls", "34_playable_characters", "rounds_options", "island_bail_escape"])


@app.post("/api/room/create")
def room_create():
    uid = get_user_id()
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or any(
        k in body and body[k] is not None and not isinstance(body[k], str)
        for k in ("code", "name", "city", "lang", "char", "action", "zone")
    ):
        return jsonify(ok=False, error="invalid_request"), 400
    nick = (body.get("name") or "").strip()[:12]
    city = (body.get("city") or "busan").strip().lower()
    if city not in CITY_TILES:
        city = "busan"
    lang = body.get("lang") if body.get("lang") in LANGS else "ko"
    char = body.get("char") if body.get("char") in CHAR_IDS else None
    rounds = body.get("rounds", 20)
    if type(rounds) is not int or rounds not in ROUND_OPTIONS:
        return jsonify(ok=False, error="invalid_rounds"), 400
    code = (body.get("code") or "").strip().upper() or secrets.token_hex(4).upper()
    if not code.isalnum() or not 4 <= len(code) <= 16:
        return jsonify(ok=False, error="invalid_code"), 400
    st = new_room_state(code, uid, nick, city, lang, char, rounds)
    conn = get_db()
    try:
        conn.execute("INSERT INTO rooms (code, state_json, ver) VALUES (?, ?, 1)", (code, json.dumps(st, ensure_ascii=False)))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        conn.close()
        return jsonify(ok=False, error="code_exists"), 409
    conn.close()
    return jsonify(ok=True, code=code, ver=1, **view(st, code, uid))


@app.post("/api/room/join")
def room_join():
    uid = get_user_id()
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or any(
        k in body and body[k] is not None and not isinstance(body[k], str)
        for k in ("code", "name", "city", "lang", "char", "action", "zone")
    ):
        return jsonify(ok=False, error="invalid_request"), 400
    code = (body.get("code") or "BUSAN1").strip().upper()
    nick = (body.get("name") or "").strip()[:12]
    city = (body.get("city") or "busan").strip().lower()
    if city not in CITY_TILES:
        city = "busan"
    lang = body.get("lang") if body.get("lang") in LANGS else "ko"
    char = body.get("char") if body.get("char") in CHAR_IDS else None
    rounds = body.get("rounds", 20)
    conn = get_db()
    row = conn.execute("SELECT state_json, ver FROM rooms WHERE code=?", (code,)).fetchone()
    if not row:
        conn.close()
        return jsonify(ok=False, error="not_found"), 404
    st = normalize_state(json.loads(row[0]))
    ver = row[1]
    existing = next((p for p in st["players"] if p["uid"] == uid), None)
    if not existing and st["phase"] != "lobby":
        conn.close()
        return jsonify(ok=False, error="already_started"), 409
    if not existing and len(st["players"]) >= 4:
        conn.close()
        return jsonify(ok=False, error="room_full"), 409
    if not existing and st["phase"] == "lobby" and len(st["players"]) < 4:
        idx = len(st["players"])
        p = make_player(st, idx, uid, nick, False, char)
        st["players"].append(p)
        push_log(st, L(st, "joined", icon=p["icon"], name=p["name"], n=len(st["players"])))
        ver += 1
        conn.execute("UPDATE rooms SET state_json=?, ver=? WHERE code=?", (json.dumps(st, ensure_ascii=False), ver, code))
        conn.commit()
    conn.close()
    return jsonify(ok=True, code=code, ver=ver, **view(st, code, uid))


@app.get("/api/room/state")
def room_state():
    uid = get_user_id()
    code = (request.args.get("code") or "BUSAN1").strip().upper()
    # Polls read a committed snapshot; do not compete for the writer reservation.
    conn = get_db(write=False)
    row = conn.execute("SELECT state_json, ver FROM rooms WHERE code=?", (code,)).fetchone()
    conn.close()
    if not row:
        return jsonify(ok=False, error="not_found"), 404
    st = normalize_state(json.loads(row[0]))
    return jsonify(ok=True, code=code, ver=row[1], **view(st, code, uid))


@app.post("/api/room/options")
def room_options():
    uid = get_user_id()
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or any(
        k in body and body[k] is not None and not isinstance(body[k], str)
        for k in ("code", "name", "city", "lang", "char", "action", "zone")
    ):
        return jsonify(ok=False, error="invalid_request"), 400
    code = (body.get("code") or "").strip().upper()
    rounds = body.get("rounds")
    if type(rounds) is not int or rounds not in ROUND_OPTIONS:
        return jsonify(ok=False, error="invalid_rounds"), 400
    conn = get_db()
    row = conn.execute("SELECT state_json, ver FROM rooms WHERE code=?", (code,)).fetchone()
    if not row:
        conn.close()
        return jsonify(ok=False, error="not_found"), 404
    st = normalize_state(json.loads(row[0]))
    ver = row[1]
    if st.get("owner") == uid and st.get("phase") == "lobby" and rounds in ROUND_OPTIONS and not isinstance(rounds, bool):
        st["maxRounds"] = rounds
        ver += 1
        conn.execute("UPDATE rooms SET state_json=?, ver=? WHERE code=?", (json.dumps(st, ensure_ascii=False), ver, code))
        conn.commit()
    conn.close()
    return jsonify(ok=True, code=code, ver=ver, **view(st, code, uid))


@app.post("/api/room/start")
def room_start():
    uid = get_user_id()
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or any(
        k in body and body[k] is not None and not isinstance(body[k], str)
        for k in ("code", "name", "city", "lang", "char", "action", "zone")
    ):
        return jsonify(ok=False, error="invalid_request"), 400
    code = (body.get("code") or "BUSAN1").strip().upper()
    if "fillAI" in body and type(body["fillAI"]) is not bool:
        return jsonify(ok=False, error="invalid_request"), 400
    fill_ai = body.get("fillAI", False)
    conn = get_db()
    row = conn.execute("SELECT state_json, ver FROM rooms WHERE code=?", (code,)).fetchone()
    if not row:
        conn.close()
        return jsonify(ok=False, error="not_found"), 404
    st = normalize_state(json.loads(row[0]))
    ver = row[1]
    if st.get("owner") != uid:
        conn.close()
        return jsonify(ok=False, error="owner_required"), 403
    if st["phase"] != "lobby":
        conn.close()
        return jsonify(ok=True, code=code, ver=ver, **view(st, code, uid))

    def add_ai():
        idx = len(st["players"])
        st["players"].append(make_player(st, idx, f"ai-{idx}", "", True, None))

    if fill_ai:
        while len(st["players"]) < 4:
            add_ai()
    if len(st["players"]) < 2:
        add_ai()
    st["phase"] = "playing"
    city_label = CITY_NAMES[st["city"]][li(st["lang"])]
    push_log(st, L(st, "start_game", n=len(st["players"]), city=city_label))
    apply_turn_interest(st, st["players"][0])
    ver += 1
    conn.execute("UPDATE rooms SET state_json=?, ver=? WHERE code=?", (json.dumps(st, ensure_ascii=False), ver, code))
    conn.commit()
    conn.close()
    return jsonify(ok=True, code=code, ver=ver, **view(st, code, uid))


def resolve_landing(st, p, is_double):
    tiles = st["tiles"]
    lang = st["lang"]
    t = tiles[p["pos"]]
    if t["type"] == "start":
        stop_bonus = 20 + pv(p, "startBonus", 0)
        p["cash"] += stop_bonus
        push_log(st, L(st, "pass_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=stop_bonus))
        sb = pv(p, "startBonus", 0)
        if sb:
            push_log(st, L(st, "skill_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=sb))
    elif t["type"] == "island":
        p["islandTurns"] = island_turns_for(p)
        push_log(st, L(st, "island_arrive", icon=p["icon"], name=p["name"]))
        advance_turn(st, False)
        return
    elif t["type"] == "airport":
        p["airportReady"] = True
        push_log(st, L(st, "airport_arrive", icon=p["icon"], name=p["name"], airport=tname(t, lang)))
        ab = pv(p, "airportBonus", 0)
        if ab:
            p["cash"] += ab
            push_log(st, L(st, "skill_airport", icon=p["icon"], name=p["name"], x=ab))
    elif t["type"] == "festival":
        mine = [x for x in tiles if x.get("owner") == p["id"] and x["type"] == "city"]
        if mine:
            if p["isAI"]:
                best = max(mine, key=lambda x: tile_toll(x, tiles, st["players"]))
                best["mult"] = min(4, best.get("mult", 1) * 2)
                push_log(st, L(st, "festival_ai", icon=p["icon"], name=p["name"], tile=tname(best, lang), mult=best["mult"]))
                fb = pv(p, "festivalBonus", 0)
                if fb:
                    p["cash"] += fb
                    push_log(st, L(st, "skill_festival", icon=p["icon"], name=p["name"], x=fb))
            else:
                st["pending"] = {"type": "festival", "isDouble": is_double}
                push_log(st, L(st, "festival_pick", name=p["name"]))
                return
        else:
            push_log(st, L(st, "festival_none", icon=p["icon"], name=p["name"], festival=tname(t, lang)))
    elif t["type"] == "tax":
        tax = max(10, round(total_assets(p, tiles) * 0.08 * tax_mult_for(p)))
        charge_player(st, p, tax, None, L(st, "tax_reason"))
    elif t["type"] == "chance":
        roll = random.choice(["angel", "grant", "bonus", "airport", "storm"])
        extra = pv(p, "chanceBonus", 0)
        if roll == "angel":
            p["angel"] = True
            push_log(st, L(st, "chance_angel", icon=p["icon"], name=p["name"]))
        elif roll == "grant":
            amt = 50 + extra
            p["cash"] += amt
            push_log(st, L(st, "chance_grant", icon=p["icon"], name=p["name"], city=CITY_NAMES[st["city"]][li(lang)], x=amt))
            if extra:
                push_log(st, L(st, "skill_chance", icon=p["icon"], name=p["name"], x=extra))
        elif roll == "bonus":
            amt = 35 + extra
            p["cash"] += amt
            push_log(st, L(st, "chance_bonus", icon=p["icon"], name=p["name"], city=CITY_NAMES[st["city"]][li(lang)], x=amt))
            if extra:
                push_log(st, L(st, "skill_chance", icon=p["icon"], name=p["name"], x=extra))
        elif roll == "airport":
            p["pos"] = 24
            p["airportReady"] = True
            push_log(st, L(st, "chance_airport", icon=p["icon"], name=p["name"], airport=tname(tiles[24], lang)))
        else:
            storm = max(1, round(25 * tax_mult_for(p)))
            charge_player(st, p, storm, None, L(st, "storm_reason"))
    elif t["type"] in ("city", "resort"):
        if t.get("owner") is None:
            initial_cost = buy_cost(p, t, 1 if t["type"] == "city" else 0)
            if p["cash"] >= initial_cost:
                if p["isAI"]:
                    if p["cash"] >= initial_cost + 10:
                        p["cash"] -= initial_cost
                        t["owner"] = p["id"]
                        if t["type"] == "city":
                            t["level"] = 1
                        push_log(st, L(st, "buy", icon=p["icon"], name=p["name"], tile=tname(t, lang), cost=initial_cost))
                else:
                    st["pending"] = {"type": "buy", "tileId": t["id"], "isDouble": is_double}
                    return
        elif t.get("owner") == p["id"]:
            if t["type"] == "city" and t.get("level", 0) < 4:
                nxt = t.get("level", 0) + 1
                cost = upgrade_cost(p, t, nxt)
                if p["cash"] >= cost:
                    if p["isAI"]:
                        if p["cash"] >= cost + 20:
                            p["cash"] -= cost
                            t["level"] = nxt
                            push_log(st, L(st, "upgrade", icon=p["icon"], name=p["name"], tile=tname(t, lang), cost=cost))
                    else:
                        st["pending"] = {"type": "upgrade", "tileId": t["id"], "cost": cost, "nextLv": nxt, "isDouble": is_double}
                        return
        else:
            owner = st["players"][t["owner"]]
            toll = tile_toll(t, tiles, st["players"])
            tpm = pv(p, "tollPaidMult", 1) or 1
            if tpm != 1:
                toll = round(toll * tpm)
            if p.get("angel"):
                p["angel"] = False
                push_log(st, L(st, "angel_waive", icon=p["icon"], name=p["name"], tile=tname(t, lang), toll=toll))
            else:
                charge_player(st, p, toll, owner, L(st, "toll_reason", tile=tname(t, lang)))
            if not p["bankrupt"] and t["type"] == "city" and t.get("level", 0) < 4:
                tk = takeover_cost(p, t)
                if p["cash"] >= tk:
                    if p["isAI"]:
                        if p["cash"] >= tk + 35:
                            p["cash"] -= tk
                            owner["cash"] += tk
                            t["owner"] = p["id"]
                            push_log(st, L(st, "takeover", icon=p["icon"], name=p["name"], tile=tname(t, lang), cost=tk))
                    else:
                        st["pending"] = {"type": "takeover", "tileId": t["id"], "cost": tk, "isDouble": is_double}
                        return

    if not check_end(st):
        advance_turn(st, is_double)


@app.post("/api/room/action")
def room_action():
    uid = get_user_id()
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or any(
        k in body and body[k] is not None and not isinstance(body[k], str)
        for k in ("code", "name", "city", "lang", "char", "action", "zone")
    ):
        return jsonify(ok=False, error="invalid_request"), 400
    code = (body.get("code") or "BUSAN1").strip().upper()
    act = body.get("action")
    conn = get_db()
    row = conn.execute("SELECT state_json, ver FROM rooms WHERE code=?", (code,)).fetchone()
    if not row:
        conn.close()
        return jsonify(ok=False, error="not_found"), 404
    st = normalize_state(json.loads(row[0]))
    ver = row[1]

    if st["phase"] != "playing":
        conn.close()
        return jsonify(ok=True, code=code, ver=ver, **view(st, code, uid))

    p = st["players"][st["turnIdx"]]
    if (p["isAI"] and st.get("owner") != uid) or (not p["isAI"] and p["uid"] != uid):
        conn.close()
        return jsonify(ok=False, error="not_your_turn", ver=ver, **view(st, code, uid)), 403

    # ver is mandatory so a double tap or retry can never play a second turn.
    if type(body.get("ver")) is not int or body["ver"] != ver:
        conn.close()
        return jsonify(ok=False, error="stale_version", ver=ver, code=code, **view(st, code, uid)), 409

    if act not in ("roll", "bail", "decide"):
        conn.close()
        return jsonify(ok=False, error="invalid_action"), 400
    if "accept" in body and type(body["accept"]) is not bool:
        conn.close()
        return jsonify(ok=False, error="invalid_request"), 400
    if "level" in body and type(body["level"]) is not int:
        conn.close()
        return jsonify(ok=False, error="invalid_level"), 400
    if "tileId" in body and type(body["tileId"]) is not int:
        conn.close()
        return jsonify(ok=False, error="invalid_tile"), 400
    if (act == "decide") != (st["pending"] is not None):
        conn.close()
        return jsonify(ok=False, error="invalid_phase", ver=ver, code=code, **view(st, code, uid)), 409

    tiles = st["tiles"]
    lang = st["lang"]

    if act == "roll" and st["pending"] is None:
        zone = body.get("zone") if body.get("zone") in ZONES else None
        if p.get("airportReady"):
            p["airportReady"] = False
            if p["isAI"]:
                target = 0
                empty = [t["id"] for t in tiles if t["type"] in ("city", "resort") and t.get("owner") is None and p["cash"] >= t["price"]]
                if empty:
                    target = random.choice(empty)
                steps = (target - p["pos"] + 32) % 32
                for _ in range(steps):
                    p["pos"] = (p["pos"] + 1) % 32
                    if p["pos"] == 0:
                        sal = salary_for(p)
                        p["cash"] += sal
                        push_log(st, L(st, "pass_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=sal))
                        sb = pv(p, "startBonus", 0)
                        if sb:
                            p["cash"] += sb
                            push_log(st, L(st, "skill_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=sb))
                resolve_landing(st, p, False)
            else:
                st["pending"] = {"type": "airport", "isDouble": False}
                push_log(st, L(st, "airport_pick", name=p["name"]))
        else:
            if zone:
                d1, d2 = roll_dice_for_zone(zone)
            else:
                d1 = random.randint(1, 6)
                d2 = random.randint(1, 6)
            st["dice"] = [d1, d2]
            st["gaugeZone"] = zone
            is_double = d1 == d2
            if p["islandTurns"] > 0:
                bail = island_bail_cost(p)
                if is_double:
                    p["islandTurns"] = 0
                    push_log(st, L(st, "island_esc_double", icon=p["icon"], name=p["name"], d1=d1, d2=d2))
                    eb = pv(p, "islandEscapeBonus", 0)
                    if eb:
                        p["cash"] += eb
                        push_log(st, L(st, "skill_island_escape", icon=p["icon"], name=p["name"], x=eb))
                elif p["cash"] >= bail:
                    if p["isAI"]:
                        p["cash"] -= bail
                        p["islandTurns"] = 0
                        push_log(st, L(st, "island_pay", icon=p["icon"], name=p["name"], x=bail))
                    else:
                        # let the online player choose: pay bail (and move with these dice) or rest
                        st["pending"] = {"type": "islandBail", "bail": bail, "dice": [d1, d2], "isDouble": False}
                        push_log(st, L(st, "bail_ask", icon=p["icon"], name=p["name"], x=bail))
                        ver += 1
                        conn.execute("UPDATE rooms SET state_json=?, ver=? WHERE code=?", (json.dumps(st, ensure_ascii=False), ver, code))
                        conn.commit()
                        conn.close()
                        return jsonify(ok=True, code=code, ver=ver, **view(st, code, uid))
                else:
                    p["islandTurns"] -= 1
                    push_log(st, L(st, "island_rest", icon=p["icon"], name=p["name"], n=p["islandTurns"]))
                    advance_turn(st, False)
                    ver += 1
                    conn.execute("UPDATE rooms SET state_json=?, ver=? WHERE code=?", (json.dumps(st, ensure_ascii=False), ver, code))
                    conn.commit()
                    conn.close()
                    return jsonify(ok=True, code=code, ver=ver, **view(st, code, uid))

            if is_double:
                st["doubleStreak"] += 1
                db = pv(p, "doubleBonus", 0)
                if db:
                    p["cash"] += db
                    push_log(st, L(st, "skill_double", icon=p["icon"], name=p["name"], x=db))
                if st["doubleStreak"] >= 3:
                    p["pos"] = 8
                    p["islandTurns"] = island_turns_for(p)
                    st["doubleStreak"] = 0
                    push_log(st, L(st, "triple_double", icon=p["icon"], name=p["name"]))
                    advance_turn(st, False)
                    ver += 1
                    conn.execute("UPDATE rooms SET state_json=?, ver=? WHERE code=?", (json.dumps(st, ensure_ascii=False), ver, code))
                    conn.commit()
                    conn.close()
                    return jsonify(ok=True, code=code, ver=ver, **view(st, code, uid))
            else:
                st["doubleStreak"] = 0

            steps = d1 + d2
            push_log(st, L(st, "dice_roll", icon=p["icon"], name=p["name"], d1=d1, d2=d2, steps=steps,
                           dbl=L(st, "dbl_tag") if is_double else ""))
            for _ in range(steps):
                p["pos"] = (p["pos"] + 1) % 32
                if p["pos"] == 0:
                    sal = salary_for(p)
                    p["cash"] += sal
                    push_log(st, L(st, "pass_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=sal))
                    sb = pv(p, "startBonus", 0)
                    if sb:
                        p["cash"] += sb
                        push_log(st, L(st, "skill_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=sb))
            resolve_landing(st, p, is_double)

    elif act == "bail" and st["pending"] is None:
        # immediate bail escape before rolling (local-style button)
        if p["islandTurns"] > 0:
            bail = island_bail_cost(p)
            if p["cash"] >= bail:
                p["cash"] -= bail
                p["islandTurns"] = 0
                push_log(st, L(st, "island_pay", icon=p["icon"], name=p["name"], x=bail))

    elif act == "decide" and st["pending"]:
        pend = st["pending"]
        ptype = pend["type"]
        is_double = pend.get("isDouble", False)
        if ptype in ("buy", "upgrade", "takeover", "islandBail") and "accept" not in body:
            conn.close()
            return jsonify(ok=False, error="invalid_request"), 400
        if ptype in ("buy", "upgrade", "takeover") and "tileId" in body and body["tileId"] != pend["tileId"]:
            conn.close()
            return jsonify(ok=False, error="invalid_tile"), 400
        if ptype in ("festival", "airport"):
            if "tileId" not in body:
                conn.close()
                return jsonify(ok=False, error="invalid_tile"), 400
            tid = body["tileId"]
            if type(tid) is not int or not (0 <= tid < 32):
                conn.close()
                return jsonify(ok=False, error="invalid_tile"), 400
            if ptype == "airport" and tid == 24:
                conn.close()
                return jsonify(ok=False, error="invalid_tile"), 400
        if ptype == "buy":
            t = tiles[pend["tileId"]]
            try:
                lv = int(body.get("level", 1))
            except (TypeError, ValueError, OverflowError):
                conn.close()
                return jsonify(ok=False, error="invalid_level"), 400
            if t["type"] == "city" and lv not in (1, 2, 3):
                conn.close()
                return jsonify(ok=False, error="invalid_level"), 400
            if t["type"] != "city":
                if "level" in body and lv != 0:
                    conn.close()
                    return jsonify(ok=False, error="invalid_level"), 400
                lv = 0
            if body.get("accept") and t.get("owner") is None:
                cost = buy_cost(p, t, lv)
                if p["cash"] >= cost:
                    p["cash"] -= cost
                    t["owner"] = p["id"]
                    if t["type"] == "city":
                        t["level"] = lv
                    push_log(st, L(st, "buy", icon=p["icon"], name=p["name"], tile=tname(t, lang), cost=cost))
            advance_turn(st, is_double)
        elif ptype == "upgrade":
            t = tiles[pend["tileId"]]
            if body.get("accept") and p["cash"] >= pend["cost"]:
                p["cash"] -= pend["cost"]
                t["level"] = pend["nextLv"]
                push_log(st, L(st, "upgrade", icon=p["icon"], name=p["name"], tile=tname(t, lang), cost=pend["cost"]))
            advance_turn(st, is_double)
        elif ptype == "takeover":
            t = tiles[pend["tileId"]]
            if body.get("accept") and p["cash"] >= pend["cost"]:
                owner = st["players"][t["owner"]]
                p["cash"] -= pend["cost"]
                owner["cash"] += pend["cost"]
                t["owner"] = p["id"]
                push_log(st, L(st, "takeover", icon=p["icon"], name=p["name"], tile=tname(t, lang), cost=pend["cost"]))
            advance_turn(st, is_double)
        elif ptype == "festival":
            tid = body["tileId"]
            if not (tiles[tid].get("owner") == p["id"] and tiles[tid]["type"] == "city"):
                conn.close()
                return jsonify(ok=False, error="invalid_tile"), 400
            tiles[tid]["mult"] = min(4, tiles[tid].get("mult", 1) * 2)
            push_log(st, L(st, "festival_ai", icon=p["icon"], name=p["name"], tile=tname(tiles[tid], lang), mult=tiles[tid]["mult"]))
            fb = pv(p, "festivalBonus", 0)
            if fb:
                p["cash"] += fb
                push_log(st, L(st, "skill_festival", icon=p["icon"], name=p["name"], x=fb))
            advance_turn(st, is_double)
        elif ptype == "islandBail":
            bail = pend.get("bail", island_bail_cost(p))
            dset = pend.get("dice", st.get("dice", [1, 1]))
            st["pending"] = None
            if body.get("accept") and p["cash"] >= bail:
                p["cash"] -= bail
                p["islandTurns"] = 0
                push_log(st, L(st, "island_pay", icon=p["icon"], name=p["name"], x=bail))
                d1, d2 = int(dset[0]), int(dset[1])
                st["dice"] = [d1, d2]
                st["doubleStreak"] = 0
                steps = d1 + d2
                push_log(st, L(st, "dice_roll", icon=p["icon"], name=p["name"], d1=d1, d2=d2, steps=steps, dbl=""))
                for _ in range(steps):
                    p["pos"] = (p["pos"] + 1) % 32
                    if p["pos"] == 0:
                        sal = salary_for(p)
                        p["cash"] += sal
                        push_log(st, L(st, "pass_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=sal))
                        sb = pv(p, "startBonus", 0)
                        if sb:
                            p["cash"] += sb
                            push_log(st, L(st, "skill_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=sb))
                resolve_landing(st, p, False)
            else:
                p["islandTurns"] = max(0, p["islandTurns"] - 1)
                push_log(st, L(st, "island_rest", icon=p["icon"], name=p["name"], n=p["islandTurns"]))
                advance_turn(st, False)
        elif ptype == "airport":
            tid = body["tileId"]
            if tid != 24 and 0 <= tid < 32:
                st["pending"] = None
                steps = (tid - p["pos"] + 32) % 32
                for _ in range(steps):
                    p["pos"] = (p["pos"] + 1) % 32
                    if p["pos"] == 0:
                        sal = salary_for(p)
                        p["cash"] += sal
                        push_log(st, L(st, "pass_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=sal))
                        sb = pv(p, "startBonus", 0)
                        if sb:
                            p["cash"] += sb
                            push_log(st, L(st, "skill_start", icon=p["icon"], name=p["name"], start=tname(tiles[0], lang), x=sb))
                resolve_landing(st, p, False)

    ver += 1
    conn.execute("UPDATE rooms SET state_json=?, ver=? WHERE code=?", (json.dumps(st, ensure_ascii=False), ver, code))
    conn.commit()
    conn.close()
    return jsonify(ok=True, code=code, ver=ver, **view(st, code, uid))


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")), debug=False)
