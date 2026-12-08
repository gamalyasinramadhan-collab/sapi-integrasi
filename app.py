from functools import wraps
import io
import os
import re
from datetime import datetime
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    send_file,
    flash,
    session,
)
import psycopg
from psycopg.rows import dict_row
import qrcode

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-kandang-id-2026")
PEDAGANG_PASSWORD = os.environ.get("PEDAGANG_PASSWORD", "sapi123")
DEFAULT_DATABASE_URL = (
    "postgresql://neondb_owner:npg_TPwckCHz0lh8@"
    "ep-wandering-silence-bijd2s9u-pooler.c-5.ap-southeast-1.aws.neon.tech/"
    "neondb?sslmode=require&channel_binding=require"
)
DATABASE_URL = os.environ.get("DATABASE_URL") or DEFAULT_DATABASE_URL

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CATTLE_IMG_DIR = os.path.join(BASE_DIR, "static", "images", "cattle")
ALLOWED_IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}

SEED_CATTLE = [
    {
        "code": "SP-001",
        "name": "Bima",
        "breed": "Simental",
        "age_months": 24,
        "price_idr": 24500000,
        "weight_kg": 485.0,
        "temp_c": 38.4,
        "activity_score": 92,
        "status": "Sehat",
        "notes": "Nafsu makan sangat baik, postur proporsional, vaksin lengkap, siap dipantau pembeli.",
        "updated_at": "2026-12-08 19:30",
        "image_file": None,
    },
    {
        "code": "SP-002",
        "name": "Melati",
        "breed": "PO (Peranakan Ongole)",
        "age_months": 18,
        "price_idr": 18000000,
        "weight_kg": 350.0,
        "temp_c": 39.8,
        "activity_score": 41,
        "status": "Buruk / Sakit",
        "notes": "Suhu tubuh terdeteksi naik dan skor aktivitas turun; sedang dalam pengawasan ketat pedagang.",
        "updated_at": "2026-12-08 19:45",
        "image_file": None,
    },
    {
        "code": "SP-003",
        "name": "Arjuna",
        "breed": "Limousin",
        "age_months": 21,
        "price_idr": 26800000,
        "weight_kg": 512.5,
        "temp_c": 39.1,
        "activity_score": 66,
        "status": "Perlu Perhatian",
        "notes": "Aktivitas sedikit melambat setelah cuaca berubah; dipantau berkala oleh tim kandang.",
        "updated_at": "2026-12-08 20:00",
        "image_file": None,
    },
    {
        "code": "SP-004",
        "name": "Kencana",
        "breed": "Brahman",
        "age_months": 22,
        "price_idr": 23200000,
        "weight_kg": 460.0,
        "temp_c": 38.3,
        "activity_score": 89,
        "status": "Sehat",
        "notes": "Gerak lincah, bulu bersih, hasil estimasi bobot stabil dan kondisi prima.",
        "updated_at": "2026-12-08 20:15",
        "image_file": None,
    },
    {
        "code": "SP-005",
        "name": "Satria",
        "breed": "Bali",
        "age_months": 19,
        "price_idr": 17500000,
        "weight_kg": 335.0,
        "temp_c": 38.5,
        "activity_score": 88,
        "status": "Sehat",
        "notes": "Adaptasi kandang sangat baik, pakan hijauan dan konsentrat habis sesuai jadwal.",
        "updated_at": "2026-12-08 20:30",
        "image_file": None,
    },
    {
        "code": "SP-006",
        "name": "Rembulan",
        "breed": "FH (Friesian Holstein)",
        "age_months": 20,
        "price_idr": 21800000,
        "weight_kg": 428.0,
        "temp_c": 39.6,
        "activity_score": 46,
        "status": "Buruk / Sakit",
        "notes": "Terpantau lesu dengan suhu sedikit tinggi; sedang diperiksa dan dipisahkan sementara.",
        "updated_at": "2026-12-08 20:45",
        "image_file": None,
    },
]

