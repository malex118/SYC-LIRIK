import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import socket, time, re, bisect, json, struct, math
from pathlib import Path

CONFIG = Path.home() / '.resolume_lyrics.json'

def osc_string(value):
    data = value.encode('utf-8') + b'\0'
    return data + b'\0' * ((-len(data)) % 4)

def packet(address, text):
    return osc_string(address) + osc_string(',s') + osc_string(text)

def parse_lyrics(text, interval):
    rows = []
    offset = re.search(r'\[offset:([+-]?\d+)\]', text, re.I)
    shift = int(offset.group(1)) / 1000 if offset else 0
    for line in text.splitlines():
        stamps = re.findall(r'\[(\d+):(\d{1,2}(?:\.\d+)?)\]', line)
        lyric = re.sub(r'\[[^\]]*\]', '', line).strip()
        for minute, second in stamps:
            rows.append((int(minute)*60 + float(second) + shift, lyric))
    if rows:
        return sorted(rows, key=lambda x: x[0])
    lines = [x.strip() for x in text.splitlines() if x.strip() and not re.fullmatch(r'\[[^\]]*\]', x.strip())]
    return [(i*interval, line) for i, line in enumerate(lines)]


def osc_numbers(data, depth=0):
    if depth > 8:
        return []
    if data.startswith(b'#bundle\0'):
        if len(data) < 16: return []
        result=[]; pos=16
        while pos+4<=len(data):
            size=struct.unpack_from('>I',data,pos)[0]; pos+=4
            if size==0 or pos+size>len(data): return []
            result.extend(osc_numbers(data[pos:pos+size],depth+1)); pos+=size
        return result if pos==len(data) else []
    def string(pos):
        end=data.index(b'\0',pos)
        value=data[pos:end].decode('utf-8')
        nxt=(end+4)&~3
        if nxt>len(data): raise ValueError('padding')
        return value,nxt
    try:
        address,pos=string(0); tags,pos=string(pos)
        formats={',f':('>f',4),',d':('>d',8),',i':('>i',4)}
        if not address.startswith('/') or tags not in formats:return []
        fmt,size=formats[tags]
        if pos+size!=len(data):return []
        value=struct.unpack_from(fmt,data,pos)[0]
        return [(address,float(value))] if math.isfinite(value) else []
    except (ValueError,UnicodeError,struct.error):return []

