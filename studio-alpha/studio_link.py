"""Local project watch, MIDI transport and per-bus metering. No remote services."""
from __future__ import annotations
import ctypes as ct
import hashlib, mmap, os, re, struct, time
from pathlib import Path
from collections import defaultdict
import numpy as np
import fl_inventory as fl
import studio_logic as core


def snapshot(path,linked,extra,available,previous,check):
    p=Path(path).resolve()
    if extra: extra=str(Path(extra).resolve())
    if not p.is_file(): raise ValueError("Выбери существующий проект FL Studio")
    before=p.stat()
    info={"samples":[],"routes":0,"mix":{}}
    plugins=fl.flp_inventory(p,info)
    check()
    files={p.resolve()}
    for root in [None]+([extra] if extra and Path(extra).is_dir() else []):
        for match,stamp,f,size in core.exports(p,(),root): files.add(Path(f).resolve())
    exports_only=set(files)
    nearby=[x for x in p.parent.iterdir() if x.suffix.lower()==".flp" and not x.is_symlink()]
    if len(nearby)<=1000: files.update(nearby)
    # A short Windows TEMP or library path and its expanded name can refer to one export.
    linked_set={core.file_key(Path(f).resolve()) for f in linked}
    candidates=[]
    same=defaultdict(list)
    lost,unresolved=[],[]
    for name in sorted(set(info["samples"])):
        check()
        if name.startswith(("\\\\","//","%")) or "://" in name:
            unresolved.append(name)
            continue
        test=Path(name)
        if not test.is_absolute(): test=p.parent/test
        if test.is_file(): files.add(test.resolve())
        else: lost.append(name)
    stats={}
    for f in sorted(files):
        check()
        try:
            if f.is_symlink() or not f.is_file(): continue
            stat=f.stat()
            stats[str(f)]=[stat.st_size,stat.st_mtime_ns]
            if stat.st_size: same[stat.st_size].append(f)
            if f in exports_only and f.suffix.lower() in core.AUDIO and core.file_key(f) not in linked_set:
                stem=core.track_key(p.stem)
                name=core.track_key(f.stem)
                match=bool(stem and (name==stem or name.startswith(stem+" ")))
                if match or f.parent==p.parent or (extra and f.parent==Path(extra)):
                    candidates.append((match,stat.st_mtime,str(f),stat.st_size))
        except OSError: pass
    dups=[]
    digest_cache={}
    for size,paths in same.items():
        if len(paths)<2: continue
        classes=defaultdict(list)
        for file in paths:
            check()
            key=str(file)
            sha=previous.get("sha",{}).get(key) if previous.get("stats",{}).get(key)==stats[key] else None
            if not sha:
                h=hashlib.sha256()
                try:
                    with file.open("rb") as source:
                        for block in iter(lambda:source.read(1048576),b""):
                            check()
                            h.update(block)
                except OSError: continue
                sha=h.hexdigest()
            digest_cache[key]=sha
            classes[sha].append(key)
        dups.extend(" = ".join(group) for group in classes.values() if len(group)>1)
    check()
    now=p.stat()
    if (before.st_size,before.st_mtime_ns)!=(now.st_size,now.st_mtime_ns):
        raise ValueError("FL Studio ещё записывает проект. Повтори проверку.")
    data={"path":str(p),"stats":stats,"sha":digest_cache,"fx":plugins,"mix":info["mix"]}
    changes=[]
    if previous.get("path")==str(p):
        for group,title in [("stats","Файл"),("mix","Микшер")]:
            old,new=previous[group],data[group]
            for k in sorted(set(old)|set(new)):
                if old.get(k)==new.get(k): continue
                kind="+" if k not in old else "−" if k not in new else "Δ"
                changes.append(f"{kind} {title} · {k}"+(f"   {old.get(k,'—')} → {new.get(k,'—')}" if group=="mix" else ""))
        old=set(previous["fx"])
        changes.extend("+ Эффект · "+x for x in set(plugins)-old)
        changes.extend("− Эффект · "+x for x in old-set(plugins))
    else: changes.append("Сохранён первый снимок · "+p.name)
    clean=lambda s:re.sub(r"[\W_]+","",s.lower())
    known={clean(x) for x in available}
    missing=[]
    for label in plugins:
        if clean(label) in known: continue
        words=("delay","reverb","space","room","hall","echo")
        name=label.casefold()
        substitute="Space" if any(x in name for x in words) else (
            "Master" if "limit" in name or "maxim" in name else
            "Voice" if "vocal" in name or "ess" in name else
            "Color" if "satur" in name or "drive" in name else
            "Bass" if "bass" in name else "Nova")
        missing.append(label+"   /   попробовать IWEELEES "+substitute)
    def section(name,values):
        return "\n\n"+name+f"   ·   {len(values)}\n"+("\n".join(values[:90]) or "—")
    text=(f"{p.name}   /   Файлов {len(stats)}   ·   Маршрутов {info['routes']}   ·   Плагинов {len(plugins)}"+
          section("Нет по указанному пути",lost)+section("Пути с переменными или сетевые",unresolved)+
          section("Одинаковое содержимое",dups)+section("Имена из FLP",plugins)+
          (section("Нет совпадения в каталоге по имени. Для инструментов нужна отдельная замена",missing)
           if available else "\n\nДля сверки сначала выполни поиск плагинов.")+
          section("Микшер · значения в единицах файла FLP",[f"{k}   /   {v}" for k,v in info["mix"].items()]))
    return data,changes,sorted(candidates,key=lambda a:(not a[0],-a[1])),text


