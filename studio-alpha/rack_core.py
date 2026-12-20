"""Nova mixing and sound match. The project never modifies source audio or FLP files."""
from __future__ import annotations
from pathlib import Path
import ctypes as C
from copy import deepcopy
import math, os, re, shutil, struct, subprocess, tempfile, wave
import imageio_ffmpeg
import numpy as np
import studio_logic as core

NATIVE = Path(__file__).resolve().parent / "native"
RATE = 48000
SPEC = [
    ["gain","Вход","Input","dB",-36,24,0,0.5],
    ["pan","Панорама","Pan","%",-100,100,0,1],
    ["cut","Фильтр НЧ","High pass","Hz",0,450,0,1],
    ["low","Низ · 100 Гц","Bass 100","dB",-12,12,0,0.5],
    ["body","Середина · 350 Гц","Body 350","dB",-12,12,0,0.5],
    ["presence","Ясность · 3 кГц","Presence 3k","dB",-12,12,0,0.5],
    ["air","Воздух · 10 кГц","Air 10k","dB",-12,12,0,0.5],
    ["threshold","Порог компрессора","Threshold","dB",-60,0,-20,1],
    ["ratio","Сжатие","Ratio",":1",1,12,1,0.1],
    ["drive","Насыщение","Drive","%",0,100,0,1],
    ["tune","Высота","Pitch","ct",-200,200,0,1],
    ["width","Стереобаза","Width","%",0,180,100,1],
    ["time","Время эха","Delay","ms",40,900,260,1],
    ["echo","Эхо","Echo","%",0,60,0,1],
    ["space","Реверберация","Reverb","%",0,70,0,1],
    ["out","Выход","Output","dB",-30,18,0,0.5],
    ["limit","Лимитер","Ceiling","dB",-12,0,0,0.1],
    ["ess","Свистящие","De-ess","%",0,100,0,1]
]
BUSES = ("Vocal","Beat","Master")
BLANK = {k:v for k,_,_,_,_,_,v,_ in SPEC}
BOUNDS = {k:(lo,hi) for k,_,_,_,lo,hi,_,_ in SPEC}
TITLES = {k:f"{label} ({unit})" for k,label,_,unit,*_ in SPEC}
PRESET = struct.Struct("<8s18d")


def bounded(k,v):
    lo,hi = BOUNDS[k]
    if not math.isfinite(v): raise ValueError("Проверь значения регуляторов")
    return round(max(lo,min(hi,float(v))),2)


def init():
    return {b:dict(BLANK) for b in BUSES}


def pack(row):
    return PRESET.pack(b"IWRACK01",*(bounded(k,row[k]) for k in BLANK))


def unpack(path):
    with Path(path).open("rb") as f:
        buf=f.read(PRESET.size+1)
    if len(buf)!=PRESET.size: raise ValueError("Неизвестный формат Nova Rack")
    header,*values=PRESET.unpack(buf)
    if header!=b"IWRACK01" or any(not BOUNDS[k][0]<=v<=BOUNDS[k][1] for k,v in zip(BLANK,values)):
        raise ValueError("Повреждённый пресет Nova Rack")
    return dict(zip(BLANK,values))


def native():
    file=NATIVE/"NovaRack.clap"
    if not file.exists(): raise RuntimeError("Нет NovaRack.clap. Используй полную сборку студии.")
    dll=C.CDLL(str(file))
    dll.iw_new.argtypes=[C.c_int]
    dll.iw_new.restype=C.c_void_p
    dll.iw_run.argtypes=[C.c_void_p,C.c_void_p,C.c_int,C.POINTER(C.c_double)]
    dll.iw_run.restype=None
    dll.iw_free.argtypes=[C.c_void_p]
    dll.iw_free.restype=None
    return dll


def process(samples,params,check):
    data=np.array(samples,dtype=np.float32,order="C",copy=True)
    if data.ndim!=2 or data.shape[1]!=2: raise ValueError("Нужно стерео")
    dll=native()
    knobs=(C.c_double*len(BLANK))(*(bounded(k,params[k]) for k in BLANK))
    engine=dll.iw_new(RATE)
    if not engine: raise MemoryError("Не удалось создать эффект")
    try:
        for i in range(0,len(data),RATE):
            check()
            chunk=data[i:i+RATE]
            dll.iw_run(engine,chunk.ctypes.data,len(chunk),knobs)
            if not np.isfinite(chunk).all(): raise ValueError("Ошибка в звуковом сигнале")
    finally:
        dll.iw_free(engine)
    return data


