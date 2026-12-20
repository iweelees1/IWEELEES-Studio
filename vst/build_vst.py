"""Fetch the MIT VST SDK and just the pinned modules needed for the Win64 host."""
import os, sys, subprocess, tempfile, shutil
from pathlib import Path

SDK="3cdf9ca5d1f5b1b21e0a86832aa4abe55607bd96"
HERE=Path(__file__).resolve().parent


def prepare(root):
    def run(*args):
        subprocess.run(args,cwd=root,check=True)
    run("git","init","--quiet","sdk")
    run("git","-C","sdk","remote","add","origin","https://github.com/steinbergmedia/vst3sdk.git")
    run("git","-C","sdk","fetch","--depth=1","--no-tags","origin",SDK)
    run("git","-C","sdk","checkout","--detach","--quiet",SDK)
    run("git","-C","sdk","submodule","update","--init","--jobs","4","--depth","1","base","cmake","pluginterfaces","public.sdk")
    shutil.copy2(HERE/"CMakeLists.txt",root)
    return run

def build(dest,validate=False):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        root=Path(temp)
        run=prepare(root)
        for name in ["editor.hpp","effect.cpp","live.hpp"]: shutil.copy2(HERE/name,root/name)
        shutil.copy2(HERE.parent/"engine"/"engine.hpp",root/"engine.hpp")
        run("cmake","-S",".","-B","out","-A","x64")
        targets=["IWEffect"]+(["validator"] if validate else [])
        run("cmake","--build","out","--config","Release","--target",*targets,"--parallel","4")
        plugin=next(root.glob("out/**/IWEffect.vst3"))
        dest.mkdir(parents=True,exist_ok=True)
        shutil.copy2(plugin,dest/"IWEffect.bin")
        shutil.copy2(root/"sdk"/"LICENSE.txt",dest/"Steinberg-MIT.txt")
        if validate:
            validator=next(root.glob("out/**/validator.exe"))
            import struct
            for size in [1,3]:
                bundle=root/f"Voice{size}.vst3"
                win=bundle/"Contents"/"x86_64-win"
                win.mkdir(parents=True)
                shutil.copy2(plugin,win/bundle.name)
                res=bundle/"Contents"/"Resources"
                res.mkdir()
                row=[-3,0,65,0,-1,2,2,-16,2.5,8,0,100,240,6,8,0,-1,24]
                (res/"rack.iw").write_bytes(struct.pack("<8s16sII64s54d",b"IWVST060",bytes(range(16)),
                        0xbd90ff,size,b"IWEELEES Voice",*(row*3)))
                run(validator,str(bundle))
                run(sys.executable,"-I","-X","utf8","-c",r"""
import sys,ctypes as c
dll=c.CDLL(sys.argv[1])
assert dll.InitDll()
dll.GetPluginFactory.restype=c.c_void_p
assert dll.GetPluginFactory()
data=(c.c_double*4)()
assert not dll.iw_preflight(data)
print('IWTEST Probe: peak, onset ms, block CPU percent, largest step',list(data))
assert 0<data[0]<=1 and data[1]>=0 and data[2]>0
""",str(win/bundle.name))
                print("IWTEST VST3 validator passed, rack size",size,flush=True)

if __name__=="__main__":
    build(Path(sys.argv[1]).resolve()/"native" if len(sys.argv)>1 else HERE/"artifacts",len(sys.argv)==1)
