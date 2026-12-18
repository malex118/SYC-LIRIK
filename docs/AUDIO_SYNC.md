# Sinkronisasi audio via posisi clip Resolume

Mode ini mengikuti playhead clip yang memutar audio di Resolume, bukan mendengarkan mikrofon dan bukan audio fingerprinting. Hubungan lirik/audio memerlukan LRC yang cocok.

## Setup satu PC (didukung versi ini)
1. Resolume: aktifkan OSC Input untuk menerima lirik dan OSC Output untuk mengirim posisi.
2. Atur tujuan OSC Output ke 127.0.0.1 dan port 7001 (atau port kosong pilihan Anda).
3. Pilih output preset yang menyertakan posisi clip. Pastikan position benar-benar dikirim selama playback.
4. Tentukan clip audio master. Salin alamat OSC position yang benar dari pengaturan OSC Resolume; jangan pilih posisi clip generator teks. Contoh yang mungkin: /composition/layers/1/clips/1/transport/position. Alamat harus diverifikasi di versi Anda.
5. Di controller, isi alamat OSC teks plugin seperti sebelumnya. Di panel sync, isi alamat feedback posisi, port penerima 7001, dan format nilai.
6. Untuk nilai posisi normalized 0..1, isi durasi PENUH file audio dalam detik, sesuai rentang sumber yang digunakan parameter posisi. Contoh 3 menit = 180. Durasi yang keliru menyebabkan drift. Untuk parameter yang benar-benar mengirim detik, pilih Seconds; jangan menebak satuan.
7. Buka LRC lalu Terapkan. Klik Aktif/Nonaktif sync dan mainkan clip audio di Resolume. Perubahan konfigurasi sync berlaku setelah dinonaktifkan dan diaktifkan ulang.

## Perilaku
- Posisi diambil dari setiap feedback, bukan jam lokal. Pause, seek, reverse, perubahan kecepatan dan loop tercermin sepanjang Resolume mengirim posisi sumber yang sesuai. Tidak ada extrapolation saat paket berhenti.
- Normalized dikalikan durasi sumber. Clip trim/BPM/transport khusus memerlukan pemeriksaan satuan dan rentang posisi; tidak ada auto-discovery atau pembacaan durasi otomatis.
- Sinkronisasi memilih baris LRC pada posisi saat ini. Loop mundur memicu pemilihan ulang cue.
- Offset positif memajukan lirik. Tidak mengubah audio atau posisi clip di Resolume.
- Feedback hilang >1 detik: jam dan baris dibekukan, status peringatan. Kondisi pause dan putus koneksi tidak bisa dibedakan dari posisi saja. Nilai terakhir tetap dipertahankan.
- Kosongkan menonaktifkan sync agar cue tidak langsung muncul lagi. Terapkan lirik juga menonaktifkan sync.
- Kontrol manual/timer diblok saat sync aktif. Stop/pause/seek audio dari Resolume.
- Receiver hanya bind loopback 127.0.0.1 dan menerima dari IP tujuan Resolume yang dikonfigurasi. Komputer terpisah belum didukung mode sync ini.
- Parser menerima OSC angka float/double/int dan bundle; timetag bundle diproses langsung. Tidak mendukung seluruh OSC typetag atau reorder/recovery paket UDP.
- Poll UI setiap 25 ms, bukan sample-accurate. Rendering dan jaringan menambah latensi.
- HANYA pergantian baris mengikuti playhead. Animasi typewriter/fade di DLL masih memakai jam lokal: pause/seek di tengah cue tidak menjamin progres animasi sama dengan posisi audio. Tidak ada karaoke word-level.

## Pengujian sebelum live
Uji Play/Pause, seek maju/mundur, loop, offset dan matikan OSC Output. Pastikan mapping normalized/durasi benar. Pengujian langsung Windows/Resolume BELUM dilakukan; baru sintaks dan unit parser OSC diperiksa.
