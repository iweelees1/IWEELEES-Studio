#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <commdlg.h>
#include <clap/clap.h>
#include <cstdio>
#include <cstdlib>
#include <new>
#include "engine.hpp"

// A compact data-only preset shared with Studio. No executable preset scripts.
constexpr char magic[8]={'I','W','R','A','C','K','0','1'};
struct Preset {char header[8];Values values;};
static_assert(sizeof(Preset)==8+8*N);
static bool valid(const Preset& p){
    if(std::memcmp(p.header,magic,8))return false;
    for(int i=0;i<N;i++)if(safe(i,p.values[i])!=p.values[i])return false;
    return true;
}
extern "C" __declspec(dllexport) Engine* iw_new(int rate){
    if(rate<16000||rate>384000)return nullptr;
    try{Engine* a=new Engine;try{a->setup(rate);}catch(...){delete a;throw;}return a;}catch(...){return nullptr;}
}
extern "C" __declspec(dllexport) void iw_run(Engine* e,float* data,int frames,const double* knobs){
    Values v;std::copy_n(knobs,N,v.begin());e->configure(v);
    for(int i=0;i<2*frames;i+=2)e->tick(data[i],data[i+1],data[i],data[i+1]);
}
extern "C" __declspec(dllexport) void iw_free(Engine *p){delete p;}

static const char* fx[]={CLAP_PLUGIN_FEATURE_AUDIO_EFFECT,CLAP_PLUGIN_FEATURE_STEREO,nullptr};
static const clap_plugin_descriptor_t desc={CLAP_VERSION,"studio.iweelees.nova.rack","IWEELEES Nova Rack",
    "IWEELEES","https://github.com/iweelees1/IWEELEES-Studio","","","0.5.0","Nova stereo processor",fx};
