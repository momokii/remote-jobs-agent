# Operations Runbook — remote-jobs-agent (local-first)

Panduan ini untuk deployment lokal di mesin ini (systemd user + Tailscale), backup/restore,
log, TLS/tailnet, delivery eksternal, dan update. Secret tidak pernah ditulis di dokumen ini
atau di git; file konfigurasi host berada di `~/.config/remote-jobs-agent/` (mode `600`).

## 1. Deploy saat ini

| Item | Nilai |
|---|---|
| Repo / working dir | `<repo>` |
| Service | `systemctl --user remote-jobs-agent.service` (enabled, lingering aktif) |
| Bind | `<bind-host>:<port>` (hanya IP Tailscale) |
| URL | `<base-url>` |
| Data dir | `<repo>/data` (mode `700`, gitignored) |
| Env channel/OpenCode | `~/.config/remote-jobs-agent/opencode-go.env` (mode `600`) |
| Env app | `~/.config/remote-jobs-agent/service.env` (mode `600`) |
| Health | `GET /healthz` → `{"status":"ok","version":"0.1.0","db":"ok"}` |

Scan berjalan sinkron di request (manual scan); batas aman default adalah `RJA_MAX_SOURCE_REQUESTS_PER_RUN`
(maks 20 query per run) dan timeout fetch 20 detik per source, sehingga worst-case teoritis beberapa menit
bila semua source lambat; UI menampilkan status "Scanning sources…" + live region. Untuk banyak profil,
gunakan scan per profil atau scheduler.

Perintah operasional:

```bash
systemctl --user status remote-jobs-agent.service
systemctl --user restart remote-jobs-agent.service
journalctl --user -u remote-jobs-agent.service -n 100 --no-pager
curl -fsS <base-url>/healthz
```

Aplikasi bind ke IP Tailscale saja (bukan `0.0.0.0`), jadi tidak terbuka ke LAN. Tailnet
mengenkripsi transport dengan WireGuard. Karena belum ada TLS/reverse proxy di atas HTTP,
`RJA_COOKIE_SECURE=false`; jika nanti dipasang HTTPS (`tailscale serve`/Caddy/nginx), ubah env
tersebut menjadi `true` dan restart service, lalu verifikasi cookie `Secure` di browser.

## 2. Backup & restore

Data yang perlu di-backup: seluruh direktori `data/` (SQLite `app.sqlite3`, `.master.key`,
file resume terenkripsi, dan file state lain) **dan** file env channel/OpenCode. Jangan pernah
commit backup, `.master.key`, atau file env ke git.

Disarankan backup dalam keadaan service berhenti agar SQLite konsisten:

```bash
# Backup (hentikan service sebentar agar SQLite konsisten)
systemctl --user stop remote-jobs-agent.service
STAMP=$(date +%Y%m%d-%H%M%S)
tar -C <repo> -czf /path/aman/rja-data-$STAMP.tgz data
tar -C ~/.config/remote-jobs-agent -czf /path/aman/rja-config-$STAMP.tgz \
  opencode-go.env service.env
chmod 600 /path/aman/rja-data-$STAMP.tgz /path/aman/rja-config-$STAMP.tgz
systemctl --user start remote-jobs-agent.service
curl -fsS <base-url>/healthz
```

Alternatif tanpa stop: `sqlite3 <repo>/data/app.sqlite3 ".backup '/path/aman/app.sqlite3'"`,
lalu salin file resume terenkripsi & `.master.key` terpisah. Export ZIP dari UI **bukan**
pengganti backup penuh karena sengaja mengecualikan secret, vault key, cache, dan log.

Restore:

```bash
systemctl --user stop remote-jobs-agent.service
# 1) data ke repo; 2) env files ke ~/.config/remote-jobs-agent (BUKAN ke repo)
tar -C <repo> -xzf /path/aman/rja-data-YYYYMMDD-HHMMSS.tgz
mkdir -p ~/.config/remote-jobs-agent
tar -C ~/.config/remote-jobs-agent -xzf /path/aman/rja-config-YYYYMMDD-HHMMSS.tgz
chmod 700 ~/.config/remote-jobs-agent
chmod 600 ~/.config/remote-jobs-agent/opencode-go.env ~/.config/remote-jobs-agent/service.env
systemctl --user start remote-jobs-agent.service
curl -fsS <base-url>/healthz
git -C <repo> status --short   # pastikan tidak ada file env/secret yang muncul di repo
```

Jika ingin satu arsip, ekstrak bertahap: `tar -xzf arsip.tgz -C <repo> data` lalu
`tar -xzf arsip.tgz -C ~/.config/remote-jobs-agent opencode-go.env service.env`. Jangan
pernah mengekstrak seluruh arsip yang berisi env ke root repo.