def ff(args,check):
    cmd=[imageio_ffmpeg.get_ffmpeg_exe(),*map(str,args)]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as job:
        try:
            while True:
                check()
                try:
                    data,log=job.communicate(timeout=.3)
                    break
                except subprocess.TimeoutExpired: pass
        except BaseException:
            job.kill()
            job.communicate()
            raise
        if job.returncode: raise ValueError(log.decode("utf-8","replace")[-350:] or "Проверь формат файла")
        return data,log


def read(path,check,start=0,end=0,maximum=600):
    p=Path(path)
    if not p.is_file() or p.suffix.lower() not in core.AUDIO:
        raise ValueError(f"Выбери доступный аудиофайл · {p.name}")
    if end and end<=start: raise ValueError("Конец фрагмента должен быть позже начала")
    args=core.meter_args(p)
    args=args[:args.index("-af")]
    args[args.index("-i"):args.index("-i")]=["-ss",start]
    data,_=ff([*args,"-t",min(maximum+1,end-start if end else maximum+1),"-ar",RATE,"-ac",2,"-f","f32le","-"],check)
    result=np.frombuffer(data,dtype="<f4").reshape(-1,2)
    if len(result)>maximum*RATE: raise ValueError("Лимит — 10 минут на дорожку. Выдели фрагмент.")
    if len(result)<RATE//5 or not np.isfinite(result).all(): raise ValueError(f"{p.name} · недостаточно данных")
    return result


def wav(path,samples,check,gain=1):
    # 24-bit integer PCM. Always write to a fresh render directory.
    with wave.open(str(path),"wb") as dest:
        dest.setparams((2,3,RATE,0,"NONE","NONE"))
        for i in range(0,len(samples),RATE*4):
            check()
            block=samples[i:i+RATE*4]*gain
            raw=np.rint(np.clip(block,-1,1)*8388607).astype("<i4")
            dest.writeframesraw(raw.view(np.uint8).reshape(-1,4)[:,:3].tobytes())


def measure(path,check):
    return core.meter_values(ff(core.meter_args(path),check)[1].decode("utf8","replace"))


def db(a):
    return float(20*np.log10(max(1e-8,a)))


def amp(db_value):
    return 10.**(db_value/20)


