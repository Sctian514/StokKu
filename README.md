# StokKu

StokKu membantu UMKM mencatat barang masuk dan keluar, membandingkan stok fisik
dengan saldo sistem, dan mengunduh laporan Excel. Perubahan saldo dan riwayatnya
disimpan dalam satu transaksi PostgreSQL.

![Dashboard admin dengan nilai stok, grafik transaksi, dan produk paling aktif](docs/screenshots/dashboard.png)

## Fitur dan teknologi

| Kebutuhan | Implementasi |
| --- | --- |
| Katalog | Produk, kategori, pemasok, foto barang, pencarian, filter, pengurutan, paginasi HTMX, dan pengarsipan |
| Operasional | Staf melihat produk aktif dan mencatat stok masuk/keluar. Admin juga mengelola pengguna, katalog, riwayat dan opname |
| Rekonsiliasi | Opname draf menyimpan hitungan fisik. Finalisasi menghasilkan penyesuaian untuk setiap selisih, dan meminta hitung ulang jika saldo sistem berubah |
| Pelaporan | Nilai stok aktif berdasarkan harga beli, stok menipis, grafik transaksi 30 hari, lima produk paling aktif, ekspor stok dan riwayat dengan filter |
| Integrasi | REST API Django REST Framework, OpenAPI dan Swagger UI |

Backend menggunakan Python 3.12, Django 5.2, PostgreSQL 16, django-environ, dan
openpyxl. Antarmuka menggunakan Django Templates, HTMX, Tailwind CSS dan Alpine.js.
Pengujian menggunakan pytest-django dengan PostgreSQL.

![Katalog produk demo dengan saldo aman, menipis, dan habis](docs/screenshots/catalog.png)

## Menjalankan di PowerShell

Siapkan Docker dengan Compose dan kontainer Linux. Jalankan dari root proyek.
Perintah berikut membuat kredensial lokal pada penggunaan pertama.

```powershell
if (!(Test-Path .env)) {
    $template = Get-Content -Raw .env.example
    foreach ($key in 'DJANGO_SECRET_KEY', 'POSTGRES_PASSWORD') {
        $bytes = New-Object byte[] 48
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
        $template = $template.Replace("$key=", "$key=" + [Convert]::ToBase64String($bytes))
    }
    [IO.File]::WriteAllText((Join-Path $PWD '.env'), $template)
}
docker compose up --build -d
docker compose exec web python manage.py check
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_demo
docker compose exec web python manage.py showmigrations accounts inventory
Invoke-RestMethod http://127.0.0.1:8000/health/
```

Jika koneksi berhasil, endpoint mengembalikan HTTP 200 dengan `{"database":"ok"}`.
Gunakan `docker compose logs web db` untuk diagnosis dan `docker compose down`
untuk menghentikan layanan. Volume PostgreSQL tersimpan antar-sesi.

