# 한국 모두의 마블 — 웹 배포 패키지 (Flask + Gunicorn + SQLite)

`mini-apps/busan-marble/`의 v4.0 풀옵션 미니앱을 피클 런타임 없이 일반 웹 서버(Render 등 Linux + Python 3)에
그대로 올릴 수 있도록 독립 구성한 배포 패키지입니다. 원본 `mini-apps/busan-marble/`은 건드리지 않았습니다.

> **v10.5 정밀·모험 업그레이드 (초대·주사위 윗면·연출)** — 3D 주사위 착지 면을 **윗면(+Y)**으로 수정(반대면 합 7 유지, 고도 24° 테이블톱 카메라 + 기울기 `TILT`, `qFinal(v) → qFromTo(f.n,[0,1,0])`), 굴림 티어별 VFX/SFX 5단계(normal·high·10+·double 1연속·2연속·3연속 무인도) + 보너스 굴림 오라, 120ms 정착 비트와 FX 레이어를 캔버스 뒤(z 2)로 내려 숫자를 절대 가리지 않음(입자 상한 60), 4개 언어 더블 콜아웃·마지막 굴림 텔레메트리·더블 1/3·2/3 배지, **친구 초대** `?room=CODE&lang=`(`makeInviteUrl`·`readInviteCode`·`normalizeInviteCode`, 로비 [친구 초대] → 공유/복사/직접복사 입력칸, `?room=` 진입 시 인트로 생략·코드 자동 입력, 형식 오류 시 방 코드 칸 포커스), 서버 오류 분리(`404 not_found` · `409 room_full` · `409 already_started`), 390px 헤더 비겹침(좁은 화면 보조 pill 숨김 + 브랜드 자동 맞춤 `fitHeaderBrand`), 여정 스탬프(도시·관광지 5/10곳 마일스톤 — 경제 수치 무변경), SW 캐시 `ka-pwa-v2`.

> **v10.4.3 PWA·언어 통합** — `sw.js` 서비스 워커(`ka-pwa-v1`, `/` network-first·`/assets/*` stale-while-revalidate, `/api/*`·`/healthz`·비-GET 캐시 금지), 원탭 [앱 설치] 버튼(`beforeinstallprompt`, 4개 언어) + iOS 공유 팁, `?install=1` 강조 배너, `?lang=` BCP47 정규화(ko-KR/en-US/ja-JP/zh-Hans-CN 등, 번체는 미변환).

> **v9.0 경량화·UX 업그레이드** — 캐릭터·배경·인트로 WebP 전환(이미지 9.07MB → 0.78MB), BGM `preload="none"`+첫 터치 로드, SEO/OG/Twitter 메타, PWA manifest, 첫 방문 온보딩 힌트, 게임 종료 「결과 공유하기」 버튼.

> **v6.0 UI 업그레이드 반영** — 오프닝 시네마틱 인트로(켄 번즈 줌·크로스페이드 + 게임 시작/Skip, 상단 🎬 버튼으로 재생),
> 주요 도시 랜드마크 배지 스트립(가로 스크롤·‹ › 이동·활성 도시 탭 시 도시 정보/보유 현황 모달),
> 플레이어 HUD 보유 카드·특수 아이템 수량 배지(🏠 도시 / 🏖️ 관광지 / 🎯 미션 / 👼 면제권 / ✈️ 초대권 / 🏝️ 무인도),
> 하단 **데프 (AI)** 실시간 턴 코멘트 바(턴 상황·건설/인수 추천) 포함.

## 구성

```
deploy/korea-marble/
├── app.py             # Flask 서버 (정적 서빙 + /api/* + SQLite 방 상태 저장)
├── city_tiles.py      # 30개 도시 × 32칸 보드 데이터
├── index.html         # 프런트엔드 (원본과 동일)
├── assets/bg_table.webp
├── assets/intro_title.webp, intro_title_alt.webp, intro_jump.webp, intro_dice.webp  # 오프닝 인트로 일러스트 4종
├── assets/og-cover.jpg          # OG/Twitter 카드 1200×630
├── assets/icon-192.png, icon-512.png  # PWA 아이콘
├── manifest.json      # PWA 매니페스트
├── sw.js              # PWA 서비스 워커 (v10.5 · ka-pwa-v2)
├── chars/*.webp       # 캐릭터 8종 (원본 PNG 백업: scratch/korea_marble_orig_backup/)
├── requirements.txt   # flask, gunicorn
├── render.yaml        # Render Blueprint (Web Service, Python 3)
├── test_deploy.py     # 자가검증 스크립트 (Flask test client)
├── test_pwa.py        # v10.4.3+ v10.5 PWA 회귀 검증 (/sw.js 헤더·manifest·index 마커)
├── test_v105.py       # v10.5 정적·API·3D 주사위 수학 검증 (node 불필요 시 자동 탐색)
├── test_v105_e2e.py   # v10.5 Playwright E2E (헤더 360/390/430×4개 언어·초대 URL·주사위 윗면)
└── .gitignore
```

## 로컬 실행

```bash
cd deploy/korea-marble
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 방법 1) Flask 개발 서버 (PORT 기본 8080)
PORT=8080 python app.py

# 방법 2) 운영 명령 (Render와 동일)
PORT=8080 gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4
```

브라우저에서 `http://localhost:8080/` 접속.

| 환경변수 | 기본값 | 설명 |
|---|---|---|
| `PORT` | `8080` | `python app.py` 로컬 실행 시 바인딩 포트 (Gunicorn은 `--bind 0.0.0.0:$PORT` 사용) |
| `DATA_DIR` | `./data` (app.py 옆) | SQLite(`busan_marble.db`) 저장 디렉터리. 없으면 자동 생성 |

