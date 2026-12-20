"""End-to-end checks with generated inputs only."""
from pathlib import Path
import os, sys, tempfile, math, struct
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio-alpha"))
import rack_core as rc
import fl_inventory as fl
from offline_voice import Recognizer, convert


def fixture(home):
    v,b=home/"Голос.wav",home/"Инструментал.wav"
    t=np.arange(rc.RATE*3)/rc.RATE
    voice=.13*np.sin(2*np.pi*t*262)*(np.sin(2*np.pi*t*3)+1)
    beat=.23*np.sin(2*np.pi*t*98)*np.exp(-4*(t%.5))
    for file,x in [(v,voice),(b,beat)]: rc.wav(file,np.stack([x,x*.9],axis=1),lambda:None)
    return v,b


def checks(home):
    v,b=fixture(home)
    data=v.read_bytes(),b.read_bytes()
    stop=lambda:None
    def status(x): print(x,flush=True)
    state=dict(sources=[str(v),str(b)],offset=0,refs=[[str(b),"Master",.1,2.2]],
               params=rc.init(),locks={k:[] for k in rc.BUSES},bpm=128,amount=55,
               plugins=["Fruity Limiter"],style=0,target=-14,range=[0,0])
    state["locks"]["Vocal"].append("pan")
    state["params"]["Vocal"]["pan"]=7
    a=rc.render(state,"analyze",home,stop,status)
    assert a["proposal"]["Vocal"]["pan"]==7 and "Fruity Limiter" in a["report"]
    multi=rc.render(state,"three",home,stop,status)
    levels=[rc.measure(multi["before"],stop)[0]]
    for i,row in enumerate(multi["versions"],1):
        for bus in rc.BUSES:
            p=Path(multi["folder"])/(bus+f"-{i}.nvr")
            assert rc.unpack(p)==row["params"][bus]
        levels.append(rc.measure(row["listen"],stop)[0])
        assert Path(row["delta"]).stat().st_size>100
    assert len(levels)==4 and max(levels)-min(levels)<.5,levels
    print("IWTEST Three masters, nine presets, aligned listening LUFS:",levels)
    state["style"]=1
    state["params"]["Vocal"]=rc.design("тёплый телефон с эхом",state["params"]["Vocal"],120)
    state["range"]=[1,1.5]
    fix=rc.render(state,"one",home,stop,status)
    original=rc.read(v,stop)+rc.read(b,stop)
    edited=rc.read(fix["versions"][0]["path"],stop)
    assert np.allclose(original[:48000],edited[:48000],atol=2e-6)
    assert not np.allclose(original[50000:70000],edited[50000:70000],atol=1e-5)
    assert np.allclose(original[72000:],edited[72000:],atol=2e-6)
    assert data==(v.read_bytes(),b.read_bytes())
    try:
        rc.render(state,"one",home,lambda:(_ for _ in ()).throw(InterruptedError()),status)
        raise AssertionError("cancellation failed")
    except InterruptedError: pass
    print("IWTEST Region crossfades, cancellation, source files unchanged")
    flp=home/"Test.flp"
    name="Fruity Limiter\0".encode("utf-16le")
    records=bytes([201,len(name)])+name
    flp.write_bytes(struct.pack("<4sIHHH4sI",b"FLhd",6,0,1,96,b"FLdt",len(records))+records)
    assert fl.flp_inventory(flp)==["Fruity Limiter"]
    assert fl.live("test IW-RACK|A|B|A|END-IW")==["A","B"]
    (home/"Test.fst").touch()
    assert "Test" in fl.scan(home,home,stop)[0]
    print("IWTEST FLP, live snapshot format and plugin database")
    rec=Recognizer()
    try: assert not rec.recognize(convert(bytes(48000*8),2,48000,"Float"),stop)
    finally: rec.close()
    print("IWTEST Vosk Russian model loaded and decoded silence locally")


if __name__=="__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        checks(Path(root))