SEED_ALERTS = [
    {
        "code": "SP-006",
        "name": "Rembulan",
        "message": "Kondisi Buruk / Sakit terdeteksi (Suhu 39.6°C, Aktivitas 46/100)",
        "time": "2026-12-08 20:45",
    },
    {
        "code": "SP-002",
        "name": "Melati",
        "message": "Kondisi Buruk / Sakit terdeteksi (Suhu 39.8°C, Aktivitas 41/100)",
        "time": "2026-12-08 19:45",
    },
    {
        "code": "SP-003",
        "name": "Arjuna",
        "message": "Perlu Perhatian terdeteksi (Suhu 39.1°C, Aktivitas 66/100)",
        "time": "2026-12-08 20:00",
    },
]

_db_ready = False


def get_conn():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_db():
    global _db_ready
    if _db_ready:
        return
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS cattle (
                    code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    breed TEXT NOT NULL,
                    age_months INTEGER NOT NULL,
                    price_idr BIGINT NOT NULL,
                    weight_kg DOUBLE PRECISION NOT NULL,
                    temp_c DOUBLE PRECISION NOT NULL,
                    activity_score INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    image_file TEXT
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id SERIAL PRIMARY KEY,
                    code TEXT NOT NULL,
                    name TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            cur.execute("SELECT COUNT(*) AS cnt FROM cattle;")
            row = cur.fetchone()
            if row and row["cnt"] == 0:
                for cow in SEED_CATTLE:
                    cur.execute(
                        """
                        INSERT INTO cattle (
                            code, name, breed, age_months, price_idr, weight_kg,
                            temp_c, activity_score, status, notes, updated_at, image_file
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (code) DO NOTHING;
                        """,
                        (
                            cow["code"],
                            cow["name"],
                            cow["breed"],
                            cow["age_months"],
                            cow["price_idr"],
                            cow["weight_kg"],
                            cow["temp_c"],
                            cow["activity_score"],
                            cow["status"],
                            cow["notes"],
                            cow["updated_at"],
                            cow["image_file"],
                        ),
                    )
                for alert in reversed(SEED_ALERTS):
                    cur.execute(
                        """
                        INSERT INTO alerts (code, name, message, created_at)
                        VALUES (%s, %s, %s, %s);
                        """,
                        (alert["code"], alert["name"], alert["message"], alert["time"]),
                    )
        conn.commit()
    _db_ready = True


def fetch_all_cattle() -> list[dict]:
    init_db()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM cattle ORDER BY code ASC;")
            return list(cur.fetchall())


def fetch_cattle(code: str) -> dict | None:
    init_db()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM cattle WHERE LOWER(code) = LOWER(%s);", (code,))
            return cur.fetchone()


def fetch_alerts(limit: int = 12) -> list[dict]:
    init_db()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT code, name, message, created_at AS time FROM alerts ORDER BY id DESC LIMIT %s;",
                (limit,),
            )
            return list(cur.fetchall())


def insert_alert(code: str, name: str, message: str, time_str: str):
    init_db()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO alerts (code, name, message, created_at) VALUES (%s, %s, %s, %s);",
                (code, name, message, time_str),
            )
        conn.commit()