- `DATA_DIR`을 지정하지 않으면 `app.py`가 있는 폴더의 `data/`를 사용합니다(없으면 생성, 쓸 수 없으면 시스템 temp로 fallback).
- Pickle 런타임 전용 환경변수·프록시 없이도 동작합니다.

## 엔드포인트

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/` , `/index.html` | 게임 프런트엔드(`index.html`) |
| GET | `/sw.js` | PWA 서비스 워커 (`application/javascript`, `Service-Worker-Allowed: /`, `no-store`) |
| GET | `/assets/<path>` | 배경 이미지 등 정적 파일 |
| GET | `/chars/<path>` | 캐릭터 PNG |
| GET | `/api/load` | 앱 메타(도시 30, 캐릭터 34, PNG 캐릭터 8 …) |
| POST | `/api/room/create` | 방 생성 |
| POST | `/api/room/join` | 방 입장 (오류: `404 not_found`, `409 room_full` 정원 4명, `409 already_started` 이미 시작된 방) |
| GET | `/api/room/state?code=...` | 방 상태 폴링 |
| POST | `/api/room/options` | 라운드 옵션 변경(방장, 로비에서만) |
| POST | `/api/room/start` | 게임 시작 (`fillAI`로 AI 채우기) |
| POST | `/api/room/action` | `roll` / `decide` / `bail` |
| GET | `/healthz` | 헬스체크 (Render health check용, DB 확인 포함) |
| GET | `/favicon.ico` | 204 |

### 사용자 식별 (원본에서 보강)

- 원본은 `X-User` 헤더가 없으면 모두 `local-owner` 한 명으로 취급해, 일반 웹에서는 두 번째 접속자가 같은 사람으로 처리되고
  온라인 대전이 성립하지 않았습니다.
- 배포판은 `X-User` 헤더를 그대로 우선 사용하고(Pickle 런타임·API 클라이언트 호환), 헤더가 없는 브라우저에는
  `marble_uid` 쿠키로 브라우저별 임의 ID(`web-xxxxxxxxxxxxxxxx`, 1년 유지)를 발급합니다.
  → 여러 브라우저/기기에서 같은 방 코드로 입장해 최대 4인 온라인 대전 가능.

## Render 배포

### 방법 A — Blueprint (render.yaml 사용)

1. 이 `deploy/korea-marble/` 폴더를 Git 저장소 루트로 올립니다. (또는 저장소 루트 아래에 두었다면 `render.yaml`의 주석 처리된
   `rootDir: deploy/korea-marble` 줄을 풀어 주소를 지정합니다.)
2. Render 대시보드 → **New → Blueprint** → 저장소 선택 → `render.yaml` 자동 인식 → Apply.

`render.yaml` 주요 설정:

- `runtime: python`, `plan: free`, `region: singapore`
- `buildCommand`: `pip install -r requirements.txt`
- `startCommand`: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4`
- `healthCheckPath`: `/healthz`
- `PYTHON_VERSION=3.12.5`, `DATA_DIR=./data`

### 방법 B — 수동 Web Service

| 항목 | 값 |
|---|---|
| Language / Runtime | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4` |
| Health Check Path | `/healthz` |
| Env Vars | `PYTHON_VERSION=3.12.5`, `DATA_DIR=./data` |

### 운영 주의사항

- **워커는 반드시 1개(`--workers 1 --threads 4`)로 유지하세요.** 방 상태는 SQLite 파일 하나에 있고, 쓰기 요청은
  프로세스 내 잠금(`threading.RLock`)으로 직렬화됩니다. 워커를 늘리면 잠금이 공유되지 않아 같은 방의 동시 수정이
  덮어써질 수 있습니다. SQLite는 WAL + busy_timeout(15s)로 설정되어 있습니다.
- **Render 무료 플랜의 디스크는 임시(ephemeral)입니다.** 재배포·재시작 시 방 데이터가 사라지고, 일정 시간 미접속 시
  서비스가 잠들었다 깨어납니다(첫 접속 몇 초 지연). 방 데이터 보존이 필요하면 유료 플랜에서 Persistent Disk를 붙이고
  `DATA_DIR`을 마운트 경로(예: `/var/data`)로 지정하세요(`render.yaml`의 주석 참고).
- `index.html`은 Google Fonts(Jua, Pretendard CDN)를 불러옵니다. 폰트만 외부 네트워크가 필요하고 게임 자체는 오프라인 자산으로 동작합니다.

## 자가검증

```bash
cd deploy/korea-marble
python3 test_deploy.py
```

임시 `DATA_DIR`에서 Flask test client로 다음을 검사합니다(실제 DB 건드리지 않음):

- `GET /`, `/assets/bg_table.png`, `/chars/*.png`(8종) 200 + PNG 시그니처, 없는 파일/경로 탈출 404
- `GET /api/load`(v4.0-full-option, 도시 30, 캐릭터 34, PNG 8종), `GET /healthz`
- 쿠키 기반 사용자 식별(브라우저 2개 → 서로 다른 uid로 2인 입장)
- `X-User` 헤더 식별, 라운드 옵션 변경/권한, 404·403 응답
- 방 생성 → 입장 → 시작 → 롤·결정 반복 → 라운드 종료(`phase=ended`, 승자) 및 종료 상태 재조회
- `fillAI=true` 시작(사람 1 + AI 3)
