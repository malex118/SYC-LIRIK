# Paket source untuk upload mandiri

Mulai dari `TUTORIAL_UPLOAD_DAN_BUILD.md`. Ini paket standalone, bukan salinan identik commit repository sebelumnya. Nama file controller dan workflow di paket ini harus dipakai bersama. Belum berisi EXE/DLL terkompilasi.

# Resolume Lyrics OSC

Proyek eksperimental Windows x64, dua komponen:

1. `PakcolLyrics.dll`: FFGL source teks transparan, None / Typewriter / Fade In / Fade Out / Fade In Out / Slide Up / Zoom In; font, ukuran, posisi, waktu masuk/keluar dan retrigger.
2. `LyricsController.exe`: pengatur lirik manual atau otomatis LRC, dibangun dari aplikasi Python tkinter.

## Status jujur
Source awal, BELUM dikompilasi atau diuji dengan Windows/Resolume. Workflow disiapkan untuk build, bukan bukti build berhasil. Bukan renderer 3D/extrusion. Raster teks internal 1280x720; emoji/complex scripts tidak dijamin. Typewriter menghitung unit Unicode sederhana, bukan grapheme cluster penuh. Waktu animasi memakai jam lokal instance plugin, bukan timeline clip. Validasi performa dan GL-state host masih diperlukan sebelum live show.

## Build melalui GitHub
Upload seluruh isi proyek, buka Actions > Build Windows EXE and FFGL DLL > Run workflow. Setelah job berhasil, unduh artifact EXE dan DLL secara terpisah. Workflow manual saja untuk menghindari pemakaian runner tanpa sengaja. Pemakaian Actions pada repo private dapat memakai kuota akun. EXE tidak ditandatangani; Windows dapat menampilkan peringatan. Jangan menonaktifkan antivirus.

## Pasang dan hubungkan
- Salin DLL hasil build ke folder Extra Effects Resolume (atau folder di Preferences > Video > FFGL Directories); restart.
- Cari `Pakcol Lyrics` di Sources, tambahkan ke clip dan aktifkan.
- Preferences > OSC: aktifkan input dan catat port.
- Shortcuts > Edit OSC: pilih parameter **Text** milik Pakcol Lyrics; salin alamat OSC persis. Keluar Edit OSC.
- Jalankan EXE. IP 127.0.0.1 untuk satu PC, port sesuai Resolume, alamat OSC sesuai parameter Text.
- Kirim tes. Pesan UDP dikirim tidak membuktikan penerimaan.
- Atur Animation di plugin. Perubahan teks memulai ulang animasi; tombol Retrigger mengulang animasi teks yang sama.
- In/Out Time slider dipetakan ke 0.1–5 detik, Hold Time ke 0–20 detik. Fade Out mulai setelah Hold; Fade In Out setelah In + Hold. Mode lain tidak otomatis menghilang: gunakan cue LRC kosong untuk membersihkan layar.

## Sinkronisasi audio baru

Controller dapat menerima OSC feedback posisi clip master dari Resolume dan memilih cue LRC berdasarkan posisi tersebut. Didukung satu komputer (loopback), nilai normalized dengan durasi sumber manual atau nilai detik. Ini sinkronisasi baris, bukan progres animasi DLL atau pengenalan lagu. Lihat `docs/AUDIO_SYNC.md`.

## Controller
Buka LRC UTF-8 atau TXT. TXT memakai interval per baris. Terapkan lirik sesudah edit. F7/F8 cue sebelumnya/berikutnya, F9 Play/Pause (saat aplikasi fokus). Klik ganda cue untuk pindah posisi lokal. Offset positif = lebih awal. Mode timer lokal tidak mengikuti posisi Resolume. Mode audio sync baru dapat mengikuti feedback posisi clip: lihat docs/AUDIO_SYNC.md. Tidak ada speech-to-text atau pencarian lirik internet. Animasi diatur di plugin, bukan dari GUI controller versi ini.

## Development lokal
Python 3 dengan tkinter: `python controller/lirik_resolume.py`. EXE: install PyInstaller lalu `pyinstaller --onefile --windowed controller/lirik_resolume.py`.
DLL memerlukan Visual Studio C++ x64, Windows SDK, CMake, FFGL v2.2 di external/ffgl, GLEW melalui vcpkg; lihat workflow untuk perintah.

## Referensi
- OSC: https://resolume.com/support/en/osc
- SDK FFGL: https://github.com/resolume/ffgl

OSC/UDP tanpa autentikasi: hanya jaringan tepercaya, jangan expose ke internet. SDK/dependensi tunduk pada lisensi upstream masing-masing; tinjau sebelum distribusi.
