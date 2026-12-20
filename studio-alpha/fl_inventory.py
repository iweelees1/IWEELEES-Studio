"""Read-only FL Studio inventory. Do not load DLLs, invoke FL, or parse instrument state."""
from pathlib import Path
import os, re, struct

BRIDGE = '''# name=IWEELEES Nova Live 0.6
# Dedicated control port only. Uses channel 16 and CC 110-116.
import channels, mixer, plugins, transport

packet = []
history = []

def Snapshot():
    names = []
    for index in range(channels.channelCount(True)):
        if plugins.isValid(index,-1,True):
            names.append(plugins.getPluginName(index,-1,0,True))
    for track in range(mixer.trackCount()-1):
        for slot in range(10):
            if plugins.isValid(track,slot):
                names.append(plugins.getPluginName(track,slot))
    print("IW-RACK|"+"|".join(sorted(set(names)))+"|END-IW")

def OnInit():
    packet.clear()
    history.clear()
    Snapshot()

def OnProjectLoad(status):
    packet.clear()
    history.clear()
    if status == 100:
        Snapshot()

def Read(kind,t,s,p):
    if t<0 or t>=mixer.trackCount()-1:
        return None
    if kind==3: return (mixer.getTrackName(t),mixer.getTrackVolume(t))
    if kind==4: return (mixer.getTrackName(t),mixer.getTrackPan(t))
    if kind==5 and s<10 and plugins.isValid(t,s) and p<plugins.getParamCount(t,s):
        return (plugins.getPluginName(t,s)+" / "+plugins.getParamName(p,t,s),plugins.getParamValue(p,t,s))
    return None

def Write(kind,t,s,p,value):
    if kind==3: mixer.setTrackVolume(t,value)
    elif kind==4: mixer.setTrackPan(t,value)
    elif kind==5: plugins.setParamValue(value,p,t,s)

def Execute(data):
    marker,t,s,high,low,amount,kind=data
    p=high*128+low
    if kind==1: transport.start()
    elif kind==2: transport.stop()
    elif kind==7: Snapshot()
    elif kind==6 and history:
        kind,t,s,p,name,old,last=history[-1]
        now=Read(kind,t,s,p)
        if now and now[0]==name and abs(now[1]-last)<0.0001:
            Write(kind,t,s,p,old)
            history.pop()
            print("IW undo "+name)
        else:
            history.clear()
            print("IW target changed, undo skipped")
    elif kind in (3,4,5,8):
        trim=kind==8
        if trim: kind=3
        current=Read(kind,t,s,p)
        if current is None:
            print("IW target not found")
            return
        value=max(0.0,current[1]-.03) if trim else amount/127
        if kind==4: value=(amount-64)/(64 if amount<64 else 63)
        Write(kind,t,s,p,value)
        after=Read(kind,t,s,p)
        if after:
            history.append((kind,t,s,p,current[0],current[1],after[1]))
            if len(history)>40: history.pop(0)
            print("IW change",current[0],current[1],after[1])

def OnMidiIn(event):
    global packet
    control=event.status==191 or (event.status==176 and getattr(event,"midiChan",-1)==15)
    if not control or event.data1<110 or event.data1>116: return
    event.handled=True
    offset=event.data1-110
    if offset==0: packet=[]
    if offset!=len(packet) or (offset==0 and event.data2!=97):
        packet=[]
        return
    packet.append(event.data2)
    if len(packet)==7:
        data=packet
        packet=[]
        try: Execute(data)
        except Exception as error: print("IW rejected",error)

def OnMidiMsg(event):
    pass
'''


def live(text):
    a,sep,rest=text.partition("IW-RACK|")
    raw,end,_=rest.partition("|END-IW")
    if not sep or not end or len(raw)>256000:
        raise ValueError("Вставь целую строку IW-RACK из окна Script output в FL Studio.")
    return sorted(set(name.strip() for name in raw.split("|") if 0<len(name.strip())<=200))


def flp_inventory(file,details=None):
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
            if details is not None and code==196 and 0<size<=8192:
                raw=take(size)
                enc="utf-16le" if raw.endswith(b"\0\0") or b"\0" in raw[1:-1] else "utf8"
                name=raw.decode(enc,"replace").strip("\0 ")
                if name and len(details["samples"])<5000: details["samples"].append(name)
            elif details is not None and code==235 and size<=512:
                i=details["routes"]
                details["routes"]+=1
                targets=[str(j) for j,n in enumerate(take(size)) if n]
                if targets: details["mix"]["Маршрут "+str(i)]=", ".join(targets)
            elif details is not None and code==225 and size%12==0 and size<=6000000:
                for param,ch,value in struct.iter_unpack("<4xBxHi",take(size)):
                    bus=(ch>>6)&127
                    item={0:"вкл.",1:"посыл",192:"уровень",193:"панорама",194:"стерео",
                          208:"НЧ",209:"СЧ",210:"ВЧ"}.get(param)
                    if item and len(details["mix"])<5000:
                        label=f"{bus} / {item}"+(" "+str(ch&63) if param<2 else "")
                        details["mix"][label]=value
            elif code==201 and 0<size<=1024:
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
