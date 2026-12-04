# Blender Previs Builder (Gemini Pro -> 3D Previs untuk AI Video-to-Video)

Add-on Blender 1-file (`previs_builder.py`) yang mengubah teks skenario dari **Gemini Pro** (tanpa perlu API key!) menjadi **3D Previs lengkap dengan animasi karakter, prop, dan gerak kamera**, lalu siap dirender jadi video **Shaded / Clay / Depth Map** untuk diolah di **AI Video-to-Video** (Artlist AI, Kling, Runway, ComfyUI, dll).

Kompatibel dengan **Blender 4.0 – 5.x** (macOS, Windows, Linux).

---

## Fitur Utama
- **Tanpa API Key:** Cukup pakai langganan **Gemini Pro** (`gemini.google.com`) biasa lewat fitur 1-klik **Copy Prompt** & **Paste JSON & Build Scene**.
- **Karakter 3D Rigged + 15 Animasi Bawaan:** `idle`, `walk`, `run`, `sit`, `stand_up`, `talk`, `wave`, `point`, `crouch`, `look_around`, `punch`, `fall`, `jump`, `celebrate`, `drive` — lengkap dengan arah hadap & gerak antar koordinat.
- **Auto-Grounding & Stacking:** Objek di lantai tidak melayang, dan benda di atas meja (`laptop`, `cup`, `monitor`, dll) otomatis menempel rapi di permukaan meja.
- **Environment & Prop Siap Pakai:** Ruangan indoor (pintu & jendela), jalan kota lengkap dengan lampu jalan & gedung, outdoor, 30+ jenis prop & kendaraan bergerak (cocok untuk *car chase*).
- **Preset Kamera Sinematik:** `wide`, `medium`, `close_up`, `over_the_shoulder`, `low_angle`, `high_angle`, `side_tracking`, `chase_cam` + gerakan (`dolly_in`, `orbit`, `crane`, `pan`, `follow`, *handheld shake*).
- **Mode Export Khusus AI Video-to-Video:**
  - **Shaded (Warna)** -> ideal untuk Artlist AI, Runway, Kling.
  - **Clay (Abu-abu)** -> fokus ke siluet, bentuk, dan komposisi.
  - **Depth Map (Hitam-Putih)** -> dekat = putih, jauh = hitam, ideal untuk ComfyUI / ControlNet Depth / VACE.
  - Pilihan rasio **16:9**, **9:16 (Reels/Shorts)**, **1:1**, dan **2.39:1**.

---

## Cara Install (Cukup 1x)

1. Download file **`previs_builder.py`** dari repo ini (klik file `previs_builder.py` -> klik tombol **Download raw file** di kanan atas, atau `git clone`).
2. Buka **Blender**.
3. Masuk ke menu **Edit -> Preferences -> Add-ons**.
4. Klik ikon panah ke bawah (**`⌄`**) di pojok kanan atas jendela Add-ons -> pilih **Install from Disk...**
5. Pilih file **`previs_builder.py`** yang tadi di-download.
6. Pastikan kotak centang **Previs Builder (Gemini JSON to 3D)** aktif.
7. Kembali ke 3D Viewport, tekan tombol **`N`** di keyboard -> klik tab **Previs Builder** di sidebar kanan.

---

## Cara Pakai (3 Langkah Cepat)

### Langkah 1 — Buat Blueprint di Gemini Pro
1. Di tab **Previs Builder** (sidebar kanan Blender), klik tombol **"Copy Prompt Template untuk Gemini"**.
   *(Atau buka file `GEMINI_PROMPT.txt` di repo ini dan copy seluruh isinya).*
2. Buka [gemini.google.com](https://gemini.google.com), **paste** prompt tersebut, lalu tambahkan cerita/skenario kamu di baris paling bawah.
   > Contoh: *"Di sebuah kafe malam hari yang remang. Andi duduk di meja dekat jendela bersama laptop dan kopi. Budi masuk dari pintu belakang berjalan ke arah meja lalu melambaikan tangan. Kamera over-the-shoulder dari belakang Andi maju pelan ke arah Budi."*
3. Kirim ke Gemini -> tunggu balasan kode `json` -> klik **Copy** pada balasan Gemini.

### Langkah 2 — Bangun 3D Scene di Blender
1. Kembali ke Blender -> di tab **Previs Builder**, klik tombol **"Paste JSON & Build Scene"**.
2. Dalam 2–3 detik, ruangan, karakter, animasi, prop, dan kamera langsung terbentuk!
3. Tekan **`Space`** untuk memutar animasinya.
   - *Ingin coba langsung tanpa Gemini dulu?* Pilih salah satu **Contoh Scene** (*Adegan Kafe Malam / Kejar-Kejaran Mobil / Konfrontasi Kantor*) lalu klik **Muat**.
   - *Ingin menggeser posisi karakter/prop?* Tinggal klik & geser langsung di Blender seperti biasa.

### Langkah 3 — Render Video untuk AI Video-to-Video
1. Di bagian **3. Export untuk AI Video-to-Video**:
   - Pilih **Mode**: `Shaded (Warna)`, `Clay`, atau `Depth Map`.
   - Pilih **Rasio** (`16:9` atau `9:16`) dan **Resolusi** (`Fast 720p` sudah sangat cepat & tajam untuk V2V).
   - Pilih **Folder Output** (default: `Desktop/Previs_Output`).
2. Klik **"Render Video MP4 (Untuk AI V2V)"**.
3. Klik **"Copy V2V Prompt"** di bagian bawah panel, lalu masukkan video MP4 + prompt tersebut ke **Artlist AI / Kling / Runway / ComfyUI**!

---

## Contoh File JSON
Di folder [`examples/`](examples/) sudah tersedia 3 contoh siap pakai (bisa dibuka lewat tombol **Import File JSON** di Blender):
- `01_cafe_meeting.json` — Adegan kafe malam (karakter duduk + jalan & melambai + OTS dolly).
- `02_street_chase.json` — Kejar-kejaran mobil malam di jalan kota + chase cam.
- `03_dialogue_room.json` — Konfrontasi dialog 2 karakter di ruang kantor + orbit camera.
