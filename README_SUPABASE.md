# Panduan Integrasi Supabase — Project RE to DFA

## Ringkasan

Aplikasi Flask sekarang terhubung ke Supabase untuk autentikasi user.
Login/sign-up sebelumnya disimpan di `users.json`, sekarang pindah ke tabel
`users` di PostgreSQL Supabase.

File yang dibuat/diubah:

| File | Fungsi |
|---|---|
| `.env` | Kredensial Supabase (TIDAK ikut Git) |
| `.env.example` | Template kredensial (boleh ikut Git) |
| `.gitignore` | Memastikan `.env` dan file sensitif tidak ter-commit |
| `supabase_config.py` | Load config + validasi + buat Supabase client |
| `db_auth.py` | Fungsi auth (register, login, ganti password, dll) |
| `setup_database.py` | Generate SQL schema + migrasi data dari users.json |
| `supabase_schema.sql` | SQL siap tempel ke Supabase SQL Editor |
| `web/app.py` | Route `/auth` (login & signup), proteksi login di app |

## Langkah Setup (WAJIB sebelum app berjalan)

1. **Ambil kredensial dari dashboard Supabase**
   - Buka https://supabase.com/dashboard
   - Pilih project Anda
   - **Settings → API**:
     - Copy **Project URL** (format `https://xxxx.supabase.co`) → `SUPABASE_URL`
     - Copy **anon public** key → `SUPABASE_ANON_KEY`
   - (Opsional) **Settings → Database → Connection string → URI**
     untuk akses PostgreSQL langsung.

2. **Isi `.env`** (file sudah ada, tinggal ganti nilainya):
   ```
   SUPABASE_URL=https://xxxx.supabase.co
   SUPABASE_ANON_KEY=eyJhbGciOi...
   FLASK_SECRET_KEY=ganti-dengan-string-acak
   ```

3. **Buat tabel di database**
   - Dashboard Supabase → **SQL Editor** → New query
   - Copy seluruh isi `supabase_schema.sql` → **Run**
   - Ini membuat tabel `users` (dan opsional `conversion_history`)
     lengkap dengan index, trigger, dan Row Level Security.

4. **Migrasi user lama (jika ada users.json)**
   ```
   python setup_database.py
   ```

5. **Tes koneksi**
   ```
   python supabase_config.py
   ```

6. **Jalankan aplikasi**
   ```
   python start_web.py
   ```
   - Halaman login: http://localhost:5000/auth
   - Setelah login, redirect ke /dhafinwahyuAppRetoDFa

## Soal Personal Access Token (PAT) `sbp_...`

PAT **bukan** kredensial project. Ia mengelola akun (buat project, dsb.)
via Supabase Management API / CLI, dan sekuat password akun Anda.

Aturan aman:

- **Jangan pernah** menaruh `sbp_...` di kode sumber, `.env` yang di-commit,
  atau chat/issue.
- Untuk Supabase CLI, simpan sebagai env var di profil shell Anda
  (bukan di dalam project):
  ```powershell
  # Di $PROFILE PowerShell (di luar repo):
  $env:SUPABASE_ACCESS_TOKEN = "sbp_..."
  ```
  CLI otomatis membacanya. Atau `supabase login` (disimpan di keyring/user dir).
- PAT **tidak dibutuhkan** oleh aplikasi Flask ini. App hanya pakai
  `SUPABASE_URL` + `SUPABASE_ANON_KEY`.
- Jika PAT pernah bocor (termasuk pernah di-paste di chat), **revoke** di
  https://supabase.com/dashboard/account/tokens lalu buat yang baru.

## Keamanan yang sudah diterapkan

- `.env` ada di `.gitignore` (beserta `.env.local`, `.venv`, `users.json`, dst).
- Kredensial hanya dibaca lewat `os.getenv()`, tidak hardcode.
- `SUPABASE_SERVICE_ROLE_KEY` sengaja tidak dipakai di web app.
- Tabel `users` memakai RLS dengan policy baca/tulis dasar.
- Password di-hash SHA-256 sebelum disimpan (migrasi mulus dari sistem lama).

### Catatan peningkatan lanjutan (opsional)
- SHA-256 tanpa salt rentan terhadap rainbow table. Untuk produksi,
  gunakan Supabase Auth bawaan (email/password) atau `bcrypt`/`argon2`.
- Policy RLS saat ini longgar (public insert) karena login custom tidak
  membawa JWT Supabase Auth. Bisa dikencangkan dengan service role key
  di backend.

## Verifikasi cepat setelah setup

```powershell
python supabase_config.py     # cek config + koneksi
python setup_database.py      # (setelah SQL dijalankan) migrasi + test tabel
python start_web.py          # jalankan web, coba daftar & login
```
