// IWEELEES stereo effects for the MIT Steinberg VST3 SDK.
// A generated bundle contains this fixed, reviewed processor and a bounded data-only recipe.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include "public.sdk/source/vst/vstsinglecomponenteffect.h"
#include "public.sdk/source/main/pluginfactory.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include "pluginterfaces/base/ibstream.h"
#include "engine.hpp"
#include <windows.h>
#include <cwchar>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <chrono>
using namespace Steinberg;
using namespace Steinberg::Vst;
extern HINSTANCE ghInst;
struct Recipe {
    char header[8]; TUID id; unsigned color, count; char name[64]; Values stage[3];
};
static_assert(sizeof(Recipe)==528);
static Recipe recipe{};
static bool loadRecipe(){
    wchar_t path[32768]{};
    if(!GetModuleFileNameW(ghInst,path,32768))return false;
    auto dir=std::filesystem::path(path).parent_path().parent_path();
    std::ifstream in(dir/L"Resources"/L"rack.iw",std::ios::binary);
    Recipe cfg{};
    if(!in.read((char*)&cfg,sizeof cfg)||in.peek()!=EOF||std::memcmp(cfg.header,"IWVST060",8)||
        !cfg.count||cfg.count>3||cfg.name[63]||!cfg.name[0])return false;
    for(unsigned s=0;s<cfg.count;s++)
        for(int j=0;j<N;j++) if(safe(j,cfg.stage[s][j])!=cfg.stage[s][j]) return false;
    recipe=cfg; return true;
}
static int num(){return int(recipe.count)*N;}
static double plain(int idx,double x){
    auto c=controls[idx%N];return c.lo+std::clamp(x,0.,1.)*(c.hi-c.lo);
}
static double norm(int idx,double x){
    auto c=controls[idx%N];return (x-c.lo)/(c.hi-c.lo);
}
#include "live.hpp"
class Fx final : public SingleComponentEffect {
    Engine stages[3];
    std::atomic<double> knobs[3*N+1]{};
    bool active=false;
public:
    Feed feed;
    static FUnknown* create(void*){return static_cast<IComponent*>(new Fx);}
    tresult PLUGIN_API initialize(FUnknown* host) override {
        tresult r=SingleComponentEffect::initialize(host); if(r!=kResultOk)return r;
        addAudioInput(STR16("Stereo In"),SpeakerArr::kStereo);
        addAudioOutput(STR16("Stereo Out"),SpeakerArr::kStereo);
        for(int i=0;i<num();i++){
            int j=i%N; auto c=controls[j];
            char title[64];std::snprintf(title,64,"%d / %s",i/N+1,c.name);
            String128 name{},unit{};
            for(int k=0;title[k];k++)name[k]=title[k];
            for(int k=0;c.unit[k];k++)unit[k]=c.unit[k];
            double initial=recipe.stage[i/N][j];
            auto* p=new RangeParameter(name,i,unit,c.lo,c.hi,initial);
            p->setPrecision(2);
            parameters.addParameter(p);
            knobs[i]=norm(i,initial);
        }
        parameters.addParameter(STR16("Bypass"),nullptr,1,0.,
            ParameterInfo::kIsBypass|ParameterInfo::kCanAutomate,num());
        return kResultOk;
    }
    tresult PLUGIN_API setBusArrangements(SpeakerArrangement* in,int32 ni,SpeakerArrangement* out,int32 no) override {
        return ni==1&&no==1&&in[0]==SpeakerArr::kStereo&&out[0]==SpeakerArr::kStereo?kResultOk:kResultFalse;
    }
    tresult PLUGIN_API setActive(TBool on) override {
        active=false;
        if(!on)return kResultOk;
        if(!(processSetup.sampleRate>=1000&&processSetup.sampleRate<=1536000))return kResultFalse;
        try{for(unsigned j=0;j<recipe.count;++j)stages[j].setup(processSetup.sampleRate);}
        catch(...){return kResultFalse;}
        active=true; return kResultOk;
    }
    tresult PLUGIN_API setProcessing(TBool on) override{
        if(on&&active)for(unsigned j=0;j<recipe.count;++j)stages[j].reset();
        return kResultOk;
    }
    uint32 PLUGIN_API getTailSamples() override {return uint32(processSetup.sampleRate*6*recipe.count);}
    tresult PLUGIN_API setParamNormalized(ParamID id,ParamValue v) override {
        if(id>unsigned(num())||!std::isfinite(v))return kInvalidArgument;
        knobs[id]=std::clamp(v,0.,1.);
        return SingleComponentEffect::setParamNormalized(id,knobs[id].load());
    }
    ParamValue PLUGIN_API getParamNormalized(ParamID id) override{
        return id<=unsigned(num())?knobs[id].load():0;
    }
    tresult PLUGIN_API getState(IBStream* f) override{
        if(!f)return kInvalidArgument;
        double data[3*N+2]={600.+recipe.count};
        for(int i=0;i<=num();i++)data[i+1]=knobs[i].load();
        int32 bytes=(num()+2)*sizeof(double),n=0;
        return f->write(data,bytes,&n)==kResultOk&&n==bytes?kResultOk:kResultFalse;
    }
    tresult PLUGIN_API setState(IBStream* f) override{
        if(!f)return kInvalidArgument;
        double data[3*N+2]={};
        int32 bytes=(num()+2)*sizeof(double),n=0;
        if(f->read(data,bytes,&n)!=kResultOk||n!=bytes||data[0]!=600.+recipe.count)return kResultFalse;
        for(int i=0;i<=num();i++)if(!(data[i+1]>=0&&data[i+1]<=1))return kResultFalse;
        for(int i=0;i<=num();i++)setParamNormalized(i,data[i+1]);
        return kResultOk;
    }
    tresult PLUGIN_API process(ProcessData& data) override {
        if(data.inputParameterChanges){
            auto changes=data.inputParameterChanges;
            for(int32 i=0;i<changes->getParameterCount();++i){
                auto q=changes->getParameterData(i);
                int32 offset;ParamValue v{};
                if(q&&q->getParameterId()<=unsigned(num())&&q->getPointCount()>0&&
                   q->getPoint(q->getPointCount()-1,offset,v)==kResultOk&&std::isfinite(v))
                    knobs[q->getParameterId()]=std::clamp(v,0.,1.);
            }
        }
        if(!data.numSamples||!data.numInputs||!data.numOutputs)return kResultOk;
        if(!active||data.symbolicSampleSize!=kSample32||!data.inputs||!data.outputs||
           data.inputs[0].numChannels!=2||data.outputs[0].numChannels!=2)return kResultFalse;
        auto clock=std::chrono::steady_clock::now();
        auto in=data.inputs[0].channelBuffers32; auto out=data.outputs[0].channelBuffers32;
        if(!in||!out||!in[0]||!in[1]||!out[0]||!out[1])return kResultFalse;
        for(unsigned s=0;s<recipe.count;s++){
            Values values{};
            for(int i=0;i<N;i++)values[i]=plain(i,knobs[s*N+i].load());
            stages[s].configure(values);
        }
        bool bypass=knobs[num()].load()>=.5;
        data.outputs[0].silenceFlags=0;
        for(int32 frame=0;frame<data.numSamples;frame++){
            float a=in[0][frame],b=in[1][frame];
            if(!bypass)for(unsigned s=0;s<recipe.count;s++)stages[s].tick(a,b,a,b);
            out[0][frame]=a;out[1][frame]=b;
        }
        if(feed.current.load())feed.push(out,data.numSamples,processSetup.sampleRate,
            std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-clock).count());
        return kResultOk;
    }
    IPlugView* PLUGIN_API createView(FIDString type) override;
};