def features(x):
    step=RATE//20
    frames=x[:len(x)//step*step].reshape(-1,step*2)
    curve=np.sqrt(np.einsum("ij,ij->i",frames,frames)/(step*2))
    peak=np.max(np.abs(x))
    if peak<1e-5 or curve.max()<1e-6: raise ValueError("На дорожке тишина. Проверь входные файлы.")
    active=np.where(curve>max(curve.max()*.025,np.percentile(curve,80)*.15))[0]
    ids=active[np.linspace(0,len(active)-1,min(len(active),480)).astype(int)]
    stereo=frames[ids].reshape(-1,step,2)
    side=(stereo[:,:,0]-stereo[:,:,1])*.5
    mid=stereo.mean(axis=2)
    width=float(np.std(side)/max(1e-7,np.std(stereo)))
    power=(np.abs(np.fft.rfft(stereo*np.hanning(step)[None,:,None],axis=1))**2).mean(axis=(0,2))
    total=max(1e-10,power.sum())
    bands=[db(math.sqrt(power[a//20:b//20].sum()/total)) for a,b in
           [(40,180),(180,600),(1800,5200),(6500,15000)]]
    return dict(peak=db(peak),rms=db(np.sqrt(np.mean(curve[active]**2))),
                at=float(np.argmax(curve))*.05,first=float(active[0])*.05,width=width,bands=bands,
                dense=float(np.mean(curve>curve.max()*.3)),curve=curve,duration=len(x)/RATE)


def sync_info(v,b):
    msg=(f"Старт звука · голос {v['first']:.2f} с, бит {b['first']:.2f} с. "
         f"Разница длин {abs(v['duration']-b['duration']):.2f} с. ")
    n=min(len(v["curve"]),len(b["curve"]))
    if n>60:
        u,z=[np.maximum(np.diff(x["curve"][:n]),0.) for x in (v,b)]
        u-=u.mean()
        z-=z.mean()
        norm=max(np.linalg.norm(u)*np.linalg.norm(z),1e-8)
        scores=[float(np.dot(u[20:-20],z[20+i:len(z)-20+i])/norm) for i in range(-15,16)]
        shift=int(np.argmax(scores))-15
        if max(scores)>.55:
            return msg+f"Совпадение атак {max(scores):.0%}. Проверь сдвиг голоса {shift*50:+} мс на слух."
    return msg+"Убедительного совпадения атак нет. Экспортируй обе дорожки с одного такта или укажи сдвиг."


def align(v,b,offset):
    shift=round(offset*RATE/1000)
    size=max(len(b)+max(-shift,0),len(v)+max(shift,0))
    def fit(x,n):
        return np.pad(x,((n,size-n-len(x)),(0,0))) if len(x)!=size else x
    return fit(v,max(shift,0)),fit(b,max(-shift,0))


def ref_fit(row,base,ref,amount):
    for key,x,y in zip(("low","body","presence","air"),base["bands"],ref["bands"]):
        row[key]+=max(-4,min(4,(y-x)*.42))*amount
    row["width"]+=float(np.clip((ref["width"]-base["width"])*95,-30,30))*amount
    crest=lambda a:a["peak"]-a["rms"]
    row["ratio"]+=float(np.clip((crest(base)-crest(ref))*.12,-.5,1.5))*amount


def suggest(v,b,stats,refs,amount,bpm):
    voice,beat,mix=stats
    p=init()
    vrow,brow,mrow=(p[k] for k in BUSES)
    def trim(f,target): return min(target-f["rms"],-4-f["peak"])
    vrow.update(gain=trim(voice,-19), cut=86 if voice["bands"][0]>-13 else 68,
                body=-2.5 if voice["bands"][1]>-8 else -.5,
                presence=2 if voice["bands"][2]<-11 else .5,air=1.5 if voice["bands"][3]<-17 else 0,
                ratio=3.4 if voice["peak"]-voice["rms"]>13 else 2.2,threshold=-18,
                drive=6,ess=47 if voice["bands"][3]>-15 else 18,space=9,echo=5,
                time=round(30000/(bpm or 120)),out=1.5)
    brow.update(gain=trim(beat,-17),cut=26,body=-1 if beat["bands"][1]>-8 else 0,
                presence=-1.8 if beat["bands"][2]>-15 else -.6,ratio=1.3,threshold=-12)
    mrow.update(gain=1,cut=20,ratio=1.5,threshold=-12,drive=5,limit=-1.5,out=4)
    for bus,f in zip(BUSES,stats):
        candidates=[r for role,r in refs if role in ("Все",bus)]
        for ref in candidates:
            ref_fit(p[bus],f,ref,amount/len(candidates))
    spaces=[r for role,r in refs if role in ("Все","Space")]
    if spaces:
        width=np.mean([r["width"] for r in spaces])
        vrow["space"]+=(width*32-5)*amount
        vrow["echo"]+=(width*12-2)*amount
        mrow["width"]+=(width-mix["width"])*50*amount
    for bus in p:
        p[bus]={k:bounded(k,x) for k,x in p[bus].items()}
    return p


def choices(plugins,keys):
    return [x for x in sorted(plugins) if any(k in x.lower() for k in keys)][:3]


def report(stats,params,refs,plugins):
    out=[sync_info(*stats[:2])]
    if refs:
        out.append("Sound Match · "+", ".join(f"{role} {r['rms']:.1f} dB RMS" for role,r in refs)+
                   ". Сравниваются полосы спектра, ширина и динамика. Хвосты пространства оценены по ширине.")
    for name,stat in zip(BUSES,stats):
        out.append(f"\n{name}   /   Пик {stat['peak']:.1f} dBFS   ·   активный RMS {stat['rms']:.1f} dB")
        out.append(f"Проверь {stat['at']:.2f}–{stat['at']+.05:.2f} с · самый громкий участок по RMS."+
                   (" Почти 0 dBFS — проверь исходник на клиппинг." if stat["peak"]>-.15 else ""))
        row=params[name]
        def line(label,keys,why,alternatives=()):
            nums="  ·  ".join(f"{TITLES[k]} {row[k]:g}" for k in keys.split())
            found=choices(plugins,alternatives)
            out.append(label+"   /   "+why+"\n"+nums+("\nИз библиотеки FL · "+", ".join(found) if found else ""))
        line("01   Баланс","gain pan tune","Запас до перегрузки перед компрессором. Высота меняется в центах.")
        line("02   EQ","cut low body presence air",
             {"Vocal":"Срезаем гул, оставляем место согласным.","Beat":"Освобождаем вокалу зону 3 кГц.",
              "Master":"Убираем инфраниз, сохраняем баланс."}[name],("eq","pro-q","эквал"))
        line("03   Динамика","ess threshold ratio drive",
             f"Пик выше RMS на {stat['peak']-stat['rms']:.1f} дБ. Атака 6 мс, отпускание 102 мс.",
             ("compress","comp ","pro-c","maximus","de-ess","pro-ds"))
        line("04   Пространство","time echo space width","Эхо добавляет глубину. Сверь ширину в моно.",
             ("delay","reverb","reeverb","valhalla"))
        line("05   Финал","out limit","Лимитер по пикам семплов. Проверь True Peak результата.",("limit","pro-l"))
    out.append("\nВстроенные этапы Nova Rack всегда доступны. Сторонние плагины не загружаются. "
               "У других эффектов своя шкала. Значения выше заданы для Nova Rack.")
    return "\n".join(out)


def design(text,row,bpm):
    rules=[
        ("телефон|радио|раци",dict(cut=380,low=-11,body=-3,presence=6,air=-12,drive=35,width=0)),
        ("тепл|тёпл|винтаж|мягч|кассет",dict(low=2,body=1.5,air=-2.5,drive=21)),
        ("шир|стерео",dict(width=142,space=10)),
        ("темн|тёмн|мрач",dict(air=-5,presence=-2,body=2)),
        ("ярч|ярк|воздуш|светл|чист|прозрач",dict(air=3,presence=2,ess=40,cut=70)),
        ("космо|атмосфер|объем|объём|зал|дальн|простран",dict(space=36,echo=19,width=134,time=round(45000/(bpm or 120)))),
        ("эхо|диле|задерж",dict(echo=18,time=round(30000/(bpm or 120)))),
        ("ревер|комнат",dict(space=21)),
        ("плотн|компр|ближе|панч",dict(ratio=3,threshold=-17,drive=10,out=2,limit=-1.5)),
        ("перегруз|дистор|искаж|агресс|гряз",dict(drive=65,presence=3,out=-6,limit=-2)),
        ("бас|низк",dict(low=3,cut=25)),
        ("сух|без эха|без ревер",dict(space=0,echo=0)),
        ("свист|шип|деэс",dict(ess=60)),("моно",dict(width=0)),
        ("выше на тон",dict(tune=200)),("ниже на тон",dict(tune=-200))]
    edits={}
    for pattern,values in rules:
        if re.search(pattern,text.lower()): edits.update(values)
    if not edits: raise ValueError("Не знаю эту цепочку. Попробуй «тёплый плотный голос с эхом» или «эффект телефона». Сторонний код не нужен.")
    return {**row,**{k:bounded(k,x) for k,x in edits.items()}}


def apply_locks(proposal,current,locks):
    result=deepcopy(proposal)
    for bus in BUSES:
        for k in locks[bus]:
            result[bus][k]=current[bus][k]
    return result


def blend(base,edited,start,end):
    if not start and not end: return edited
    a=int(start*RATE)
    b=min(int(end*RATE),len(base)) if end else len(base)
    if b-a<480: raise ValueError("Выдели фрагмент от 10 мс внутри трека")
    fade=min(480,(b-a)//2)
    env=np.linspace(0,1,fade,dtype=np.float32)[:,None]
    edited[:a]=base[:a]
    edited[b:]=base[b:]
    for sl,w in [(slice(a,a+fade),env),(slice(b-fade,b),env[::-1])]:
        edited[sl]=edited[sl]*w+base[sl]*(1-w)
    return edited


def variants(p,locks):
    for name,changes in [
        ("Основной",{}),
        ("Мягкий",dict(low=.8,air=-1.2,ratio=-.3,drive=4,out=-1)),
        ("Яркий",dict(presence=.8,air=1.4,ratio=.45,width=9,out=1))]:
        clone=deepcopy(p)
        for k,delta in changes.items():
            if k not in locks["Master"]:
                clone["Master"][k]=bounded(k,p["Master"][k]+delta)
        yield name,clone


def render(state,mode,home,check,status):
    status("Читаю дорожки…")
    v,b=[read(f,check) for f in state["sources"]]
    v,b=align(v,b,state["offset"])
    status("Измеряю баланс, атаки и спектр…")
    if mode!="analyze":
        expected=(11 if mode=="three" else 5)*len(v)*6
        if shutil.disk_usage(Path(home).parents[1]).free<expected+64*1024**2:
            raise ValueError(f"Освободи около {expected/1024**2+64:.0f} МБ под WAV и сравнение")
    dry=v+b
    stats=[features(x) for x in [v,b,dry]]
    refs=[]
    for path,role,start,end in state["refs"]:
        if path:
            status("Sound Match · "+Path(path).name)
            feature=features(read(path,check,start,end))
            refs.append((role,feature))
    current,locks=state["params"],state["locks"]
    proposal=apply_locks(suggest(v,b,stats,refs,state["amount"]*.01,state["bpm"]),current,locks)
    params=proposal if state["style"]==0 else current
    result=dict(proposal=proposal,params=deepcopy(params),report=report(stats,proposal,refs,state["plugins"]),
                versions=[],files=[],timeline=[s["curve"] for s in stats[:2]])
    if mode=="analyze": return result
    start,end=state["range"]
    base=dry
    if (start or end) and state.get("base"):
        base=read(state["base"],check,maximum=610)
        if len(base)!=len(dry): raise ValueError("Длина прошлого микса отличается. Выбери исходники как основу.")
    root=Path(home)
    root.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(dir=root,prefix="Mix-"))
    try:
        choices=list(variants(params,locks))
        status("Сведение вокала и бита…")
        mix=process(v,params["Vocal"],check)
        mix+=process(b,params["Beat"],check)
        del v,b
        dry_path=temp/"Source.wav"
        wav(dry_path,base,check,.98/max(.98,float(np.max(np.abs(base)))))
        measurements=[measure(dry_path,check)]
        masters=[dry_path]
        for i,(name,settings) in enumerate(choices if mode=="three" else choices[:1]):
            status(f"Мастер · {name.lower()}…")
            target=settings["Master"]
            path=temp/f"Master-{i+1}.wav"
            out=blend(base,process(mix,target,check),start,end)
            wav(path,out,check)
            loud,tp,lra=measure(path,check)
            if state["style"]==0 and not (start or end) and "out" not in locks["Master"]:
                adjust=min(state["target"]+([0,-1,1][i])-loud,4)
                if abs(adjust)>.25:
                    target["out"]=bounded("out",target["out"]+max(-12,adjust))
                    out=process(mix,target,check)
                    wav(path,out,check)
                    loud,tp,lra=measure(path,check)
                if tp>-.98 and "limit" not in locks["Master"]:
                    target["limit"]=bounded("limit",target["limit"]-tp-1.1)
                    out=process(mix,target,check)
                    wav(path,out,check)
                    loud,tp,lra=measure(path,check)
            del out
            result["versions"].append(dict(name=name,path=str(path),params=settings,
                   stats=f"{loud:.1f} LUFS   /   {tp:+.1f} dBTP   /   {lra:.1f} LU"+("   ·   снизь потолок" if tp>-.99 else "")))
            masters.append(path)
            measurements.append((loud,tp,lra))
            for bus in BUSES:
                (temp/f"{bus}-{i+1}.nvr").write_bytes(pack(settings[bus]))
        result["params"]=result["versions"][0]["params"]
        status("Выравниваю громкость для сравнения…")
        same=min(m[0] - max(0,m[1]+1) for m in measurements)
        for i,(file,m) in enumerate(zip(masters,measurements)):
            check()
            x=read(file,check,maximum=610)
            y=x*amp(same-m[0])
            listen=temp/f"Listen-{i}.wav"
            wav(listen,y,check)
            if i:
                delta=temp/f"Difference-{i}.wav"
                wav(delta,(y-original)*.5,check)
                result["versions"][i-1].update(listen=str(listen),delta=str(delta))
            else:
                original=y
                result["before"]=str(listen)
            del x,y
        result.update(level=round(same,1),folder=str(temp))
        result["report"]+="\n\nМастера · "+ "  /  ".join(x["stats"] for x in result["versions"])
        check()
        return result
    except BaseException:
        shutil.rmtree(temp,ignore_errors=True)
        raise
