# CPNS Tracker — MVP publik

## Preview statis di Vercel

Folder ini adalah root repo. Konfigurasi `vercel.json` memilih preset Other, melewati instalasi dan build, serta menyajikan folder `public/`. Permintaan `GET /api/data` membaca snapshot `public/data.json`. Snapshot awal kosong.

Untuk memperbarui preview, periksa dokumen resmi, isi salinan template CSV, lalu jalankan dari root repo:

```bash
python3 server.py import formasi-kerja.csv
python3 server.py export
```

Periksa perubahan pada `public/data.json`. Untuk dokumen revisi, rekonsiliasi entri lama di SQLite sebelum ekspor. Simpan snapshot di branch perubahan untuk deployment Preview. Periksa jumlah formasi, kuota, halaman sumber, favorit dan mode offline sebelum menggabungkannya ke `main`. Data diperbarui setiap kali snapshot baru diterbitkan. Waktu snapshot ditampilkan dalam WIB.

Untuk preview pertama gunakan deployment Preview. Aktifkan rilis produksi setelah minimal satu dokumen resmi diverifikasi. Pada Vercel, pilih direktori root `.` dan branch produksi `main`.

## Server dan collector lokal

Python 3.10+ tanpa dependensi runtime eksternal. Jalankan `python server.py`, buka http://localhost:8080. Atau `docker compose up --build`. Data SQLite tersimpan di data/tracker.db (Docker: volume /data). Untuk produksi gunakan reverse proxy HTTPS atau hosting container dengan volume persisten dan PORT sesuai host. Jangan expose database. PWA memerlukan HTTPS kecuali localhost. Android Chrome: menu Instal; iOS Safari: Bagikan > Tambah ke Layar Utama.

## Data resmi
Tidak ada formasi contoh. Isi import-template.csv berdasarkan dokumen asli yang telah diperiksa pengelola. Gunakan tanggal ISO YYYY-MM-DD, jurusan alternatif dipisah titik koma, halaman dokumen wajib, angka kuota/usia boleh kosong jika tidak diketahui. Satu baris per alokasi unik; jangan menduplikasi kuota untuk jurusan alternatif. Jalankan `python server.py import file.csv`. Impor adalah pernyataan verifikasi pengelola, bukan verifikasi otomatis. Untuk Docker: salin CSV dengan docker compose cp lalu docker compose exec tracker python server.py import /tmp/file.csv. Revisi/hapus data lama secara administratif setelah memeriksa dokumen revisi; importer belum menangani penghapusan otomatis.

`python server.py sync` mencari tautan CPNS pada halaman awal BKN, PANRB, Setneg; cek robots.txt, tidak login atau melewati CAPTCHA. Periksa izin dan konfigurasi URL sebelum mengaktifkan. Tidak ada jaminan halaman awal memuat seluruh pengumuman. Collector SSCASN dan JDIH mengikuti pembatasan sumber; API resmi, ekstraksi PDF, seluruh instansi, deteksi revisi, push notification, dan akun lintas perangkat belum diimplementasikan. Sumber perlu diverifikasi langsung sebelum produksi. Jangan menganggap tautan terdeteksi sebagai formasi terverifikasi. Tidak ada data pribadi dikirim ke backend; profil/favorit tersimpan lokal pada browser.

## Operasional
Backup SQLite dengan mekanisme backup SQLite, bukan menyalin saat transaksi aktif. Gunakan satu instance dengan volume persisten. Collector hanya untuk sumber publik yang diizinkan; jangan aktifkan bila syarat akses melarang. Untuk publik, gunakan reverse proxy dengan rate limiting, HTTPS dan monitoring. Jadwal hanya menampilkan deadline yang diimpor. Ekspor CSV dapat dibuka di Excel. Rekomendasi mencocokkan jenjang/jurusan secara persis dan batas usia yang diketahui, bukan penilaian seluruh syarat. Mode offline menampilkan salinan terakhir. Belum ada pengujian browser lintas perangkat atau integrasi live.

## Sinkronisasi manual berbagai sumber

Jalankan dari root proyek:

```bash
python3 server.py sync --export
python3 server.py sync --source bkn --export
python3 -m unittest discover -s tests -v
```

ID sumber tersedia pada bantuan `python3 server.py sync --help`. Tambahkan URL resmi ke `extra_urls` sumber terkait bila pengumuman tidak ditemukan di halaman awal. Setiap domain tujuan harus tercantum dalam `domains`. Collector mengikuti robots.txt, batas pengambilan, dan verifikasi TLS. Tampilan Sumber memuat hasil akses terbaru. Situs dinamis dapat memerlukan URL dokumen publik yang dimasukkan pengelola.

SQLite, PDF asli, dan riwayat checksum disimpan di `data/`, di luar Git. Cadangkan seluruh direktori tersebut. Snapshot hanya memuat metadata publik, tautan sumber, lampiran, versi, dan status. `announcements` menambahkan `first_seen_at` dan `published_at` yang nullable. `sync_log` menambahkan `last_success_at` dan alasan umum. API `GET /api/data` menambahkan array `documents` dan `attachments`. Hasil collector berlabel perlu diperiksa.

Periksa snapshot sebelum deploy. Sinkronisasi ulang mempertahankan pengumuman lama dan formasi impor. PDF dengan isi berubah mendapat versi baru. Kesalahan sumber tidak menghapus data terakhir. Dua proses sync bersamaan ditolak. Sinkronisasi berjalan manual, lalu pengelola menerbitkan snapshot ke Vercel melalui CLI.

Konfigurasi lama `AUTO_SYNC` dan `SYNC_INTERVAL` digantikan perintah manual di atas.
