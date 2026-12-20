"""Build Nova Rack in an isolated temporary directory. Only verified archives are opened."""
import os, sys, tempfile, zipfile, shutil, hashlib, subprocess
from pathlib import Path

here = Path(__file__).resolve().parent
def unpack(path, sha):
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError("Unexpected input digest: "+path.name)
    with zipfile.ZipFile(path) as archive:
        archive.extractall(path.parent)

def build(output):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        def run(*cmd):
            subprocess.run(cmd,cwd=root,check=True)
        def download(url,name,sha):
            run("curl.exe","-fLsS","--retry","3",url,"-o",name)
            unpack(root/name,sha)
        download("https://codeload.github.com/free-audio/clap/zip/refs/tags/1.2.6","clap.zip",
                 "29c35cb25ec161194428861d4d705ae8ef8387ef92b230e79659096ed78cfea4")
        vs = Path(os.environ["ProgramFiles(x86)"])/"Microsoft Visual Studio/Installer/vswhere.exe"
        install = subprocess.check_output([vs,"-latest","-products","*","-requires",
            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64","-property","installationPath","-utf8"]).decode("utf-8-sig").strip()
        boot = Path(install)/"Common7/Tools/VsDevCmd.bat"
        if not boot.is_file(): raise RuntimeError("Install Visual Studio Build Tools for C++ x64")
        for file in ["engine.hpp","nova.cpp","test.cpp"]:
            shutil.copy2(here/file,root/file)
        flags = r"/nologo /std:c++17 /O2 /fp:precise /utf-8 /EHsc /MT /Iclap-1.2.6\include"
        (root/"compile.cmd").write_text(f"""@echo off
call "{boot}" -arch=x64 || exit /b 1
cl {flags} /LD nova.cpp user32.lib gdi32.lib comdlg32.lib /link /OUT:NovaRack.clap || exit /b 1
cl {flags} test.cpp user32.lib || exit /b 1
test.exe || exit /b 1
""")
        run("cmd.exe","/d","/c","compile.cmd")
        shutil.copy2(root/"NovaRack.clap", output)
        shutil.copy2(root/"clap-1.2.6/LICENSE",output/"CLAP-LICENSE.txt")
        if "--rack-only" in sys.argv: return
        run(sys.executable,"-I","-m","pip","download","--no-deps","--only-binary=:all:","vosk==0.3.45")
        unpack(next(root.glob("vosk-*.whl")),"6994ddc68556c7e5730c3b6f6bad13320e3519b13ce3ed2aa25a86724e7c10ac")
        voice=output/"voice"
        voice.mkdir(exist_ok=True)
        for dll in (root/"vosk").glob("*.dll"): shutil.copy2(dll,voice)
        download("https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip","ru.zip",
                 "961d5ff98a17f4aa6de69864d0aa71fa5bac682301d2b5d17a3f24c5c99a46d4")
        shutil.copytree(root/"vosk-model-small-ru-0.22",output/"ru",dirs_exist_ok=True)
        run("curl.exe","-fLsS","--retry","3","https://www.apache.org/licenses/LICENSE-2.0.txt","-o","apache.txt")
        shutil.copy2(root/"apache.txt",voice/"Apache-2.0.txt")
        (voice/"NOTICE.txt").write_text("Vosk API 0.3.45 and vosk-model-small-ru-0.22 by Alpha Cephei, Apache-2.0\nhttps://alphacephei.com/vosk/\nhttps://github.com/alphacep/vosk-api\nGCC runtime libraries: GPLv3 with GCC Runtime Library Exception 3.1\nhttps://gcc.gnu.org/onlinedocs/gcc/Copying.html\n",encoding="utf-8")
if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve()/"native")