Buka [StokKu lokal](http://127.0.0.1:8000/). Perintah `seed_demo` menampilkan
sandi acak untuk setiap akun baru satu kali di terminal. Masuk sebagai
`demo_admin` untuk membuka dashboard atau `demo_staff` untuk mencatat transaksi.
Jika lupa sandi, gunakan `docker compose exec web python manage.py changepassword demo_admin`
(atau ganti nama akun dengan `demo_staff`).

Database demo baru berisi enam produk, satu pemasok, empat kategori, dan dua
belas transaksi pada tanggal seed. Dari katalog, coba stok keluar dua box Teh
Melati (saldo awal empat), lalu buka riwayat atau ekspor laporan. Menjalankan
seed kembali mempertahankan transaksi pengguna dan sandi akun yang sudah ada.

Compose menjalankan server pengembangan. Migrasi awal membuat user kustom dan
tabel inventaris. Migrasi kedua inventaris melindungi riwayat pergerakan dari
operasi UPDATE dan DELETE di PostgreSQL.

## Inventaris

Buka `/inventory/products/` setelah login. Gunakan `python manage.py createsuperuser`
di dalam kontainer web untuk membuat admin pertama. Pengarsipan menyimpan produk,
kategori, dan pemasok untuk riwayat. Admin dapat mengaktifkannya kembali melalui
filter Diarsipkan. Staf dapat melihat produk aktif dan mencatat stok masuk/keluar.

Untuk menjalankan pengujian, gunakan `docker compose exec web python -m pytest -q`.
HTMX dan CSS tersedia di direktori static. Setelah mengubah sumber Tailwind, bangun
ulang CSS dari root proyek:

```powershell
npx --yes tailwindcss@3.4.19 -i assets/inventory.css -o static/inventory.css --content "templates/inventory/*.html" --minify
```

## REST API

Masuk di `/login/`, lalu buka `/api/docs/` untuk mencoba endpoint melalui
Swagger UI. Klien eksternal juga dapat menggunakan HTTP Basic melalui HTTPS.
Skema OpenAPI tersedia di `/api/schema/?format=json`.

| Endpoint | Operasi | Akses |
| --- | --- | --- |
| `/api/products/` | Daftar, pencarian, filter dan pengurutan | ADMIN dan STAFF |
| `/api/products/{id}/` | Detail | ADMIN dan STAFF. Staf hanya melihat produk aktif |
| `/api/products/`, `/api/products/{id}/` | Buat, edit atau arsipkan produk | ADMIN |
| `/api/stock-movements/` | Catat stok masuk atau keluar | ADMIN dan STAFF |
| `/api/stock-movements/`, `/api/stock-movements/{id}/` | Daftar atau detail riwayat | ADMIN |

Contoh body JSON untuk `POST /api/stock-movements/` (ganti ID produk sesuai katalog):

```json
{"product": 1, "movement_type": "OUT", "quantity": 2, "reference": "SJ-001"}
```

Kirim jumlah positif untuk kedua jenis transaksi. Untuk contoh di atas, respons
berhasil berstatus 201 dan memuat `quantity: -2`, saldo awal, saldo akhir, dan
pencatat dari sesi autentikasi. Jika stok kurang, respons berstatus 400.
Daftar dipaginasi per 25 baris. Gunakan parameter `page` untuk halaman berikutnya.

## Skema database

Ketujuh tabel domain menggunakan primary key bigint serta `created_at` dan
`updated_at`. Django juga membuat tabel bawaan untuk sesi dan izin.

| Tabel | Data dan relasi utama |
| --- | --- |
| `accounts_user` | Akun Django, username unik, peran ADMIN/STAFF, telepon, status aktif |
| `inventory_category` | Nama unik, deskripsi, status aktif |
| `inventory_supplier` | Nama, kontak, alamat, status aktif |
| `inventory_product` | SKU unik, indeks nama, kategori wajib (PROTECT), pemasok opsional (SET_NULL), satuan, harga, saldo, batas minimum, foto, status |
| `inventory_stockmovement` | Produk dan pencatat (PROTECT), jenis transaksi, jumlah bertanda, saldo sebelum/sesudah, referensi, catatan. Indeks gabungan produk dan waktu |
| `inventory_stockopname` | Kode unik, pembuat, status DRAFT/FINALIZED, catatan dan waktu finalisasi |
| `inventory_stockopnameitem` | Opname (CASCADE), produk (PROTECT), saldo sistem, hitungan fisik dan selisih yang dihitung database. Pasangan opname dan produk unik |

Service mengunci baris produk dengan `select_for_update()` sebelum mengubah saldo.
Constraint memeriksa harga dan saldo nonnegatif serta persamaan saldo transaksi.
Trigger PostgreSQL menolak perubahan dan penghapusan baris riwayat.

## Pengujian dan CI

Jalankan `docker compose exec web python -m pytest -q` untuk seluruh suite.
Pada push atau pull request, GitHub Actions memeriksa perubahan model yang belum
dimigrasikan, menerapkan migrasi ke PostgreSQL 16, memvalidasi OpenAPI, menjalankan
pytest, membangun image produksi, mengumpulkan aset statis, memvalidasi Caddyfile,
dan menunggu pemeriksaan kesehatan Gunicorn serta PostgreSQL berhasil.
Konfigurasi ada di [.github/workflows/ci.yml](.github/workflows/ci.yml).

## Deploy ke server Linux

Gunakan host dengan Docker Engine dan Compose, domain yang mengarah ke IP server,
serta port TCP 80 dan 443 yang dapat dijangkau. Caddy menangani TLS, aset statis
dan foto unggahan. Gunicorn menjalankan Django di jaringan internal Compose.

1. Salin proyek ke host. Dari direktori proyek baru, jalankan `umask 077` lalu
   `cp .env.example .env`. Pada deploy berikutnya gunakan kembali file yang ada.
2. Edit `.env`. Isi `STOKKU_DOMAIN` dengan nama host tanpa skema, misalnya
   `stok.example.com`. Isi `DJANGO_SECRET_KEY` dan `POSTGRES_PASSWORD` masing-masing
   dengan keluaran terpisah dari `openssl rand -hex 48`. Compose produksi memilih
   settings produksi dan mengatur allowed host dari domain itu.
3. Jalankan dari shell Linux:

   ```sh
   export COMPOSE_FILE=docker-compose.prod.yml
   docker compose config --quiet
   docker compose build web
   docker compose up -d db
   docker compose run --rm web python manage.py migrate --noinput
   docker compose run --rm web python manage.py collectstatic --noinput
   docker compose run --rm web python manage.py check --deploy
   docker compose run --rm web python manage.py createsuperuser
   docker compose up -d
   ```

4. Buka `https://DOMAIN/health/` untuk memeriksa koneksi database, lalu masuk
   melalui `/login/`. Untuk instance portofolio, jalankan `docker compose exec web
   python manage.py seed_demo` jika membutuhkan akun dan katalog contoh.

Settings produksi mengaktifkan HSTS untuk host aplikasi selama satu tahun.
`check --deploy` dapat menampilkan W005 dan W021 karena cakupan seluruh
subdomain dan pendaftaran preload memerlukan keputusan pemilik domain.

Pada pembaruan, pertahankan nama proyek Compose, kredensial, dan volume. Cadangkan
database dengan `docker compose exec -T db pg_dump -U stokku -d stokku -Fc > stokku.dump`
(sesuaikan user/database) dan cadangkan volume media. Jalankan kembali build,
migrasi, collectstatic dan `up -d` dari direktori yang sama dengan
`COMPOSE_FILE=docker-compose.prod.yml`. Gunakan `docker compose logs web proxy`
untuk memeriksa startup aplikasi dan penerbitan sertifikat.
