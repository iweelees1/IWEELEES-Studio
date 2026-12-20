// Local Windows session only. The host owns these blocks. Opt in per editor.
// No allocation, file access, system audio capture or locks in the processor.
struct Feed {
    static constexpr unsigned capacity=16384;
    struct Page{
        volatile LONG heartbeat,seq,head,rate,count,owner,load,token;
        float pcm[capacity];
    };
    static_assert(sizeof(Page)==32+4*capacity);
    HANDLE handles[3]{};
    Page* pages[3]{};
    std::atomic<Page*> current{nullptr};
    LONG id=LONG((uintptr_t(this)>>3)^GetCurrentProcessId())|1;
    std::atomic<LONG> nonce{0};
    bool attach(int i){
        detach();
        if(i<0||i>2)return false;
        if(!handles[i]){
            wchar_t tag[]=L"Local\\IWEELEES.060.Live.0";
            tag[wcslen(tag)-1]=wchar_t(L'0'+i);
            handles[i]=OpenFileMappingW(FILE_MAP_READ|FILE_MAP_WRITE,FALSE,tag);
            if(!handles[i])return false;
            pages[i]=(Page*)MapViewOfFile(handles[i],FILE_MAP_READ|FILE_MAP_WRITE,0,0,sizeof(Page));
        }
        auto* s=pages[i];
        if(!s||!s->token||DWORD(GetTickCount()-s->heartbeat)>1500)return false;
        if(InterlockedCompareExchange(&s->owner,id,0)!=0)return false;
        nonce=s->token;
        current.store(s);return true;
    }
    void detach(){
        auto* p=current.exchange(nullptr);
        if(p)InterlockedCompareExchange(&p->owner,0,id);
    }
    ~Feed(){
        detach();
        for(int i=0;i<3;i++){if(pages[i])UnmapViewOfFile(pages[i]);if(handles[i])CloseHandle(handles[i]);}
    }
    void push(float** data,int n,double hz,double micros){
        auto* s=current.load();
        if(!s||!s->token||s->token!=nonce||s->owner!=id||DWORD(GetTickCount()-s->heartbeat)>1500||n<=0)return;
        InterlockedIncrement(&s->seq);
        unsigned k=unsigned(s->head)&(capacity-1);
        for(int j=std::max(n-int(capacity),0);j<n;j++){
            float x=(data[0][j]+data[1][j])*.5f;
            s->pcm[k]=std::isfinite(x)?x:0;k=(k+1)&(capacity-1);
        }
        s->head=LONG(k);s->rate=LONG(hz);s->count=LONG(std::min(int(capacity),std::max(0,int(s->count))+std::min(n,int(capacity))));
        s->load=LONG(std::clamp(micros*hz/n*.01,0.,999999.));
        InterlockedIncrement(&s->seq);
    }
};
