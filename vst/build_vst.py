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
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        run=prepare(root)
        run("cmake","-S",".","-B","out","-A","x64")
        run("cmake","--build","out","--config","Release","--target","validator","sdk","--parallel","4")
        print("IWTEST validator",list(root.rglob("validator.exe")))