#include "editor.hpp"

BEGIN_FACTORY("IWEELEES","https://github.com/iweelees1/IWEELEES-Studio","",0)
    try{
        if(loadRecipe()){
            PClassInfo2 item(recipe.id,PClassInfo::kManyInstances,kVstAudioEffectClass,recipe.name,
                0,"Fx","IWEELEES","0.6.0",kVstVersionString);
            gPluginFactory->registerClass(&item,Fx::create);
        }
    }catch(...){}
END_FACTORY

// Called only by the disposable preflight process. Exercise the exact active stereo path.
extern "C" __declspec(dllexport) int iw_preflight(double* out){
    if(!out||!recipe.count)return 1;
    auto* fx=new Fx;
    if(fx->initialize(nullptr)!=kResultOk){fx->release();return 2;}
    ProcessSetup setup{};setup.sampleRate=48000.;setup.maxSamplesPerBlock=256;setup.symbolicSampleSize=kSample32;
    if(fx->setupProcessing(setup)!=kResultOk||fx->setActive(true)!=kResultOk){
        fx->terminate();fx->release();return 3;}
    fx->setProcessing(true);
    ProcessData data{};AudioBusBuffers audio{};float left[256],right[256],*lr[]={left,right};
    audio.numChannels=2;audio.channelBuffers32=lr;
    data.inputs=data.outputs=&audio;data.numSamples=256;data.numInputs=data.numOutputs=1;
    data.symbolicSampleSize=kSample32;
    double peak=0.,largest=0.,prev=0.;int onset=-1;int err=0;
    auto start=std::chrono::steady_clock::now();
    for(int k=0;k<375;k++){
        for(int i=0;i<256;i++){
            int n=k*256+i;float x=n==0?.15f:n<4096||n>72000?0.f:float(.3*sin(n*.068)+.13*sin(n*.59));
            left[i]=x;right[i]=.8f*x;
        }
        if(fx->process(data)!=kResultOk){err=4;break;}
        for(int i=0;i<256;i++){
            double v=std::max(fabs(left[i]),fabs(right[i]));
            if(!std::isfinite(left[i])||!std::isfinite(right[i])||v>1.001){err=5;break;}
            if(v>1e-6&&onset<0)onset=k*256+i;
            largest=std::max(largest,fabs(v-prev));prev=v;peak=std::max(peak,v);
        }
    }
    out[0]=peak;out[1]=onset/48.;out[2]=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count()*50.;
    out[3]=largest;fx->setProcessing(false);fx->setActive(false);fx->terminate();fx->release();
    return err?err:(peak>1e-6?0:6);
}
