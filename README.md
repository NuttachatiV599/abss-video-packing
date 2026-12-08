# Video Packing Record — Production Stack

Production-grade implementation of the demo web:

- **Backend** — FastAPI + Postgres (real database, real auth, real storage)
- **Agent** — Python + FFmpeg (records RTSP from IP camera, uploads MP4)
- **Web** — Admin + Client UI (same code as demo, now talks to real API)
- **Storage** — Local filesystem (hot/archive tiers), ready to migrate to S3

## Quick start (local pilot)

### 1. Setup .env

```bash
cp .env.example .env
nano .env  # ตั้ง SECRET_KEY, POSTGRES_PASSWORD, ADMIN_PASSWORD ให้ต่างจาก default
```

### 2. Build + start all services

```bash
docker compose up -d --build
```

ใช้เวลา ~2 นาทีครั้งแรก · service ทั้งหมดจะขึ้น: postgres + backend + web

### 3. เข้าใช้งาน

เปิดเบราว์เซอร์: **http://localhost:8080**

Login:
- Email: `admin@abss.co.th`
- Password: (ตามที่ตั้งใน `.env`)

### 4. สร้างโต๊ะแรก (ผ่าน Admin Web)

1. เมนู **Stations** → กด **+ เพิ่มโต๊ะ**
2. กรอก: รหัสโต๊ะ, ชื่อ, **IP Camera, Port, Username/Password, RTSP Path**
3. กด **ทดสอบการเชื่อมต่อ** (ยืนยัน TCP ถึง camera)
4. กด **เพิ่ม** → จะได้ **device_token** (copy เก็บไว้)

### 5. ตั้ง Station Agent ที่โต๊ะ

ที่เครื่อง PC ที่โต๊ะแพ็ก:

```bash
cd agent
cp client.json.example client.json
nano client.json  # วาง device_token + RTSP URL + rtsp_url credentials
```

**รันแบบ Docker (แนะนำ):**
```bash
docker build -t vpagent ./agent
docker run -d --name vpagent-pk01 \
  -v $(pwd)/agent/client.json:/app/client.json:ro \
  -v vpagent-buffer:/data/buffer \
  --network host \
  vpagent
```

**หรือรันแบบ Python ตรงๆ:**
```bash
pip install -r agent/requirements.txt
# ต้องมี ffmpeg ติดตั้งในระบบด้วย
apt install ffmpeg  # Ubuntu
VPAGENT_CONFIG=./agent/client.json python -m vpagent
```

Agent จะ:
- ส่ง heartbeat ไป backend ทุก 10 วินาที
- เปิด HTTP :7001 รับคำสั่ง `/start` `/stop` จาก Chrome Kiosk UI
- บันทึก MP4 พร้อม OSD overlay (order, timestamp, station)
- อัปโหลดเข้า backend อัตโนมัติ

### 6. ทดสอบที่โต๊ะจริง

1. Admin Web → Stations → ดูว่าโต๊ะ online หรือยัง
2. เปิด Chrome Kiosk ที่ `http://backend_ip:8080/client.html`
3. ลองสแกน badge + order → บันทึก → หยุด
4. ไปที่ Search → ดูคลิปในหน้าเว็บได้

---

## สถาปัตยกรรม

```
                ┌──────────────┐
                │  Admin Web   │ (admin.html + client.html)
                │   nginx:80   │
                └──────┬───────┘
                       │ /api/*
                       ▼
                ┌──────────────┐          ┌──────────────┐
                │  FastAPI     │─────────▶│  Postgres    │
                │  :8000       │          │  :5432       │
                └──────┬───────┘          └──────────────┘
                       │
                       │ /data/storage (volume)
                       ▼
                ┌──────────────┐
                │  Hot + Arch  │
                └──────▲───────┘
                       │ uploads via /api/recordings/upload
                       │
             ┌─────────┴─────────┐
             │                   │
      ┌──────┴──────┐     ┌──────┴──────┐
      │  vpagent    │     │  vpagent    │  ... 40 stations
      │  ffmpeg     │     │  ffmpeg     │
      │  :7001 (loc)│     │  :7001 (loc)│
      └──────┬──────┘     └──────┬──────┘
             │                   │
      ┌──────┴──────┐     ┌──────┴──────┐
      │  Dahua Cam  │     │  Dahua Cam  │
      │  RTSP :554  │     │  RTSP :554  │
      └─────────────┘     └─────────────┘
```

