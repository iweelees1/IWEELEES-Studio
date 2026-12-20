"""No installed FL Studio, user projects or MIDI hardware involved."""
from pathlib import Path
import struct, sys, tempfile
from types import SimpleNamespace as NS
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio-alpha"))
import studio_link as link
import fl_inventory as fl
import vst_export as vst


def fixtures(root):
    f=root/"Demo.flp"
    def write(effect,volume):
        def text(code,s):
            data=(s+"\0").encode("utf-16le")
            return bytes([code,len(data)])+data
        body=text(196,"absent.wav")+text(201,effect)+bytes([235,4,1,0,1,0,225,12])
        body+=struct.pack("<4xBxHi",192,64,volume)
        f.write_bytes(struct.pack("<4sIHHH4sI",b"FLhd",6,0,1,96,b"FLdt",len(body))+body)
    write("Delay",93)
    out=root/"Exports"
    out.mkdir()
    a=out/"Demo 1.wav"
    a.write_bytes(b"test-data")
    data,delta,rows,info=link.snapshot(f,[],"",["Noise"],{},lambda:None)
    assert len(rows)==1 and rows[0][0] and delta and "absent.wav" in info and "IWEELEES Space" in info,info
    assert data["mix"]["1 / уровень"]==93 and data["mix"]["Маршрут 0"]=="0, 2",data
    write("Saturate",71)
    b=out/"Demo 2.wav"
    b.write_bytes(a.read_bytes())
    before=f.read_bytes()
    new,diff,rows,info=link.snapshot(f,[a],"",[],data,lambda:None)
    assert " = " in info,info
    assert len(rows)==1,(rows,info)
    assert Path(rows[0][2]).samefile(b),rows
    assert not link.snapshot(f,[a.resolve(),b.resolve()],"",[],new,lambda:None)[2]
    assert "+ Эффект · Saturate" in diff and "− Эффект · Delay" in diff
    assert any("93 → 71" in l for l in diff)
    assert not link.snapshot(f,[a,b],"",[],new,lambda:None)[1]
    assert f.read_bytes()==before
    print("IWTEST FLP change set, missing samples, sends, binary duplicates and exports passed")


def controller():
    values=[.8,0.,.26]
    operated=[]
    mixer=NS(trackCount=lambda:127,getTrackName=lambda i:str(i),
             getTrackVolume=lambda t:values[0],getTrackPan=lambda t:values[1],
             setTrackVolume=lambda t,v:values.__setitem__(0,v),setTrackPan=lambda t,v:values.__setitem__(1,v))
    plugins=NS(isValid=lambda t,s: t==1 and s==0,getParamCount=lambda t,s:400,
               getParamName=lambda p,t,s:str(p),getPluginName=lambda t,s:"Effect",
               getParamValue=lambda p,t,s:values[2],setParamValue=lambda v,p,t,s:values.__setitem__(2,v))
    space={}
    with patch.dict(sys.modules,dict(channels=NS(channelCount=lambda _:0),mixer=mixer,plugins=plugins,
                                    transport=NS(start=lambda:operated.append("play"),stop=lambda:operated.append("stop")))):
        exec(fl.BRIDGE,space)
    def receive(commands):
        for msg in commands:
            e=NS(status=msg&255,data1=(msg>>8)&127,data2=msg>>16,handled=False)
            space["OnMidiIn"](e)
            assert e.handled
    def send(kind,t=1,p=0,v=62):
        receive(link.messages(kind,t,0,p,v))
    space["OnInit"]()
    receive(link.messages(1)[1:])
    assert operated==[]
    send(1)
    send(2)
    send(7)
    assert operated==["play","stop"]
    send(3,v=80)
    assert values[0]==80/127
    send(6)
    send(8)
    assert values[0]==.77
    send(6)
    send(4,v=32)
    assert values[1]==-.5
    send(6)
    send(5,t=2)
    send(5,p=401)
    assert len(space["history"])==0
    send(5,p=300,v=110)
    assert values[2]==110/127
    send(6)
    assert values==[.8,0.,.26]
    send(8)
    values[0]=.65
    send(6)
    assert values[0]==.65 and not space["history"]
    send(4)
    space["OnProjectLoad"](100)
    assert not space["history"]
    print("IWTEST MIDI transport, volume, pan, parameter, safety and undo on simulated FL API passed")


def meter():
    live=link.Live()
    try:
        assert live.poll()==[None]*3
        for i,page in enumerate(live.pages[:2]):
            wave=(np.sin(np.arange(live.SIZE)*np.pi*2*220/48000)*.43).astype("<f4")
            page[32:]=wave.tobytes()
            struct.pack_into("<6I",page,4,2,0,48000,live.SIZE,1,343)
        rows=live.poll()
        assert link.advice(rows)[2]==1 and -7.5<rows[1]["peak"]<-7.2 and abs(rows[0]["cpu"]-3.43)<.01
        assert live.poll()==[None]*3
        rows[1]["peak"]=-.1
        assert link.advice(rows)[2] is None
    finally: live.close()
    print("IWTEST opt-in buffers, audio peak and frequency overlap on a synthetic signal passed")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp: fixtures(Path(tmp))
    controller()
    meter()
    ids=set()
    for i,name in enumerate(vst.FAMILY):
        title,code=vst.compile_data(name,[vst.factory(name)],0x1144ff)
        ids.add(vst.HEADER.unpack(code)[1])
    assert len(ids)==6
    print("IWTEST factory plugin identities passed")
