"""Export ready-to-scan Windows VST3 bundles. No generated source or arbitrary DLL loading."""
from __future__ import annotations
import ctypes as C
import json, math, os, re, shutil, struct, subprocess, sys, tempfile, uuid
from pathlib import Path

NATIVE=Path(__file__).resolve().parent/"native"
HEADER=struct.Struct("<8s16sII64s54d")
FAMILY={
    "Voice":dict(cut=76,body=-1.6,presence=1.8,air=1.3,threshold=-19,ratio=2.8,ess=37,drive=6,out=1.4,limit=-1),
    "Space":dict(echo=13,time=250,space=25,width=123,out=-2,limit=-1),
    "Bass":dict(cut=26,low=2.2,body=-1.4,threshold=-11,ratio=1.8,drive=16,limit=-1),
    "Color":dict(drive=25,body=.7,air=-1,threshold=-15,ratio=1.4,out=-2,limit=-1),
    "Master":dict(cut=20,body=-.5,air=.6,drive=4,threshold=-12,ratio=1.4,out=2,limit=-1.2),
    "Nova":{}
}


def factory(name):
    import rack_core as rc
    return {**rc.BLANK,**FAMILY[name]}


def compile_data(name,rows,color):
    import rack_core as rc
    name=" ".join(name.split())
    if not re.fullmatch(r"[\w][\w .\-]{0,39}",name) or name.endswith("."):
        raise ValueError("Название до 40 символов. Используй буквы, цифры, пробел, дефис и точку.")
    title="IWEELEES "+name
    if len(title.encode("utf8"))>62: raise ValueError("Сократи название эффекта.")
    if not 1<=len(rows)<=3: raise ValueError("Цепочка содержит от одного до трёх этапов.")
    uid=uuid.uuid5(uuid.NAMESPACE_URL,"studio.iweelees.vst3/"+name.casefold()+"/"+str(len(rows)))
    vals=[]
    for row in rows:
        vals.extend(rc.bounded(k,row[k]) for k in rc.BLANK)
    data=HEADER.pack(b"IWVST060",uid.bytes_le,int(color)&0xffffff,len(rows),title.encode("utf8"),
                     *vals,*([0.]*(54-len(vals))))
    return title,data


def bundle(root,title,data):
    folder=Path(root)/(title+".vst3")
    folder.mkdir()
    binary=folder/"Contents"/"x86_64-win"
    resources=folder/"Contents"/"Resources"
    binary.mkdir(parents=True)
    resources.mkdir()
    shutil.copyfile(NATIVE/"IWEffect.bin",binary/folder.name)
    shutil.copyfile(NATIVE/"Steinberg-MIT.txt",resources/"Steinberg-MIT.txt")
    (resources/"rack.iw").write_bytes(data)
    return folder


def probe_child():
    # Only the bundled template is loaded. A user-selected third party plugin is never executed.
    file=Path("recipe.dat")
    if file.stat().st_size!=HEADER.size: return 7
    data=file.read_bytes()
    if HEADER.unpack(data)[0]!=b"IWVST060": return 8
    folder=bundle(Path.cwd(),"Test",data)
    lib=C.CDLL(str(folder/"Contents"/"x86_64-win"/folder.name))
    lib.GetPluginFactory.restype=C.c_void_p
    if not lib.InitDll() or not lib.GetPluginFactory(): return 9
    values=(C.c_double*4)()
    code=lib.iw_preflight(values)
    if code: return int(code)
    Path("probe.json").write_text(json.dumps(list(values)),encoding="ascii")
    return 0


def inspect(data,check):
    with tempfile.TemporaryDirectory(prefix="iw-probe-",ignore_cleanup_errors=True) as td:
        path=Path(td)
        (path/"recipe.dat").write_bytes(data)
        cmd=[sys.executable]
        if not getattr(sys,"frozen",False): cmd.extend(["-I","-X","utf8",str(Path(__file__).resolve())])
        with subprocess.Popen([*cmd,"--vst-preflight"],cwd=path,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as job:
            try:
                for _ in range(160):
                    check()
                    try:
                        job.wait(timeout=.25)
                        break
                    except subprocess.TimeoutExpired: pass
                else: raise TimeoutError("Проверка VST3 заняла больше 40 секунд")
            finally:
                if job.poll() is None:
                    job.kill()
                    job.wait()
        if job.returncode:
            raise ValueError(f"VST3 не прошёл проверку в отдельном процессе. Код {job.returncode}.")
        stats=json.loads((path/"probe.json").read_text(encoding="ascii"))
        if not all(math.isfinite(n) for n in stats) or not 0<stats[0]<=1.001 or stats[1]<0:
            raise ValueError("Недопустимый сигнал. Плагин не установлен.")
        return stats


def export(root,designs,check,status):
    root=Path(root)
    if not root.is_dir(): raise ValueError("Папка назначения недоступна")
    results=[]
    with tempfile.TemporaryDirectory(prefix=".iw-",dir=root,ignore_cleanup_errors=True) as temp:
        for name,rows,color in designs:
            check()
            title,data=compile_data(name,rows,color)
            if (root/(title+".vst3")).exists():
                raise FileExistsError("Уже есть "+title+".vst3. Выбери новую папку или другое название.")
            status("Проверяю отдельно · "+title)
            peak,onset,cpu,step=inspect(data,check)
            folder=bundle(temp,title,data)
            results.append((folder,f"{title}   /   пик {20*math.log10(peak):.1f} dBFS   ·   отклик {onset:.2f} мс   ·   нагрузка {cpu:.2f}%   ·   скачок {step:.3f}"))
        check()
        for folder,_ in results: folder.rename(root/folder.name)
    return "\n".join([line for _,line in results]+["",str(root)])


if __name__=="__main__" and sys.argv[1:]==["--vst-preflight"]:
    sys.exit(probe_child())
