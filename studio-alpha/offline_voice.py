"""Offline voice input with Vosk's C API. Audio remains in RAM."""
from pathlib import Path
import os, ctypes as C, json
import numpy as np


SHORT = (
    "стоп","пауза","продолжай","отмена","отмени","назад","помощь","команды","настройки",
    "три мастера","три варианта","анализ","сведи","сведи трек","после","до","разница",
    "режим вместе","режим авто","режим вручную","вокал тише","бит тише","вокал громче","бит громче",
    *("открой "+s for s in ("главную","проект","текст","аудио","обложку","видео","план","календарь",
       "фреш тюнс","бенд линк","чат","настройки","сведение","микс","пульт","сравнение","референсы","плагины")),
    *("громкость "+s for s in ("десять","двадцать","тридцать","сорок","пятьдесят","шестьдесят","семьдесят")),
    *("включи "+s+" дубль" for s in ("первый","второй","третий","четвёртый","пятый"))
)
GRAMMAR=json.dumps([*SHORT,"[unk]"],ensure_ascii=False).encode("utf8")


def convert(raw,channels,rate,kind):
    dtype={"Float":np.float32,"Int16":np.int16,"Int32":np.int32,"UInt8":np.uint8}.get(kind)
    if not dtype or rate<8000 or channels<1: raise ValueError("Неподдерживаемый формат микрофона")
    frame=channels*np.dtype(dtype).itemsize
    samples=np.frombuffer(raw,dtype,count=len(raw)//frame*channels).reshape(-1,channels).astype(np.float32)
    if len(samples)<rate*.2: raise ValueError("Микрофон не передал звук. Проверь доступ в Windows.")
    mono=samples.mean(1)
    if kind=="UInt8": mono-=128
    mono*=dict(Float=1,Int16=1/32768,Int32=1/2147483648,UInt8=1/128)[kind]
    if rate!=16000:
        if rate>16000:
            kernel=np.sinc(np.arange(-24,25)*14500/rate)*np.hamming(49)
            mono=np.convolve(mono,kernel/kernel.sum(),"same")
        mono=np.interp(np.arange(0,len(mono),rate/16000),np.arange(len(mono)),mono)
    return (np.clip(mono,-1.,1.)*32767).astype("<i2").tobytes()


class Recognizer:
    def __init__(self):
        self.model=None
        native=Path(__file__).resolve().parent/"native"
        with os.add_dll_directory(str(native/"voice")):
            self.lib=C.CDLL(str(native/"voice/libvosk.dll"))
        ptr,string,number=C.c_void_p,C.c_char_p,C.c_int
        for name,result,args in [
                ("model_new",ptr,[string]),("model_free",None,[ptr]),
                ("recognizer_new_grm",ptr,[ptr,C.c_float,string]),
                ("recognizer_new",ptr,[ptr,C.c_float]),("recognizer_free",None,[ptr]),
                ("recognizer_accept_waveform",number,[ptr,string,number]),
                ("recognizer_result",string,[ptr]),("recognizer_final_result",string,[ptr]),
                ("set_log_level",None,[number])]:
            fn=getattr(self.lib,"vosk_"+name)
            fn.restype=result
            fn.argtypes=args
        self.lib.vosk_set_log_level(-1)
        path=str(native/"ru")
        short=C.create_unicode_buffer(32768)
        if C.windll.kernel32.GetShortPathNameW(path,short,len(short)): path=short.value
        self.model=self.lib.vosk_model_new(path.encode("utf8"))
        if not self.model: raise RuntimeError("Не удалось открыть локальную русскую модель речи")

    def close(self):
        if self.model:
            self.lib.vosk_model_free(self.model)
            self.model=None

    def command(self,pcm,check):
        raw=self.recognize(pcm,check)
        phrase=raw.removeprefix("нова ")
        if phrase in SHORT or not raw or len(raw.split())>4 or phrase.startswith(
            ("спроси ","вопрос ","собери ","создай ","найди ","нажми ","вокал ","бит ","темп ")):
            return raw,False
        check()
        candidate=self.recognize(pcm,check,True)
        if candidate in SHORT:
            return candidate,True
        return raw,False

    def recognize(self,pcm,check,short=False):
        r=(self.lib.vosk_recognizer_new_grm(self.model,16000.,GRAMMAR) if short else
           self.lib.vosk_recognizer_new(self.model,16000.))
        if not r: raise RuntimeError("Не удалось запустить распознавание")
        try:
            parts=[]
            for pos in range(0,len(pcm),6400):
                check()
                buf=pcm[pos:pos+6400]
                ok=self.lib.vosk_recognizer_accept_waveform(r,buf,len(buf))
                if ok<0: raise RuntimeError("Ошибка распознавания")
                if ok: parts.append(self.lib.vosk_recognizer_result(r))
            parts.append(self.lib.vosk_recognizer_final_result(r))
            return " ".join(json.loads(s).get("text","") for s in parts).strip()
        finally:
            self.lib.vosk_recognizer_free(r)