class App:
    def __init__(self, root):
        self.root = root
        root.title('Lirik ke Resolume - OSC')
        root.geometry('960x930')
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.rows = []; self.times = []; self.index = -1
        self.running = False; self.position = 0.; self.origin = 0.; self.last_auto = None
        self.sync_sock=None; self.sync_latest=None; self.sync_received=0.; self.sync_peer=None
        self.sync_path=tk.StringVar(value='')
        self.sync_port=tk.StringVar(value='7001')
        self.sync_duration=tk.StringVar(value='180')
        self.sync_units=tk.StringVar(value='Normalized 0..1')
        self.sync_status=tk.StringVar(value='Sync nonaktif: timer lokal / manual')
        self.host = tk.StringVar(value='127.0.0.1')
        self.port = tk.StringVar(value='7000')
        self.address = tk.StringVar(value='')
        self.offset = tk.StringVar(value='0')
        self.interval = tk.StringVar(value='4')
        self.status = tk.StringVar(value='Siap. Isi alamat OSC teks dari Resolume terlebih dahulu.')
        self.clock = tk.StringVar(value='00:00.00')
        self.preview = tk.StringVar(value='—')
        self.load_config()
        frame = ttk.Frame(root, padding=12); frame.pack(fill='both', expand=True)
        net = ttk.LabelFrame(frame, text='Koneksi OSC', padding=8); net.pack(fill='x')
        for col, (label, var, width) in enumerate([('IP Resolume', self.host, 25), ('Port input', self.port, 10)]):
            ttk.Label(net, text=label).grid(row=0, column=col*2, padx=4)
            ttk.Entry(net, textvariable=var, width=width).grid(row=0, column=col*2+1, padx=4)
        ttk.Label(net, text='Alamat OSC parameter Text (salin dari Resolume)').grid(row=1,column=0,columnspan=4,sticky='w',pady=(8,0))
        ttk.Entry(net, textvariable=self.address).grid(row=2,column=0,columnspan=4,sticky='ew',pady=4)
        net.columnconfigure(3,weight=1)
        ttk.Button(net,text='Kirim tes',command=lambda:self.send('TES LIRIK')).grid(row=0,column=4,padx=8)
        ttk.Button(net,text='Simpan koneksi',command=self.save_config).grid(row=2,column=4,padx=8)
        sync=ttk.LabelFrame(frame,text='Sinkronisasi clip audio dari OSC Output Resolume',padding=8)
        sync.pack(fill='x',pady=(8,0))
        ttk.Label(sync,text='Alamat OSC feedback posisi clip audio').grid(row=0,column=0,columnspan=4,sticky='w')
        ttk.Entry(sync,textvariable=self.sync_path).grid(row=1,column=0,columnspan=6,sticky='ew',pady=4)
        ttk.Label(sync,text='Port penerima lokal').grid(row=2,column=0)
        ttk.Entry(sync,textvariable=self.sync_port,width=8).grid(row=2,column=1)
        ttk.Combobox(sync,textvariable=self.sync_units,values=['Normalized 0..1','Seconds'],state='readonly',width=19).grid(row=2,column=2,padx=6)
        ttk.Label(sync,text='Durasi penuh audio (detik)').grid(row=2,column=3)
        ttk.Entry(sync,textvariable=self.sync_duration,width=9).grid(row=2,column=4)
        ttk.Button(sync,text='Aktif / Nonaktif sync',command=self.toggle_sync).grid(row=3,column=0,columnspan=2,pady=5)
        ttk.Label(sync,textvariable=self.sync_status,wraplength=650).grid(row=3,column=2,columnspan=4,sticky='w')
        sync.columnconfigure(5,weight=1)
        edit = ttk.LabelFrame(frame,text='Lirik: buka LRC/TXT atau ketik satu baris per cue',padding=8); edit.pack(fill='both',expand=True,pady=8)
        self.editor = tk.Text(edit,height=9,wrap='word',undo=True)
        self.editor.pack(fill='both',expand=True)
        self.editor.insert('1.0','[00:00.00]Baris lirik pertama\n[00:04.00]Baris lirik kedua\n[00:08.00]Baris lirik ketiga\n[00:12.00]\n')
        bar=ttk.Frame(edit); bar.pack(fill='x',pady=(6,0))
        ttk.Button(bar,text='Buka LRC / TXT',command=self.open_file).pack(side='left')
        ttk.Button(bar,text='Terapkan lirik',command=self.apply).pack(side='left',padx=6)
        ttk.Label(bar,text='Interval TXT (detik)').pack(side='left')
        ttk.Entry(bar,textvariable=self.interval,width=6).pack(side='left',padx=4)
        self.listbox=tk.Listbox(frame,height=7,exportselection=False)
        self.listbox.pack(fill='both',expand=True)
        self.listbox.bind('<Double-Button-1>', self.select_cue)
        ttk.Label(frame,textvariable=self.preview,font=('Arial',19),anchor='center',wraplength=850).pack(fill='x',pady=8)
        controls=ttk.Frame(frame); controls.pack(fill='x')
        for label, fn in [('Sebelumnya [F7]',lambda:self.step(-1)),('Berikutnya [F8]',lambda:self.step(1)),('Play / Pause [F9]',self.toggle),('Reset',self.reset),('Kosongkan',self.clear)]:
            ttk.Button(controls,text=label,command=fn).pack(side='left',padx=2)
        timing=ttk.Frame(frame); timing.pack(fill='x',pady=8)
        ttk.Label(timing,textvariable=self.clock,font=('Consolas',16)).pack(side='left',padx=4)
        ttk.Label(timing,text='Offset detik (+ = lirik lebih cepat)').pack(side='left',padx=8)
        ttk.Entry(timing,textvariable=self.offset,width=8).pack(side='left')
        ttk.Label(frame,textvariable=self.status,wraplength=870).pack(fill='x')
        root.bind('<F7>',lambda e:self.step(-1)); root.bind('<F8>',lambda e:self.step(1)); root.bind('<F9>',lambda e:self.toggle())
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.apply(); self.tick()

    def toggle_sync(self):
        if self.sync_sock is not None:
            self.sync_sock.close(); self.sync_sock=None
            self.running=False; self.sync_status.set('Sync nonaktif: timer lokal / manual'); return
        receiver=None
        try:
            path=self.sync_path.get().strip()
            if not path.startswith('/') or any(c.isspace() for c in path):
                raise ValueError('Isi alamat feedback posisi clip yang benar.')
            port=int(self.sync_port.get()); duration=float(self.sync_duration.get())
            if not 1<=port<=65535:raise ValueError('Port tidak valid.')
            if not math.isfinite(duration) or duration<=0:raise ValueError('Durasi harus positif.')
            float(self.offset.get())
            self.sync_peer=socket.gethostbyname(self.host.get().strip())
            receiver=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            receiver.bind(('127.0.0.1',port)); receiver.setblocking(False)
            self.sync_config=(path,duration,self.sync_units.get())
            self.position=self.elapsed(); self.running=False
            self.sync_sock=receiver; self.sync_latest=None; self.sync_received=0; self.last_auto=None
            self.sync_status.set('Menunggu feedback posisi dari Resolume...')
        except (ValueError,OSError) as e:
            if receiver:receiver.close()
            self.sync_status.set('Sync gagal: '+str(e))

    def poll_sync(self):
        path,duration,units=self.sync_config
        for _ in range(256):
            try:data,peer=self.sync_sock.recvfrom(65535)
            except BlockingIOError:break
            except OSError as e:
                self.sync_status.set('Receiver gagal: '+str(e));return
            if peer[0]!=self.sync_peer:continue
            for address,value in osc_numbers(data):
                if address!=path:continue
                if units=='Normalized 0..1':
                    if not 0<=value<=1:continue
                    value*=duration
                if value<0:continue
                if self.sync_latest is not None and value<self.sync_latest-.1:self.last_auto=None
                self.sync_latest=value;self.sync_received=time.monotonic()
        if self.sync_latest is None:
            self.sync_status.set('Menunggu feedback: periksa OSC Output, port, dan alamat posisi.');return
        self.position=self.sync_latest
        age=time.monotonic()-self.sync_received
        if age>1:
            self.sync_status.set('Feedback >1 detik tidak masuk: posisi dibekukan; bisa pause atau koneksi hilang.');return
        self.sync_status.set('Sync aktif: posisi clip %.3f detik | feedback %.0f ms lalu'%(self.position,age*1000))
        try:offset=float(self.offset.get())
        except ValueError:
            self.status.set('Offset harus berupa angka.');return
        if not math.isfinite(offset):return
        i=bisect.bisect_right(self.times,self.position+offset)-1
        if i!=self.last_auto:
            self.last_auto=i
            if i>=0:self.show(i)
            else:self.preview.set('—');self.send('')

    def load_config(self):
        try:
            data=json.loads(CONFIG.read_text(encoding='utf-8'))
            for k in ('host','port','address'):
                if isinstance(data.get(k),str): getattr(self,k).set(data[k])
        except (OSError,ValueError): pass

    def save_config(self):
        try:
            CONFIG.write_text(json.dumps({k:getattr(self,k).get() for k in ('host','port','address')},indent=2),encoding='utf-8')
            self.status.set('Koneksi disimpan di profil pengguna.')
        except OSError as e: messagebox.showerror('Gagal menyimpan',str(e))

    def send(self,text):
        try:
            address=self.address.get().strip()
            if not address.startswith('/') or any(c.isspace() for c in address):
                raise ValueError('Isi alamat OSC Text yang dimulai / dan tidak mengandung spasi.')
            port=int(self.port.get())
            if not 1<=port<=65535: raise ValueError('Port harus 1 sampai 65535.')
            data=packet(address,text)
            if len(data)>60000: raise ValueError('Teks terlalu panjang untuk satu pesan UDP.')
            self.sock.sendto(data,(self.host.get().strip(),port))
            self.status.set('UDP dikirim (tanpa konfirmasi penerimaan): '+text[:100])
            return True
        except (ValueError,OSError) as e:
            self.running=False; self.status.set('Gagal: '+str(e)); return False

    def open_file(self):
        name=filedialog.askopenfilename(filetypes=[('Lirik','*.lrc *.txt'),('Semua file','*.*')])
        if not name:return
        try:
            data=Path(name).read_text(encoding='utf-8-sig')
            self.editor.delete('1.0','end'); self.editor.insert('1.0',data); self.apply()
        except (OSError,UnicodeError) as e: messagebox.showerror('Gagal membuka','Gunakan file UTF-8. '+str(e))

    def apply(self):
        if self.sync_sock is not None:self.toggle_sync()
        try:
            interval=float(self.interval.get())
            if interval<=0:raise ValueError()
            rows=parse_lyrics(self.editor.get('1.0','end'),interval)
        except ValueError:
            messagebox.showerror('Interval','Masukkan angka positif dalam detik.'); return
        self.running=False; self.position=0; self.index=-1; self.last_auto=None
        self.rows=rows; self.times=[r[0] for r in rows]
        self.listbox.delete(0,'end')
        for t,text in rows:self.listbox.insert('end',f'{t:8.2f}s   {text or "[kosong]"}')
        self.status.set(f'{len(rows)} cue siap. Klik Play bersamaan dengan lagu, atau gunakan F8 manual.')

    def show(self,i):
        if not 0<=i<len(self.rows):return
        self.index=i; self.listbox.selection_clear(0,'end'); self.listbox.selection_set(i); self.listbox.see(i)
        text=self.rows[i][1]; self.preview.set(text or '—'); self.send(text)

    def elapsed(self):return time.monotonic()-self.origin if self.running else self.position

    def toggle(self):
        if self.sync_sock is not None:
            self.status.set('Nonaktifkan sync sebelum kontrol posisi manual.');return
        if self.running:self.position=self.elapsed(); self.running=False
        elif self.rows:
            try:float(self.offset.get())
            except ValueError:self.status.set('Offset harus berupa angka.'); return
            self.origin=time.monotonic()-self.position; self.last_auto=None; self.running=True

    def step(self,direction):
        if self.sync_sock is not None:
            self.status.set('Nonaktifkan sync sebelum kontrol posisi manual.');return
        self.position=self.elapsed(); self.running=False
        self.show(max(0,min(len(self.rows)-1,self.index+direction)))

    def select_cue(self,event=None):
        if self.sync_sock is not None:
            self.status.set('Nonaktifkan sync sebelum kontrol posisi manual.');return
        selection=self.listbox.curselection()
        if not selection:return
        i=selection[0]; self.running=False
        try:self.position=max(0,self.rows[i][0]-float(self.offset.get()))
        except ValueError:self.position=max(0,self.rows[i][0])
        self.last_auto=None; self.show(i)

    def clear(self):
        if self.sync_sock is not None:self.toggle_sync()
        self.position=self.elapsed(); self.running=False; self.preview.set('—'); self.send('')

    def reset(self):
        if self.sync_sock is not None:
            self.status.set('Nonaktifkan sync sebelum kontrol posisi manual.');return
        self.running=False; self.position=0; self.index=-1; self.last_auto=None
        self.listbox.selection_clear(0,'end'); self.preview.set('—'); self.send('')

    def tick(self):
        if self.sync_sock is not None:self.poll_sync()
        t=self.elapsed(); self.clock.set(f'{int(t)//60:02}:{t%60:05.2f}')
        if self.running:
            try:
                i=bisect.bisect_right(self.times,t+float(self.offset.get()))-1
                if i!=self.last_auto:
                    self.last_auto=i
                    if i>=0:self.show(i)
                    else:self.preview.set('—'); self.send('')
            except ValueError:self.position=t; self.running=False; self.status.set('Offset harus berupa angka.')
        self.root.after(25,self.tick)

    def close(self):
        if self.sync_sock is not None:self.sync_sock.close()
        self.sock.close(); self.root.destroy()

if __name__=='__main__':
    root=tk.Tk(); App(root); root.mainloop()