class DeviceInfo(ct.Structure):
    _fields_=[("mid",ct.c_ushort),("pid",ct.c_ushort),("version",ct.c_uint32),
              ("name",ct.c_wchar*32),("tech",ct.c_ushort),("voices",ct.c_ushort),
              ("notes",ct.c_ushort),("channelMask",ct.c_ushort),("support",ct.c_uint32)]


def ports():
    if os.name!="nt": return []
    dev=ct.windll.winmm
    out=[]
    for i in range(dev.midiOutGetNumDevs()):
        info=DeviceInfo()
        if not dev.midiOutGetDevCapsW(i,ct.byref(info),ct.sizeof(info)):
            out.append((i,info.name))
    return out


def messages(kind,track=0,slot=0,param=0,value=0):
    if not (1<=kind<=8 and 0<=track<=125 and 0<=slot<=9 and 0<=param<=16383 and 0<=value<=127):
        raise ValueError("Проверь номер канала и параметра")
    packet=[97,track,slot,param>>7,param&127,value,kind]
    return [191|((110+i)<<8)|(int(v)<<16) for i,v in enumerate(packet)]


def midi(device,name,*args):
    if (device,name) not in ports(): raise ValueError("Выбери подключённый MIDI-выход и обнови список")
    dev=ct.windll.winmm
    handle=ct.c_void_p()
    if dev.midiOutOpen(ct.byref(handle),device,0,0,0): raise OSError("MIDI-выход недоступен или занят")
    try:
        for msg in messages(*args):
            if dev.midiOutShortMsg(handle,msg): raise OSError("Ошибка передачи команды")
    finally: dev.midiOutClose(handle)


class Live:
    """Opt-in audio meters. A lease expires if Studio stops refreshing the header."""
    SIZE=16384
    def __init__(self):
        self.pages=[]
        self.last=[0,0,0]
        self.started=time.monotonic()
        self.token=int.from_bytes(os.urandom(4),"little") or 1
        try:
            for n in range(3):
                block=mmap.mmap(-1,32+4*self.SIZE,tagname="Local\\IWEELEES.060.Live."+str(n))
                prev=struct.unpack_from("<I",block,0)[0]
                if struct.unpack_from("<I",block,28)[0] and ((ct.windll.kernel32.GetTickCount()-prev)&0xffffffff)<1700:
                    block.close()
                    raise OSError("Nova Live уже включена в другом окне.")
                self.pages.append(block)
                block[:]=b"\0"*len(block)
                struct.pack_into("<I",block,28,self.token)
        except BaseException:
            self.close()
            raise
        self.poll()

    def close(self):
        for m in self.pages:
            struct.pack_into("<I",m,28,0)
            m[:]=b"\0"*len(m)
            m.close()
        self.pages=[]

    def poll(self):
        timestamp=ct.windll.kernel32.GetTickCount()&0xffffffff
        result=[]
        for i,m in enumerate(self.pages):
            struct.pack_into("<I",m,0,timestamp)
            _,seq,pos,hz,count,owner,cpu,key=struct.unpack_from("<8I",m)
            if not owner or seq%2 or self.last[i]==seq or pos>=self.SIZE or count<2048 or not 1000<=hz<=1536000:
                result.append(None)
                continue
            buf=bytes(m[32:])
            if struct.unpack_from("<I",m,4)[0]!=seq:
                result.append(None)
                continue
            self.last[i]=seq
            audio=np.roll(np.frombuffer(buf,"<f4"),-pos)[-min(self.SIZE,count):]
            if not np.isfinite(audio).all():result.append(None)
            else: result.append(levels(audio,hz,cpu*.01))
        return result

BANDS=((40,160),(160,500),(500,1800),(1800,5000),(5000,11000))
FREQ=("40–160 Гц","160–500 Гц","500–1800 Гц","1,8–5 кГц","5–11 кГц")


def levels(data,hz,load):
    spectrum=np.abs(np.fft.rfft(np.hanning(len(data))*data))**2
    bins=np.fft.rfftfreq(len(data),1/hz)
    energy=np.array([spectrum[(bins>=a)&(bins<b)].sum() for a,b in BANDS])
    return {"peak":20*np.log10(max(float(np.max(abs(data))),1e-6)),
            "rms":10*np.log10(max(float(np.mean(data*data)),1e-12)),
            "bands":energy/max(1e-12,energy.sum()),"cpu":load}


def advice(rows):
    for i in (2,0,1):
        if rows[i] and rows[i]["peak"]>=-.3:
            return i,"Пик близок к 0 dBFS. Уменьши уровень и проверь запас.",None
    a,b=rows[:2]
    if a and b and min(a["rms"],b["rms"])>-55 and abs(a["rms"]-b["rms"])<16:
        overlap=np.minimum(a["bands"],b["bands"])
        j=int(overlap.argmax())
        if overlap[j]>.19:
            return 1,("Вокал и бит заметно пересекаются в "+FREQ[j]+
                      ". Проверь, слышны ли слова. Попробуй приглушить бит или убавить эту полосу на 1–2 дБ."),j
    return None
