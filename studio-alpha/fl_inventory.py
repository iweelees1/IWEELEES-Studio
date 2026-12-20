"""Read-only FL Studio inventory. Do not load DLLs, invoke FL, or parse instrument state."""
from pathlib import Path
import os, re, struct

BRIDGE = '''# name=IWEELEES Studio - inventory
import channels, mixer, plugins

def Snapshot():
    names = []
    for index in range(channels.channelCount(True)):
        if plugins.isValid(index, -1, True):
            names.append(plugins.getPluginName(index, -1, 0, True))
    for track in range(mixer.trackCount()-1):
        for slot in range(10):
            if plugins.isValid(track, slot):
                names.append(plugins.getPluginName(track, slot))
    print("IW-RACK|"+"|".join(sorted(set(names)))+"|END-IW")

def OnInit():
    Snapshot()

def OnProjectLoad(status):
    if status == 100:
        Snapshot()

def OnMidiMsg(event):
    pass
'''


def live(text):
    a,sep,rest=text.partition("IW-RACK|")
    raw,end,_=rest.partition("|END-IW")
    if not sep or not end or len(raw)>256000:
        raise ValueError("Вставь целую строку IW-RACK из окна Script output в FL Studio.")
    return sorted(set(name.strip() for name in raw.split("|") if 0<len(name.strip())<=200))


def flp_inventory(file):
    # FLhd/FLdt event stream. Field IDs documented by the PyFLP project:
    # https://github.com/demberto/PyFLP/blob/master/pyflp/plugin.py
    found=set()
    with Path(file).open("rb") as f:
        def take(n):
            data=f.read(n)
            if len(data)!=n: raise ValueError("Неполный FLP")
            return data
        head=take(22)
        if head[:4]!=b"FLhd" or head[14:18]!=b"FLdt":
            raise ValueError("Выбери сохранённый .flp")
        end=22+int.from_bytes(head[18:],"little")
        if end>os.fstat(f.fileno()).st_size: raise ValueError("Файл ещё записывается")
        count=0
        while f.tell()<end:
            code=take(1)[0]
            count+=1
            if count>5000000: raise ValueError("Слишком много событий")
            if code<192: size=1<<(code//64)
            else:
                size=0
                for i in range(5):
                    v=take(1)[0]
                    size|=(v&127)<<(7*i)
                    if v<128: break
                else: raise ValueError("Неверный размер события")
            stop=f.tell()+size
            if stop>end: raise ValueError("Проверь структуру FLP")
            if code==201 and 0<size<=1024:
                buf=take(size)
                enc="utf-16le" if buf.endswith(b"\0\0") or b"\0" in buf[1:-1] else "utf-8"
                label=buf.decode(enc,"replace").strip("\0 ")
                if label and label.isprintable() and label.lower()!="fruity wrapper": found.add(label)
            elif code==213 and size>=16 and take(4) in (b"\x08\0\0\0",b"\x0a\0\0\0"):
                for n in range(512):
                    if f.tell()+12>stop: break
                    kind,length=struct.unpack("<IQ",take(12))
                    if length>stop-f.tell(): break
                    if kind==54 and length<=1024:
                        name=take(length).decode("utf8","replace").strip("\0 ")
                        if name and name.isprintable(): found.add(name)
                        break
                    f.seek(length,1)
            f.seek(stop)
    return sorted(found,key=str.lower)


def scan(documents,extra,check):
    default=Path(documents)/"Image-Line"/"FL Studio"/"Presets"/"Plugin database"/"Installed"
    roots=[default]
    for directory in ("CommonProgramFiles","CommonProgramFiles(x86)","LOCALAPPDATA"):
        if directory in os.environ:
            root=Path(os.environ[directory])
            if directory=="LOCALAPPDATA": root=root/"Programs"/"Common"
            roots.extend([root/"VST3",root/"CLAP"])
    if extra: roots.append(Path(extra))
    by_fl,files=set(),set()
    count=0
    for root in roots:
        if not root.is_dir(): continue
        for d,dirs,names in os.walk(root):
            check()
            dirs[:]=[s for s in dirs if not os.path.islink(Path(d)/s) and
                     not getattr(os.path,"isjunction",lambda p:False)(Path(d)/s)]
            for name in names+[s for s in dirs if s.lower().endswith(".vst3")]:
                count+=1
                if count>100000: raise ValueError("Выбери папку плагинов меньшего размера")
                p=Path(name)
                if p.suffix.lower()==".fst": by_fl.add(p.stem)
                if p.suffix.lower() in (".dll",".vst3",".clap"): files.add(p.stem)
    key=lambda x:re.sub(r"[\W_]+","",x.casefold())
    db={key(x) for x in by_fl}
    return [sorted(by_fl),sorted(x for x in files if key(x) not in db)]