---

## โครงสร้างไฟล์

```
production/
├── docker-compose.yml       # orchestration
├── .env.example             # config template
├── README.md                # this file
├── nginx/default.conf       # reverse proxy config
├── backend/                 # FastAPI app
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── alembic/env.py       # DB migrations setup
│   └── app/
│       ├── main.py          # entry
│       ├── config.py        # env-driven settings
│       ├── database.py      # SQLAlchemy
│       ├── seed.py          # first-run admin + defaults
│       ├── _utils.py
│       ├── models/          # ORM models
│       ├── core/            # security, license, storage
│       └── api/             # routes (auth, stations, recordings, ...)
├── agent/                   # station agent
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── client.json.example
│   └── vpagent/
│       ├── __main__.py      # HTTP control + entry
│       ├── config.py
│       ├── recorder.py      # FFmpeg RTSP → MP4
│       ├── uploader.py      # retry queue to backend
│       └── heartbeat.py     # status reporter
├── web/                     # static site served by nginx
│   ├── index.html
│   ├── admin.html
│   ├── client.html
│   ├── license-gen.html
│   └── theme.css
└── scripts/
    └── build_production_web.sh   # rebuild web/ from demo_web/ if changed
```

---

## การใช้งาน API โดยตรง

API docs: **http://localhost:8080/api/docs** (Swagger UI)

ตัวอย่าง:

```bash
# Login
curl -X POST http://localhost:8080/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@abss.co.th","password":"admin123"}'

# → { "access_token": "eyJ...", "user": {...} }

# รายการโต๊ะ
TOKEN="eyJ..."
curl http://localhost:8080/api/stations -H "Authorization: Bearer $TOKEN"
```

---

## การ update

```bash
cd production
git pull   # หรือ copy ไฟล์ใหม่
docker compose build backend
docker compose up -d --force-recreate backend
```

Database migration (เมื่อมี alembic revision ใหม่):
```bash
docker compose exec backend alembic upgrade head
```

---

## ข้อจำกัดที่ยังมี (Phase 2)

สิ่งที่ยังไม่ได้ทำใน phase นี้ (จะทำต่อหลัง pilot):

- [ ] WebSocket real-time dashboard (ตอนนี้ polling)
- [ ] S3-compatible storage adapter (ตอนนี้ local filesystem)
- [ ] Retention job (archive/delete clips ตาม policy)
- [ ] Auto-update mechanism (OTA ให้ agent)
- [ ] mTLS ระหว่าง agent ↔ backend
- [ ] Share link + legal hold export
- [ ] HTTPS (ใส่ Let's Encrypt ผ่าน Caddy หรือ Traefik)

---

## Troubleshooting

### Backend ขึ้นไม่ได้

```bash
docker compose logs backend
# เช็ค error — ส่วนใหญ่คือ DB ยังไม่พร้อม → รอ 10 วินาที
```

### Agent เชื่อมต่อ camera ไม่ได้

```bash
# ทดสอบ RTSP URL ด้วย ffplay
ffplay "rtsp://admin:password@192.168.1.62:554/cam/realmonitor?channel=1&subtype=0"
```

### Database reset

```bash
docker compose down -v   # ลบ volume ทิ้ง (ระวัง: ข้อมูลหายหมด)
docker compose up -d
```

---

## Contact

ABSS Co., Ltd. · Product & Marketing
