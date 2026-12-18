from datetime import datetime, date, time, timedelta
from calendar import monthrange
from functools import wraps
from io import BytesIO
import os

from flask import Flask, render_template, request, redirect, url_for, flash, send_file, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import UniqueConstraint

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-this-secret")
database_url = os.environ.get("DATABASE_URL", "sqlite:///absensi.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "false").lower() == "true"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Silakan login terlebih dahulu."

TARIF_HARIAN = 138000
JAM_MASUK = time(8, 0)
TARIF_LEMBUR_PER_JAM = 20000

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="karyawan")
    karyawan_id = db.Column(db.Integer, db.ForeignKey("karyawan.id"), nullable=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Karyawan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(120), nullable=False)
    alamat = db.Column(db.Text, default="")
    telepon = db.Column(db.String(30), default="")
    jabatan = db.Column(db.String(80), default="")
    aktif = db.Column(db.Boolean, default=True)
    user = db.relationship("User", backref="karyawan", uselist=False)

class Absensi(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    karyawan_id = db.Column(db.Integer, db.ForeignKey("karyawan.id"), nullable=False)
    tanggal = db.Column(db.Date, nullable=False, default=date.today)
    jam_masuk = db.Column(db.DateTime)
    jam_pulang = db.Column(db.DateTime)
    status = db.Column(db.String(20), default="Hadir")
    jam_lembur = db.Column(db.Float, default=0)
    karyawan = db.relationship("Karyawan", backref="absensi")
    __table_args__ = (UniqueConstraint("karyawan_id", "tanggal", name="unique_absensi_harian"),)

class Pengeluaran(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tanggal = db.Column(db.Date, nullable=False, default=date.today)
    kategori = db.Column(db.String(100), nullable=False)
    jumlah = db.Column(db.Integer, nullable=False)
    keterangan = db.Column(db.Text, default="")

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapper

def periode_range(tahun, bulan, periode):
    akhir = monthrange(tahun, bulan)[1]
    if periode == "1":
        return date(tahun, bulan, 1), date(tahun, bulan, 15)
    return date(tahun, bulan, 16), date(tahun, bulan, akhir)

def rupiah(angka):
    return "Rp{:,.0f}".format(angka or 0).replace(",", ".")

@app.context_processor
def utility_processor():
    return {"rupiah": rupiah, "tahun_sekarang": date.today().year}

@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Username atau password salah.", "danger")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    hari_ini = date.today()
    hadir = Absensi.query.filter_by(tanggal=hari_ini, status="Hadir").count()
    total_karyawan = Karyawan.query.filter_by(aktif=True).count()
    labels = []
    attendance_values = []
    for offset in range(6, -1, -1):
        day = hari_ini - timedelta(days=offset)
        labels.append(day.strftime("%d/%m"))
        attendance_values.append(Absensi.query.filter_by(tanggal=day).filter(
            Absensi.status.in_(["Hadir", "Terlambat"])).count())
    if current_user.role == "karyawan":
        return render_template("dashboard.html", total_karyawan=total_karyawan, hadir=hadir,
                               absensi_saya=Absensi.query.filter_by(karyawan_id=current_user.karyawan_id)
                               .order_by(Absensi.tanggal.desc()).limit(7).all(),
                               labels=labels, attendance_values=attendance_values,
                               total_pengeluaran=0, total_gaji=0)
    awal_bulan = date(hari_ini.year, hari_ini.month, 1)
    pengeluaran_bulan = Pengeluaran.query.filter(Pengeluaran.tanggal >= awal_bulan,
                                                  Pengeluaran.tanggal <= hari_ini).all()
    total_pengeluaran = sum(p.jumlah for p in pengeluaran_bulan)
    total_gaji = 0
    for k in Karyawan.query.filter_by(aktif=True).all():
        rows = Absensi.query.filter(Absensi.karyawan_id == k.id,
                    Absensi.tanggal >= awal_bulan, Absensi.tanggal <= hari_ini,
                    Absensi.status.in_(["Hadir", "Terlambat"])).all()
        total_gaji += len(rows) * TARIF_HARIAN + int(sum(a.jam_lembur or 0 for a in rows) * TARIF_LEMBUR_PER_JAM)
    return render_template("dashboard.html", total_karyawan=total_karyawan, hadir=hadir,
                           absensi_saya=[], labels=labels, attendance_values=attendance_values,
                           total_pengeluaran=total_pengeluaran, total_gaji=total_gaji)

@app.route("/karyawan")
@admin_required
def daftar_karyawan():
    data = Karyawan.query.order_by(Karyawan.nama).all()
    return render_template("karyawan.html", data=data)

@app.route("/karyawan/tambah", methods=["GET", "POST"])
@admin_required
def tambah_karyawan():
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not nama or not username or len(password) < 6:
            flash("Nama, username, dan password minimal 6 karakter wajib diisi.", "danger")
            return redirect(url_for("tambah_karyawan"))
        if User.query.filter_by(username=username).first():
            flash("Username sudah digunakan.", "danger")
            return redirect(url_for("tambah_karyawan"))
        k = Karyawan(nama=nama, alamat=request.form.get("alamat"), telepon=request.form.get("telepon"),
                     jabatan=request.form.get("jabatan"))
        db.session.add(k)
        db.session.flush()
        u = User(username=username, role="karyawan", karyawan_id=k.id)
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        flash("Data karyawan berhasil ditambahkan.", "success")
        return redirect(url_for("daftar_karyawan"))
    return render_template("form_karyawan.html", k=None)

@app.route("/karyawan/<int:id>/edit", methods=["GET", "POST"])
@admin_required
def edit_karyawan(id):
    k = db.get_or_404(Karyawan, id)
    if request.method == "POST":
        k.nama = request.form.get("nama", "").strip()
        k.alamat = request.form.get("alamat", "")
        k.telepon = request.form.get("telepon", "")
        k.jabatan = request.form.get("jabatan", "")
        k.aktif = request.form.get("aktif") == "on"
        db.session.commit()
        flash("Data karyawan diperbarui.", "success")
        return redirect(url_for("daftar_karyawan"))
    return render_template("form_karyawan.html", k=k)

@app.route("/karyawan/<int:id>/hapus", methods=["POST"])
@admin_required
def hapus_karyawan(id):
    k = db.get_or_404(Karyawan, id)
    if k.user:
        db.session.delete(k.user)
    db.session.delete(k)
    db.session.commit()
    flash("Data karyawan dihapus.", "success")
    return redirect(url_for("daftar_karyawan"))

@app.route("/absensi", methods=["GET", "POST"])
@login_required
def absensi():
    if current_user.role == "admin":
        data = Absensi.query.order_by(Absensi.tanggal.desc()).limit(100).all()
        return render_template("absensi.html", data=data, milik_saya=False)
    k_id = current_user.karyawan_id
    if not k_id:
        abort(403)
    hari_ini = date.today()
    record = Absensi.query.filter_by(karyawan_id=k_id, tanggal=hari_ini).first()
    if request.method == "POST":
        aksi = request.form.get("aksi")
        sekarang = datetime.now()
        if not record:
            if aksi != "masuk":
                flash("Silakan absen masuk terlebih dahulu.", "warning")
            else:
                status = "Terlambat" if sekarang.time() > JAM_MASUK else "Hadir"
                record = Absensi(karyawan_id=k_id, tanggal=hari_ini, jam_masuk=sekarang, status=status)
                db.session.add(record)
                db.session.commit()
                flash("Absen masuk berhasil dicatat.", "success")
        elif aksi == "pulang":
            if record.jam_pulang:
                flash("Anda sudah melakukan absen pulang hari ini.", "warning")
            elif not record.jam_masuk:
                flash("Anda belum absen masuk.", "warning")
            else:
                record.jam_pulang = sekarang
                batas_lembur = datetime.combine(hari_ini, time(17, 0))
                record.jam_lembur = max(0, (sekarang - batas_lembur).total_seconds() / 3600)
                db.session.commit()
                flash("Absen pulang berhasil dicatat.", "success")
        else:
            flash("Pilihan absensi tidak valid.", "danger")
        return redirect(url_for("absensi"))
    data = Absensi.query.filter_by(karyawan_id=k_id).order_by(Absensi.tanggal.desc()).limit(30).all()
    return render_template("absensi.html", data=data, milik_saya=True, record=record)

@app.route("/penggajian")
@admin_required
def penggajian():
    tahun = request.args.get("tahun", date.today().year, type=int)
    bulan = request.args.get("bulan", date.today().month, type=int)
    periode = request.args.get("periode", "1")
    mulai, selesai = periode_range(tahun, bulan, periode)
    hasil = []
    for k in Karyawan.query.filter_by(aktif=True).order_by(Karyawan.nama).all():
        records = Absensi.query.filter(Absensi.karyawan_id == k.id,
                    Absensi.tanggal >= mulai, Absensi.tanggal <= selesai,
                    Absensi.status.in_(["Hadir", "Terlambat"])).all()
        hadir = len(records)
        lembur = sum(a.jam_lembur or 0 for a in records)
        total = hadir * TARIF_HARIAN + int(lembur * TARIF_LEMBUR_PER_JAM)
        hasil.append({"karyawan": k, "hadir": hadir, "lembur": round(lembur, 2), "total": total})
    pengeluaran = Pengeluaran.query.filter(Pengeluaran.tanggal >= mulai,
                                           Pengeluaran.tanggal <= selesai).all()
    total_pengeluaran = sum(p.jumlah for p in pengeluaran)
    return render_template("penggajian.html", hasil=hasil, mulai=mulai, selesai=selesai,
                           tahun=tahun, bulan=bulan, periode=periode,
                           total_pengeluaran=total_pengeluaran,
                           total_gaji=sum(x["total"] for x in hasil))

@app.route("/pengeluaran", methods=["GET", "POST"])
@admin_required
def pengeluaran():
    if request.method == "POST":
        try:
            jumlah = int(request.form.get("jumlah", "0"))
            tanggal = date.fromisoformat(request.form.get("tanggal"))
            kategori = request.form.get("kategori", "").strip()
            if jumlah <= 0 or not kategori:
                raise ValueError()
            item = Pengeluaran(tanggal=tanggal, kategori=kategori, jumlah=jumlah,
                               keterangan=request.form.get("keterangan", ""))
            db.session.add(item)
            db.session.commit()
            flash("Pengeluaran berhasil disimpan.", "success")
        except (ValueError, TypeError):
            flash("Periksa kembali tanggal, kategori, dan jumlah pengeluaran.", "danger")
        return redirect(url_for("pengeluaran"))
    data = Pengeluaran.query.order_by(Pengeluaran.tanggal.desc()).all()
    return render_template("pengeluaran.html", data=data)

@app.route("/laporan")
@admin_required
def laporan():
    return render_template("laporan.html")

@app.route("/export/excel")
@admin_required
def export_excel():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    tahun = request.args.get("tahun", date.today().year, type=int)
    bulan = request.args.get("bulan", date.today().month, type=int)
    periode = request.args.get("periode", "1")
    mulai, selesai = periode_range(tahun, bulan, periode)
    wb = Workbook()
    ws = wb.active
    ws.title = "Rekap Gaji"
    ws.append(["Nama Karyawan", "Jumlah Hadir", "Jam Lembur", "Tarif/Hari", "Total Gaji"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="2457A7")
    for k in Karyawan.query.filter_by(aktif=True).all():
        rows = Absensi.query.filter(Absensi.karyawan_id == k.id,
                Absensi.tanggal >= mulai, Absensi.tanggal <= selesai,
                Absensi.status.in_(["Hadir", "Terlambat"])).all()
        hadir = len(rows)
        lembur = sum(a.jam_lembur or 0 for a in rows)
        total = hadir * TARIF_HARIAN + int(lembur * TARIF_LEMBUR_PER_JAM)
        ws.append([k.nama, hadir, round(lembur, 2), TARIF_HARIAN, total])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 22
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, as_attachment=True,
                     download_name=f"rekap_gaji_{tahun}_{bulan}_periode_{periode}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@app.route("/export/pdf")
@admin_required
def export_pdf():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    tahun = request.args.get("tahun", date.today().year, type=int)
    bulan = request.args.get("bulan", date.today().month, type=int)
    periode = request.args.get("periode", "1")
    mulai, selesai = periode_range(tahun, bulan, periode)
    rows = [["Nama Karyawan", "Hadir", "Lembur (jam)", "Tarif/Hari", "Total Gaji"]]
    for k in Karyawan.query.filter_by(aktif=True).all():
        records = Absensi.query.filter(Absensi.karyawan_id == k.id,
            Absensi.tanggal >= mulai, Absensi.tanggal <= selesai,
            Absensi.status.in_(["Hadir", "Terlambat"])).all()
        hadir = len(records)
        lembur = sum(a.jam_lembur or 0 for a in records)
        total = hadir * TARIF_HARIAN + int(lembur * TARIF_LEMBUR_PER_JAM)
        rows.append([k.nama, hadir, f"{lembur:.2f}", rupiah(TARIF_HARIAN), rupiah(total)])
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4))
    styles = getSampleStyleSheet()
    elements = [Paragraph("Laporan Penggajian Karyawan", styles["Title"]),
                Paragraph(f"Periode {mulai.strftime('%d-%m-%Y')} s.d. {selesai.strftime('%d-%m-%Y')}", styles["Normal"]),
                Spacer(1, 16)]
    table = Table(rows, repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#2457A7")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("GRID", (0,0), (-1,-1), .5, colors.grey),
        ("PADDING", (0,0), (-1,-1), 7)]))
    elements.append(table)
    doc.build(elements)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True,
        download_name=f"rekap_gaji_{tahun}_{bulan}_periode_{periode}.pdf",
        mimetype="application/pdf")

def init_db():
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username=os.environ.get("ADMIN_USERNAME", "admin")).first():
            admin = User(username=os.environ.get("ADMIN_USERNAME", "admin"), role="admin")
            admin.set_password(os.environ.get("ADMIN_PASSWORD", "admin123"))
            db.session.add(admin)
            db.session.commit()

# Gunicorn imports app.py directly, so initialize tables during application startup.
init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
