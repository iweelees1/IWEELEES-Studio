"""Real offline decoder pass with generated Russian speech, only used in CI."""
import ctypes as C
import sys
from pathlib import Path
import espeakng_loader as es

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio-alpha"))
from offline_voice import Recognizer,convert

lib=C.CDLL(str(es.get_library_path()))
data=Path(es.get_data_path())
if data.name=="espeak-ng-data": data=data.parent
rate=lib.espeak_Initialize(2,0,str(data).encode(),0)
assert rate>0 and not lib.espeak_SetVoiceByName(b"ru"),"Missing test synthesizer"
buf=bytearray()


@C.CFUNCTYPE(C.c_int,C.POINTER(C.c_short),C.c_int,C.c_void_p)
def receive(ptr,n,events):
    if ptr and n>0: buf.extend(C.string_at(ptr,n*2))
    return 0


lib.espeak_SetSynthCallback(receive)
lib.espeak_SetParameter(1,135,0)
rec=Recognizer()
matches=[]
try:
    for phrase in ("пауза","стоп","отмена","настройки","открой проект","открой план",
                   "команды","три мастера","открой обложку","помощь","громкость сорок","открой сведение"):
        buf.clear()
        s=phrase.encode("utf-8")+b"\0"
        assert not lib.espeak_Synth(s,C.c_size_t(len(s)),0,1,0,1|4096,None,None)
        pcm=convert(bytes(buf),1,rate,"Int16")
        result,tentative=rec.command(bytes(6400)+pcm+bytes(16000),lambda:None)
        print("IWTEST Voice",phrase,"=>",result,"(confirm)" if tentative else "(open)",flush=True)
        if phrase==result: matches.append(phrase)
finally:
    rec.close()
    lib.espeak_Terminate()
assert matches,"No full synthetic phrases recognized"
print("IWTEST Full Russian phrases recognized:",len(matches))
