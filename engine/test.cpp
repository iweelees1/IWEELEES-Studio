// Small real CLAP host exercising GUI creation, state and sample equivalence.
#include <windows.h>
#include <clap/clap.h>
#include <cassert>
#include <cmath>
#include <cstring>
#include <vector>
#include <cstdio>
using Bytes=std::vector<char>;
int main(){
    HMODULE h=LoadLibraryW(L".\\NovaRack.clap");assert(h);
    auto e=(const clap_plugin_entry_t*)GetProcAddress(h,"clap_entry");assert(e&&e->init("NovaRack.clap"));
    auto f=(const clap_plugin_factory_t*)e->get_factory(CLAP_PLUGIN_FACTORY_ID);assert(f);
    clap_host_t host{};host.clap_version=CLAP_VERSION;host.name="IW test";host.version="1";
    auto p=f->create_plugin(f,&host,f->get_plugin_descriptor(f,0)->id);assert(p&&p->init(p));
    auto params=(const clap_plugin_params_t*)p->get_extension(p,CLAP_EXT_PARAMS);
    auto state=(const clap_plugin_state_t*)p->get_extension(p,CLAP_EXT_STATE);
    auto gui=(const clap_plugin_gui_t*)p->get_extension(p,CLAP_EXT_GUI);
    assert(params&&state&&gui&&params->count(p)==18);
    HWND parent=CreateWindowW(L"STATIC",L"Test",WS_POPUP,0,0,700,600,nullptr,nullptr,nullptr,nullptr);
    assert(parent&&gui->create(p,CLAP_WINDOW_API_WIN32,false));
    clap_window_t frame{};frame.api=CLAP_WINDOW_API_WIN32;frame.win32=parent;
    assert(gui->set_parent(p,&frame)&&gui->show(p));gui->hide(p);gui->destroy(p);DestroyWindow(parent);
    Bytes data;
    clap_ostream_t out{&data,[](const clap_ostream_t* s,const void* ptr,uint64_t n)->int64_t{
        auto& v=*(Bytes*)s->ctx;v.insert(v.end(),(const char*)ptr,(const char*)ptr+n);return n;}};
    assert(state->save(p,&out)&&data.size()==152);
    double values[18];memcpy(values,data.data()+8,144);
    values[0]=-2;values[3]=2;values[5]=-2;values[8]=2.7;values[14]=17;
    memcpy(data.data()+8,values,144);
    clap_istream_t in{&data,[](const clap_istream_t* s,void* ptr,uint64_t n)->int64_t{
        auto& v=*(Bytes*)s->ctx;if(v.size()!=n)return -1;memcpy(ptr,v.data(),n);return n;}};
    assert(state->load(p,&in));auto ref=data;data.clear();assert(state->save(p,&out)&&ref==data);
    data[0]=0;assert(!state->load(p,&in));
    for(double rate: {1000.,8000.,44100.5,192000.,768000.}) {
        assert(p->activate(p,rate,1,512)); p->deactivate(p);
    }
    assert(p->activate(p,48000,32,512)&&p->start_processing(p));
    auto start=(void*(*)(int))GetProcAddress(h,"iw_new");
    auto run=(void(*)(void*,float*,int,double*))GetProcAddress(h,"iw_run");
    auto end=(void(*)(void*))GetProcAddress(h,"iw_free");
    assert(start&&run&&end);void* engine=start(48000);assert(engine);
    float a[512],b[512],ab[1024],*parts[2]={a,b};clap_audio_buffer_t buf{};buf.channel_count=2;buf.data32=parts;
    clap_process_t block{};block.frames_count=512;block.audio_inputs=&buf;block.audio_outputs=&buf;
    block.audio_inputs_count=block.audio_outputs_count=1;
    for(int k=0;k<100;k++){
        for(int j=0;j<512;j++){a[j]=ab[2*j]=float(.5*sin((k*512+j)*.09));b[j]=ab[2*j+1]=.8f*a[j];}
        run(engine,ab,512,values);assert(p->process(p,&block)==CLAP_PROCESS_CONTINUE);
        for(int j=0;j<512;j++)assert(a[j]==ab[2*j]&&b[j]==ab[2*j+1]&&std::isfinite(a[j]));
    }
    end(engine);p->stop_processing(p);p->deactivate(p);p->destroy(p);e->deinit();FreeLibrary(h);
    puts("IWTEST Native CLAP GUI, state roundtrip, 18 controls and 51200 stereo frames identical");
}