Peringatan: kehilangan `.master.key` (dan tidak punya `RJA_DATA_KEY`) membuat data terenkripsi
(profil sensitif, resume, draft, cache, secret) tidak bisa dipulihkan. Backup `.master.key`
secara terpisah dan aman; jangan menaruhnya di folder yang sama dengan arsip yang dibagikan.

## 3. Log & retensi

- Di deployment systemd, stdout/stderr aplikasi masuk ke **journald** dan dirotasi oleh
  journald (`journalctl --vacuum-time=...` sesuai kebijakan host). Tidak ada file
  `data/logs/*.log` yang dibuat oleh aplikasi; Data Inventory mencatat lokasi
  `journald (systemd) / stderr` (tidak dapat dihapus dari aplikasi; kelola lewat journald).
- Log aplikasi sudah melewati filter redaksi (`install_log_redaction`) sehingga password,
  token, secret, API key, dan field sensitif lain disamarkan. Jangan pernah menambah log
  request body, query string penuh, header auth/cookie, prompt LLM, atau payload email/webhook.
- `RetentionService.cleanup()` (dipanggil worker periodik dan `maintenance --once`) membersihkan
  `security_events` sesuai `security_log_days`, cache, session, digest/outbox, dan job yang tidak
  direferensikan. Rotasi file log aplikasi (`RotatingFileHandler`) belum diimplementasikan; jika
  membutuhkan file log lokal, tambahkan handler dengan rotasi dan sesuaikan Data Inventory.
- Rotasi log pada deployment ini adalah tanggung jawab journald (bukan file handler aplikasi);
  kebijakan retensi `data/` dan `security_events` tetap diatur lewat Data & Privacy.

## 4. SMTP / webhook / LLM

- **OpenCode Go:** `OPENCODE_GO_BASE_URL=https://opencode.ai/inference/go/openai/v1`,
  `OPENCODE_GO_API_KEY` di env service (mode `600`; belum ada UI/CLI vault secret). Model terkunci
  `deepseek-v4.1-flash`. Uji live: aktifkan AI di profil (`enabled` + `allow_profile_data`), scan,
  lalu cek `llm_usage`/hasil explanation; kegagalan selalu fallback deterministik. Rotasi key:
  perbarui file env `600`, restart service, verifikasi `healthz` dan satu scan; key lama tidak
  disimpan di DB/log.
- **SMTP:** host harus public/terdaftar DNS; port + `starttls`/`ssl`; password disimpan
  terenkripsi di vault. Tombol Test di `/settings/delivery` mengirim pesan uji (rate limit
  1/menit per channel). Email hanya di-enqueue untuk scan **terjadwal** bila channel akun dan
  toggle profil sama-sama aktif.
- **Webhook:** wajib `https://` + host public (private/loopback/metadata diblokir di configure
  dan send); secret ≥16 karakter untuk HMAC `X-RJA-Signature`; header idempotency
  `X-RJA-Idempotency-Key`; retry max 3 dengan backoff. Uji live dengan endpoint HTTPS milik
  Anda, lalu cek status outbox/digest.
- `RJA_ALLOW_PRIVATE_SMTP=1` hanya untuk dev/test email lokal; **tidak** melonggarkan guard
  webhook.

## 5. Update & rollback kode

```bash
# dari repo; pastikan working tree bersih dan commit sudah ada
git status --short
uv sync --locked
uv run ruff check .
uv run pytest
systemctl --user restart remote-jobs-agent.service
curl -fsS <base-url>/healthz
```

Rollback: checkout commit sebelumnya, `uv sync --locked`, jalankan test, restart service.
Jangan rollback database tanpa backup `data/` yang sesuai; migrasi SQLite berjalan maju saat
startup.

## 6. Tailscale & akses

- IP Tailscale saat ini `<bind-host>`; jika IP/host berubah, perbarui
  `RJA_HOST`/`RJA_TRUSTED_HOSTS` di `service.env` lalu restart.
- `/setup` hanya terbuka saat `accounts == 0`; setelah owner ada, `/setup` terkunci dan semua
  halaman mengarah ke `/login` bila belum login.
- Member baru hanya lewat undangan owner di `/accounts`; jangan berbagi password/owner.

## 7. Cek cepat "siap pakai"

```bash
systemctl --user is-active remote-jobs-agent.service
curl -fsS <base-url>/healthz
curl -fsS -o /dev/null -w 'setup=%{http_code}\n' <base-url>/setup
curl -fsS -o /dev/null -w 'favicon=%{http_code}\n' <base-url>/favicon.ico
journalctl --user -u remote-jobs-agent.service -n 30 --no-pager
```

Checklist manual yang belum bisa dibuktikan dari test offline: tab icon 16/32px di browser
light/dark, focus keyboard, screen reader, live SMTP/webhook, dan TLS/reverse proxy bila
dipakai. Lihat `docs/research/logo-identity-2026-12-21.md` dan
`docs/research/e2e-ui-ux-gap-audit-2026-12-21.md` untuk daftar gap terbaru.
