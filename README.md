# AbsensiKita V2 — Dashboard Modern

Versi ini memperbarui tampilan menjadi sidebar biru-putih, dashboard ringkasan, dan grafik kehadiran 7 hari terakhir. Backend absensi/penggajian dari versi sebelumnya tetap digunakan.

## Menjalankan
1. Ekstrak ZIP.
2. Buka terminal di folder project.
3. Jalankan `pip install -r requirements.txt`.
4. Jalankan `python app.py`.
5. Buka `http://127.0.0.1:5000`.

Login awal: `admin` / `admin123`.

Catatan: data dashboard berasal dari database lokal SQLite. Jam masuk 08.00, batas lembur 17.00, dan tarif lembur contoh Rp20.000/jam adalah nilai awal yang perlu disesuaikan dengan kebijakan tempat kerja. Ganti password admin dan SECRET_KEY sebelum deployment.


Untuk panduan deployment online, baca `DEPLOY_ONLINE.md`.
