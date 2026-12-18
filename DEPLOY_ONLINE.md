# Menyiapkan AbsensiKita agar dapat diakses online

Project ini telah disiapkan untuk menggunakan PostgreSQL melalui `DATABASE_URL` dan Gunicorn melalui `Procfile`. File SQLite lokal tidak otomatis menjadi database online.

## Langkah umum deployment ke Render

1. Buat akun Render dan akun GitHub.
2. Buat repository GitHub baru, lalu unggah seluruh isi folder project ini.
3. Di Render, buat PostgreSQL database baru.
4. Buat Web Service dari repository GitHub tersebut.
5. Build Command: `pip install -r requirements.txt`
6. Start Command: `gunicorn app:app`
7. Tambahkan environment variables:
   - `DATABASE_URL`: Internal Database URL dari PostgreSQL Render.
   - `SECRET_KEY`: string acak panjang dan rahasia.
   - `ADMIN_USERNAME`: username admin yang diinginkan.
   - `ADMIN_PASSWORD`: password admin yang kuat.
   - `COOKIE_SECURE`: `true` jika website sudah menggunakan HTTPS.
8. Deploy dan buka URL HTTPS yang diberikan Render.

## Penting tentang akun admin
Akun admin awal hanya dibuat jika username admin yang ditentukan belum ada di database. Jika memakai database baru dan tidak mengatur variabel admin, akun awal adalah `admin` / `admin123`. Ganti dengan kredensial kuat melalui environment variables sebelum dipakai.

## Penting tentang data lama
Database SQLite di komputer tidak otomatis ikut terunggah. Data karyawan/absensi lama perlu dimigrasikan secara terencana ke PostgreSQL. Jangan menghapus database lokal sebelum backup dan migrasi diverifikasi.

## Batasan sebelum dipakai sungguhan
Ini adalah paket awal untuk deployment dan uji coba, bukan audit keamanan produksi. Sebelum digunakan untuk data karyawan sebenarnya, tambahkan perlindungan CSRF pada seluruh formulir, pembatasan percobaan login, fitur ganti/reset password, validasi kebijakan lembur/izin, backup database berkala, dan pengujian hak akses. Waktu absensi memakai waktu server; lokasi GPS belum diterapkan dan tidak dapat dianggap sebagai bukti lokasi kerja.