def pedagang_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("pedagang_logged_in"):
            flash("Silakan masukkan password pedagang terlebih dahulu.", "warning")
            return redirect(url_for("pedagang_login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def evaluate_status(temp_c: float, activity_score: int, manual_status: str | None = None) -> str:
    if manual_status in {"Sehat", "Perlu Perhatian", "Buruk / Sakit"}:
        return manual_status
    if temp_c >= 39.5 or activity_score < 50:
        return "Buruk / Sakit"
    if temp_c >= 39.0 or activity_score < 70:
        return "Perlu Perhatian"
    return "Sehat"


def make_code(name: str, existing_codes: set[str]) -> str:
    slug = re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")[:8] or "SAPI"
    base = f"SP-{slug}"
    if base not in existing_codes:
        return base
    idx = 2
    while f"{base}-{idx}" in existing_codes:
        idx += 1
    return f"{base}-{idx}"


def save_cattle_photo(file_storage, code: str) -> str | None:
    if not file_storage or not file_storage.filename:
        return None
    ext = os.path.splitext(file_storage.filename)[1].lower()
    if ext not in ALLOWED_IMG_EXT:
        return None
    if os.environ.get("VERCEL"):
        return None
    os.makedirs(CATTLE_IMG_DIR, exist_ok=True)
    filename = f"{code}{ext}"
    save_path = os.path.join(CATTLE_IMG_DIR, filename)
    file_storage.save(save_path)
    return filename


def resolve_cattle_image_url(cow: dict) -> str | None:
    if cow.get("image_file"):
        candidate = os.path.join(CATTLE_IMG_DIR, cow["image_file"])
        if os.path.exists(candidate):
            return url_for("static", filename=f"images/cattle/{cow['image_file']}")
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        auto_file = f"{cow['code']}{ext}"
        if os.path.exists(os.path.join(CATTLE_IMG_DIR, auto_file)):
            return url_for("static", filename=f"images/cattle/{auto_file}")
    default_cow = os.path.join(BASE_DIR, "static", "images", "cattle-default.jpg")
    if os.path.exists(default_cow):
        return url_for("static", filename="images/cattle-default.jpg")
    return None


def resolve_hero_image_url() -> str | None:
    hero_path = os.path.join(BASE_DIR, "static", "images", "hero-kandang.jpg")
    if os.path.exists(hero_path):
        return url_for("static", filename="images/hero-kandang.jpg")
    return None


@app.route("/")
def index():
    all_cattle = fetch_all_cattle()
    status_filter = request.args.get("status", "Semua")
    search_q = request.args.get("q", "").strip().lower()

    filtered = all_cattle
    if status_filter != "Semua":
        filtered = [c for c in filtered if c["status"] == status_filter]
    if search_q:
        filtered = [
            c
            for c in filtered
            if search_q in c["name"].lower()
            or search_q in c["code"].lower()
            or search_q in c["breed"].lower()
        ]

    cards = []
    for cow in filtered:
        item = dict(cow)
        item["photo_url"] = resolve_cattle_image_url(cow)
        cards.append(item)

    avg_weight = (
        round(sum(c["weight_kg"] for c in all_cattle) / len(all_cattle), 1)
        if all_cattle
        else 0
    )

    return render_template(
        "index.html",
        cattle_list=cards,
        status_filter=status_filter,
        search_q=search_q,
        hero_url=resolve_hero_image_url(),
        total_count=len(all_cattle),
        healthy_count=sum(1 for c in all_cattle if c["status"] == "Sehat"),
        avg_weight=avg_weight,
    )


@app.route("/sapi/<code>")
def sapi_detail(code):
    cow = fetch_cattle(code)
    if not cow:
        return render_template("sapi_detail.html", cow=None, code=code, photo_url=None), 404

    item = dict(cow)
    photo_url = resolve_cattle_image_url(cow)
    return render_template("sapi_detail.html", cow=item, code=cow["code"], photo_url=photo_url)


@app.route("/qr/<code>.png")
def qr_png(code):
    cow = fetch_cattle(code)
    if not cow:
        return "Sapi tidak ditemukan", 404

    base_url = os.environ.get("QR_BASE_URL", request.host_url).rstrip("/")
    target_url = f"{base_url}/sapi/{cow['code']}"

    qr = qrcode.QRCode(border=2, box_size=8)
    qr.add_data(target_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f3d2e", back_color="#ffffff")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.route("/pedagang/login", methods=["GET", "POST"])
def pedagang_login():
    if session.get("pedagang_logged_in"):
        return redirect(url_for("pedagang"))

    next_url = request.args.get("next") or request.form.get("next") or url_for("pedagang")
    if not next_url.startswith("/"):
        next_url = url_for("pedagang")

    if request.method == "POST":
        password_input = request.form.get("password", "")
        if password_input == PEDAGANG_PASSWORD:
            session["pedagang_logged_in"] = True
            flash("Berhasil masuk ke dashboard pedagang.", "success")
            return redirect(next_url)
        flash("Password pedagang salah. Silakan coba lagi.", "danger")

    return render_template("pedagang_login.html", next_url=next_url)


@app.route("/pedagang/logout")
def pedagang_logout():
    session.pop("pedagang_logged_in", None)
    flash("Anda telah keluar dari mode pedagang.", "info")
    return redirect(url_for("index"))


@app.route("/pedagang", methods=["GET", "POST"])
@pedagang_required
def pedagang():
    if request.method == "POST":
        action = request.form.get("action")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

        if action == "add_cattle":
            name = request.form.get("name", "").strip()
            breed = request.form.get("breed", "Simental").strip()
            age_months = int(request.form.get("age_months", 12) or 12)
            price_idr = int(request.form.get("price_idr", 15000000) or 15000000)
            weight_kg = float(request.form.get("weight_kg", 300) or 300)
            temp_c = float(request.form.get("temp_c", 38.5) or 38.5)
            activity_score = int(request.form.get("activity_score", 85) or 85)
            notes = request.form.get("notes", "").strip() or "Data awal terdaftar."

            if not name:
                flash("Nama sapi wajib diisi agar tidak tertukar.", "danger")
                return redirect(url_for("pedagang"))

            existing_codes = {c["code"] for c in fetch_all_cattle()}
            code = make_code(name, existing_codes)
            saved_photo = save_cattle_photo(request.files.get("photo"), code)
            status = evaluate_status(temp_c, activity_score)

            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO cattle (
                            code, name, breed, age_months, price_idr, weight_kg,
                            temp_c, activity_score, status, notes, updated_at, image_file
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                        """,
                        (
                            code,
                            name,
                            breed,
                            age_months,
                            price_idr,
                            weight_kg,
                            temp_c,
                            activity_score,
                            status,
                            notes,
                            now_str,
                            saved_photo,
                        ),
                    )
                conn.commit()

            if status in {"Buruk / Sakit", "Perlu Perhatian"}:
                insert_alert(
                    code,
                    name,
                    f"Sapi '{name}' terdeteksi {status} (Suhu {temp_c}°C, Aktivitas {activity_score})",
                    now_str,
                )
            flash(f"Sapi '{name}' ({code}) berhasil disimpan ke database.", "success")
            return redirect(url_for("pedagang"))

        elif action == "update_reading":
            code = request.form.get("code", "")
            cow = fetch_cattle(code)
            if not cow:
                flash("Data sapi tidak ditemukan.", "danger")
                return redirect(url_for("pedagang"))

            weight_kg = float(request.form.get("weight_kg", cow["weight_kg"]) or cow["weight_kg"])
            temp_c = float(request.form.get("temp_c", cow["temp_c"]) or cow["temp_c"])
            activity_score = int(
                request.form.get("activity_score", cow["activity_score"]) or cow["activity_score"]
            )
            notes = request.form.get("notes", cow["notes"]).strip()
            manual_status = request.form.get("status_override", "auto")

            saved_photo = save_cattle_photo(request.files.get("photo"), cow["code"])
            image_file = saved_photo if saved_photo else cow["image_file"]

            new_status = evaluate_status(
                temp_c,
                activity_score,
                None if manual_status == "auto" else manual_status,
            )

            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE cattle
                        SET weight_kg = %s, temp_c = %s, activity_score = %s,
                            notes = %s, status = %s, updated_at = %s, image_file = %s
                        WHERE code = %s;
                        """,
                        (
                            weight_kg,
                            temp_c,
                            activity_score,
                            notes,
                            new_status,
                            now_str,
                            image_file,
                            cow["code"],
                        ),
                    )
                conn.commit()

            if new_status in {"Buruk / Sakit", "Perlu Perhatian"}:
                insert_alert(
                    cow["code"],
                    cow["name"],
                    f"{cow['name']} ({cow['code']}) berstatus {new_status} — Berat {weight_kg} kg, Suhu {temp_c}°C, Aktivitas {activity_score}",
                    now_str,
                )

            flash(f"Kondisi '{cow['name']}' diperbarui menjadi '{new_status}'.", "info")
            return redirect(url_for("pedagang"))

    cards = []
    for cow in fetch_all_cattle():
        item = dict(cow)
        item["photo_url"] = resolve_cattle_image_url(cow)
        cards.append(item)

    return render_template("pedagang.html", cattle_list=cards, alerts=fetch_alerts(12))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)