using Plugin=const clap_plugin_t*;
struct Rack {
    clap_plugin_t plugin{};
    const clap_host_t* host=nullptr;
    const clap_host_params_t* hostp=nullptr;
    Engine engine;
    std::atomic<double> knob[N];
    std::atomic<unsigned> changed{0};
    HWND window=nullptr, bars[N]{}, labels[N]{};
    WNDPROC previous=nullptr;
    Values shown{};
    Rack(){set(defaults());}
    Values get()const {Values p;for(int i=0;i<N;i++)p[i]=knob[i].load();return p;}
    void set(const Values& v){for(int i=0;i<N;i++)knob[i].store(v[i]);}
    void changed_ui(unsigned bits){
        changed.fetch_or(bits);
        if(hostp&&hostp->request_flush)hostp->request_flush(host);
    }
    void sync_ui(){
        for(int i=0;i<N;i++){
            double v=knob[i].load();if(v==shown[i])continue;
            auto c=controls[i];shown[i]=v;
            char line[128];std::snprintf(line,sizeof(line),"%s     %.1f %s",c.name,v,c.unit);
            SetWindowTextA(labels[i],line);
            SetScrollPos(bars[i],SB_CTL,int(std::round(1000*(v-c.lo)/(c.hi-c.lo))),TRUE);
        }
    }
    void save(){
        wchar_t path[4096]{}; OPENFILENAMEW o{}; o.lStructSize=sizeof o;
        o.hwndOwner=window;o.lpstrFile=path;o.nMaxFile=4096;
        o.lpstrFilter=L"Nova Rack (*.nvr)\0*.nvr\0\0";o.lpstrDefExt=L"nvr";
        o.Flags=OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST|OFN_OVERWRITEPROMPT;
        if(!GetSaveFileNameW(&o))return;
        auto ext=wcsrchr(path,L'.');
        if(!ext||_wcsicmp(ext,L".nvr")){MessageBoxW(window,L"Выбери расширение .nvr",L"Nova Rack",MB_OK);return;}
        Preset data{};std::memcpy(data.header,magic,8);data.values=get();
        FILE *f=nullptr;_wfopen_s(&f,path,L"wb");
        bool ok=f&&fwrite(&data,1,sizeof data,f)==sizeof data;
        if(f&&fclose(f))ok=false;
        if(!ok)MessageBoxW(window,L"Не удалось сохранить пресет.",L"Nova Rack",MB_OK|MB_ICONWARNING);
    }
    void load(){
        wchar_t path[4096]{};OPENFILENAMEW o{};o.lStructSize=sizeof o;
        o.hwndOwner=window;o.lpstrFile=path;o.nMaxFile=4096;
        o.lpstrFilter=L"Nova Rack (*.nvr)\0*.nvr\0\0";
        o.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST;
        if(!GetOpenFileNameW(&o))return;
        FILE *f=nullptr;Preset p{};_wfopen_s(&f,path,L"rb");
        bool ok=f&&fread(&p,1,sizeof p,f)==sizeof p&&fgetc(f)==EOF&&valid(p);
        if(f)fclose(f);
        if(!ok){MessageBoxW(window,L"Неверный файл Nova Rack.",L"IWEELEES",MB_OK);return;}
        set(p.values);changed_ui((1u<<N)-1);sync_ui();
    }
};
static Rack* rack(Plugin p){return static_cast<Rack*>(p->plugin_data);}
static LRESULT CALLBACK proc(HWND w,UINT msg,WPARAM wp,LPARAM lp){
    Rack* r=(Rack*)GetWindowLongPtrW(w,GWLP_USERDATA);if(!r)return DefWindowProcW(w,msg,wp,lp);
    if(msg==WM_COMMAND && HIWORD(wp)==BN_CLICKED){
        if(LOWORD(wp)==1)r->load();
        if(LOWORD(wp)==3)r->save();
        if(LOWORD(wp)==2){r->set(defaults());r->changed_ui((1u<<N)-1);r->sync_ui();}
        return 0;
    }
    if(msg==WM_CTLCOLORSTATIC){
        SetTextColor((HDC)wp,RGB(228,218,255));SetBkMode((HDC)wp,TRANSPARENT);
        return (LRESULT)GetStockObject(BLACK_BRUSH);
    }
    if(msg==WM_TIMER){r->sync_ui();return 0;}
    if(msg==WM_HSCROLL){
        for(int i=0;i<N;i++)if(HWND(lp)==r->bars[i]){
            int code=LOWORD(wp),v=GetScrollPos(r->bars[i],SB_CTL);
            if(code==SB_THUMBTRACK||code==SB_THUMBPOSITION)v=HIWORD(wp);
            else if(code==SB_LINELEFT||code==SB_PAGELEFT)v-=code==SB_PAGELEFT?50:2;
            else if(code==SB_LINERIGHT||code==SB_PAGERIGHT)v+=code==SB_PAGERIGHT?50:2;
            else return 0;
            auto c=controls[i];r->knob[i]=safe(i,c.lo+(c.hi-c.lo)*v/1000.);
            r->changed_ui(1u<<i);r->sync_ui();
        }
        return 0;
    }
    if(msg==WM_NCDESTROY)r->window=nullptr;
    return CallWindowProcW(r->previous,w,msg,wp,lp);
}
static bool supported(Plugin,const char* api,bool floating){
    return api&&!floating&&std::strcmp(api,CLAP_WINDOW_API_WIN32)==0;
}
static void destroy_gui(Plugin p){
    Rack* r=rack(p);
    if(r->window){KillTimer(r->window,1);DestroyWindow(r->window);r->window=nullptr;}
}
static bool parent_gui(Plugin p,const clap_window_t* win){
    if(!win||!supported(p,win->api,false)||!win->win32)return false;
    Rack* r=rack(p);if(r->window){SetParent(r->window,(HWND)win->win32);return true;}
    HWND w=CreateWindowW(L"STATIC",L"",WS_CHILD|SS_BLACKRECT,0,0,600,514,(HWND)win->win32,nullptr,nullptr,nullptr);
    if(!w)return false;
    r->window=w;SetWindowLongPtrW(w,GWLP_USERDATA,(LONG_PTR)r);
    r->previous=(WNDPROC)SetWindowLongPtrW(w,GWLP_WNDPROC,(LONG_PTR)proc);
    auto add=[&](LPCWSTR type,LPCWSTR name,int x,int y,int width,int height,int id){
        HWND c=CreateWindowW(type,name,WS_CHILD|WS_VISIBLE,x,y,width,height,w,(HMENU)(INT_PTR)id,nullptr,nullptr);
        SendMessageW(c,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return c;
    };
    add(L"STATIC",L"IWEELEES     /     NOVA RACK",16,16,216,23,0);
    add(L"BUTTON",L"Открыть .nvr",220,9,121,28,1);
    add(L"BUTTON",L"Сохранить .nvr",347,9,137,28,3);
    add(L"BUTTON",L"Сброс",490,9,90,28,2);
    for(int i=0;i<N;i++){
        int x=16+295*(i/9),y=53+50*(i%9);
        r->labels[i]=add(L"STATIC",L"",x,y,266,18,20+i);
        r->bars[i]=add(L"SCROLLBAR",L"",x,y+19,266,17,50+i);
        SetScrollRange(r->bars[i],SB_CTL,0,1000,FALSE);r->shown[i]=-10000;
    }
    r->sync_ui();SetTimer(w,1,75,nullptr);
    return true;
}
static const clap_plugin_gui_t gui={
    supported,[](Plugin,const char** api,bool* fl){*api=CLAP_WINDOW_API_WIN32;*fl=false;return true;},
    supported,destroy_gui,[](Plugin,double){return false;},
    [](Plugin,uint32_t* x,uint32_t* y){*x=600;*y=514;return true;},[](Plugin){return false;},
    [](Plugin,clap_gui_resize_hints_t*){return false;},[](Plugin,uint32_t*,uint32_t*){return false;},
    [](Plugin,uint32_t x,uint32_t y){return x==600&&y==514;},
    parent_gui,[](Plugin,const clap_window_t*){return false;},[](Plugin,const char*){},
    [](Plugin p){if(!rack(p)->window)return false;ShowWindow(rack(p)->window,SW_SHOW);return true;},
    [](Plugin p){if(!rack(p)->window)return false;ShowWindow(rack(p)->window,SW_HIDE);return true;}
};

static const clap_plugin_audio_ports_t ports={
    [](Plugin,bool)->uint32_t{return 1;},
    [](Plugin,uint32_t idx,bool input,clap_audio_port_info_t* b){
        if(idx)return false;*b={};b->id=0;b->in_place_pair=0;b->channel_count=2;
        b->port_type=CLAP_PORT_STEREO;b->flags=CLAP_AUDIO_PORT_IS_MAIN;
        strcpy_s(b->name,input?"Input":"Output");return true;
    }
};
static void emitChanges(Rack* r,const clap_output_events_t* out){
    if(!out)return;
    unsigned bits=r->changed.exchange(0);
    for(int i=0;i<N;i++)if(bits&(1u<<i)){
        clap_event_param_gesture_t gesture{};gesture.header.size=sizeof gesture;
        gesture.header.type=CLAP_EVENT_PARAM_GESTURE_BEGIN;gesture.param_id=i;
        out->try_push(out,&gesture.header);
        clap_event_param_value_t e{};e.header.size=sizeof e;e.header.type=CLAP_EVENT_PARAM_VALUE;
        e.param_id=i;e.channel=e.key=e.port_index=-1;e.note_id=-1;e.value=r->knob[i];
        out->try_push(out,&e.header);
        gesture.header.type=CLAP_EVENT_PARAM_GESTURE_END;out->try_push(out,&gesture.header);
    }
}
static void apply(Rack* r,const clap_event_header_t* h){
    if(h&&h->space_id==CLAP_CORE_EVENT_SPACE_ID&&h->type==CLAP_EVENT_PARAM_VALUE&&h->size>=sizeof(clap_event_param_value_t)){
        auto e=(const clap_event_param_value_t*)h;
        if(e->param_id<N)r->knob[e->param_id]=safe(e->param_id,e->value);
    }
}
static const clap_plugin_params_t params={
    [](Plugin)->uint32_t{return N;},
    [](Plugin,uint32_t i,clap_param_info_t* dst){
        if(i>=N)return false;*dst={};auto c=controls[i];
        dst->id=i;strcpy_s(dst->name,c.name);dst->min_value=c.lo;dst->max_value=c.hi;dst->default_value=c.zero;
        dst->flags=CLAP_PARAM_IS_AUTOMATABLE|CLAP_PARAM_REQUIRES_PROCESS;return true;
    },
    [](Plugin p,clap_id i,double* val){if(i>=N)return false;*val=rack(p)->knob[i];return true;},
    [](Plugin,clap_id i,double v,char* txt,uint32_t n){
        if(i>=N)return false;std::snprintf(txt,n,"%.2f %s",v,controls[i].unit);return true;},
    [](Plugin,clap_id i,const char* txt,double* v){
        if(i>=N)return false;char* end=nullptr;*v=safe(i,std::strtod(txt,&end));return end!=txt;},
    [](Plugin p,const clap_input_events_t* in,const clap_output_events_t* out){
        auto r=rack(p);emitChanges(r,out);if(in)for(uint32_t i=0;i<in->size(in);i++)apply(r,in->get(in,i));}
};

static const clap_plugin_state_t state={
    [](Plugin p,const clap_ostream_t* s){
        Preset a{};std::memcpy(a.header,magic,8);a.values=rack(p)->get();
        for(size_t off=0;off<sizeof a;){
            auto n=s->write(s,(char*)&a+off,sizeof a-off);if(n<=0)return false;off+=n;
        }
        return true;
    },
    [](Plugin p,const clap_istream_t* s){
        Preset a{};
        for(size_t off=0;off<sizeof a;){
            auto n=s->read(s,(char*)&a+off,sizeof a-off);if(n<=0)return false;off+=n;
        }
        if(!valid(a))return false;
        auto r=rack(p);r->set(a.values);
        if(r->hostp&&r->hostp->rescan)r->hostp->rescan(r->host,CLAP_PARAM_RESCAN_VALUES);
        return true;
    }
};
static clap_process_status process(Plugin p,const clap_process_t* audio){
    if(!audio||!audio->audio_inputs_count||!audio->audio_outputs_count)return CLAP_PROCESS_ERROR;
    auto src=audio->audio_inputs;auto dst=audio->audio_outputs;
    if(!src->data32||!dst->data32||src->channel_count<2||dst->channel_count<2)return CLAP_PROCESS_ERROR;
    auto r=rack(p);auto in=audio->in_events;
    uint32_t count=in?in->size(in):0,at=0;
    emitChanges(r,audio->out_events);
    r->engine.configure(r->get());
    for(uint32_t i=0;i<audio->frames_count;i++){
        while(at<count&&in->get(in,at)->time<=i){apply(r,in->get(in,at++));r->engine.configure(r->get());}
        r->engine.tick(src->data32[0][i],src->data32[1][i],dst->data32[0][i],dst->data32[1][i]);
    }
    dst->constant_mask=0;
    return CLAP_PROCESS_CONTINUE;
}
static Plugin make(const clap_plugin_factory_t*,const clap_host_t* h,const char* id){
    if(!h||!clap_version_is_compatible(h->clap_version)||!id||std::strcmp(id,desc.id))return nullptr;
    auto r=new(std::nothrow) Rack;if(!r)return nullptr;r->host=h;
    r->plugin={&desc,r,
        [](Plugin p){
            auto r=rack(p);
            if(r->host->get_extension)r->hostp=(const clap_host_params_t*)r->host->get_extension(r->host,CLAP_EXT_PARAMS);
            return true;},
        [](Plugin p){destroy_gui(p);delete rack(p);},
        [](Plugin p,double sr,uint32_t,uint32_t){
            if(!(sr>=16000&&sr<=384000))return false;
            try{rack(p)->engine.setup(sr);return true;}catch(...){return false;}},
        [](Plugin){},[](Plugin){return true;},[](Plugin){},[](Plugin p){rack(p)->engine.reset();},process,
        [](Plugin,const char* ext)->const void*{
            if(!std::strcmp(ext,CLAP_EXT_AUDIO_PORTS))return &ports;
            if(!std::strcmp(ext,CLAP_EXT_PARAMS))return &params;
            if(!std::strcmp(ext,CLAP_EXT_STATE))return &state;
            if(!std::strcmp(ext,CLAP_EXT_GUI))return &gui;
            return nullptr;},[](Plugin){}};
    return &r->plugin;
}
static const clap_plugin_factory_t factory={
    [](const clap_plugin_factory_t*)->uint32_t{return 1;},
    [](const clap_plugin_factory_t*,uint32_t i)->const clap_plugin_descriptor_t*{return i?nullptr:&desc;},make};
extern "C" __declspec(dllexport) const clap_plugin_entry_t clap_entry={
    CLAP_VERSION,[](const char*){return true;},[](){},
    [](const char* f)->const void*{return std::strcmp(f,CLAP_PLUGIN_FACTORY_ID)?nullptr:&factory;}};
