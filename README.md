# Product Counter OpenCV

Sistem counting produk lokal sederhana menggunakan Python dan OpenCV, tanpa YOLO, deep learning, training model, database, server, atau dashboard web.

## Fitur

- Input dari webcam atau file video.
- ROI kecil sebagai sensor virtual.
- Background subtraction atau frame differencing.
- Threshold, contour area, dan state machine sederhana.
- Counter hanya bertambah satu kali saat produk masuk ROI.
- Tampilan real-time berisi ROI, garis virtual, status, total counter, dan changed area.
- Tekan `Q` untuk keluar.

## Instalasi

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Menjalankan Program

Menggunakan webcam default:

```bash
python main.py
```

Menggunakan webcam index tertentu:

```bash
python main.py --source 1
```

Menggunakan file video:

```bash
python main.py --source videos/sample.mp4
```

Menggunakan RTSP Stream (kamera IP/CCTV):

```bash
python main.py --source "rtsp://username:password@192.168.1.100:554/stream"
```

Opsi tambahan untuk RTSP:
- `--rtsp-transport tcp` (default): Lebih andal dan stabil, disarankan untuk sebagian besar jaringan.
- `--rtsp-transport udp`: Latensi lebih rendah, cocok untuk jaringan LAN internal yang tidak banyak hambatan.
- `--rtsp-reconnect 10`: Maksimal mencoba *reconnect* sebanyak 10 kali jika koneksi tiba-tiba terputus.

Menampilkan debug motion mask:

```bash
python main.py --debug-mask
```

Mengatur ROI dan sensitivitas dari terminal:

```bash
python main.py --roi-x 420 --roi-y 220 --roi-width 120 --roi-height 100 --min-area 700
```

## Konfigurasi

Konfigurasi default ada di `config.py`.

- `video_source`: `0` untuk webcam default, path video, atau URL RTSP (bisa diatur via `.env` `VIDEO_SOURCE`).
- `FrameConfig`: ukuran frame tampilan.
- `RoiConfig`: posisi dan ukuran ROI.
- `SensorConfig`: threshold, minimal changed area, blur, dan mode background subtraction.
- `DisplayConfig`: nama window, debug mask, dan tombol keluar.
- `RtspConfig`: batas percobaan reconnect, delay, timeout koneksi, dan protokol transport (tcp/udp).
- `ApiConfig`: integrasi dengan backend Laravel untuk mencatat sesi produksi (via `.env`).
- `RealtimeConfig`: streaming interval heartbeat untuk live monitoring di dashboard (via `.env`).

## Struktur

```text
product-counter/
├── main.py
├── config.py
├── requirements.txt
├── core/
│   ├── video_source.py
│   ├── sensor.py
│   └── counter.py
└── ui/
    └── visualizer.py
```

## Tuning Cepat

Jika counter terlalu sensitif, naikkan `min_changed_area`.

Jika objek tidak terdeteksi, turunkan `min_changed_area` atau sesuaikan posisi ROI.

Jika lighting berubah perlahan, gunakan `use_background_subtractor=True`.

Jika kamera stabil dan ingin mendeteksi perubahan antar-frame, ubah `use_background_subtractor=False` di `config.py`.
