// Nova Rack. Identical stereo processing in the offline renderer and CLAP host.
#pragma once
#include <algorithm>
#include <cmath>
#include <array>
#include <vector>
#include <cstdint>
#include <cstring>
#include <atomic>

struct Control {const char *name,*unit; double lo,hi,zero;};
constexpr Control controls[]={
    {"Input","dB",-36,24,0},
    {"Pan","%",-100,100,0},
    {"High pass","Hz",0,450,0},
    {"Bass 100","dB",-12,12,0},
    {"Body 350","dB",-12,12,0},
    {"Presence 3k","dB",-12,12,0},
    {"Air 10k","dB",-12,12,0},
    {"Threshold","dB",-60,0,-20},
    {"Ratio",":1",1,12,1},
    {"Drive","%",0,100,0},
    {"Pitch","ct",-200,200,0},
    {"Width","%",0,180,100},
    {"Delay","ms",40,900,260},
    {"Echo","%",0,60,0},
    {"Reverb","%",0,70,0},
    {"Output","dB",-30,18,0},
    {"Ceiling","dB",-12,0,0},
    {"De-ess","%",0,100,0},
};
constexpr int N=sizeof controls/sizeof *controls;
constexpr double pi=3.141592653589793;
using Values=std::array<double,N>;
inline Values defaults(){Values x{};for(int j=0;j<N;j++)x[j]=controls[j].zero;return x;}
inline double safe(int j,double x){
    auto c=controls[j];return std::isfinite(x)?std::clamp(x,c.lo,c.hi):c.zero;
}
inline double amp(double db){return std::pow(10.,db/20);}
struct Biquad {
    double a=1,b=0,c=0,d=0,e=0,u=0,v=0;
    void clear(){u=v=0;}
    void set(double sr,double hz,double db,int kind){
        if(hz<1||(kind&&db==0)){a=1;b=c=d=e=0;return;}
        double w=2*pi*std::min(sr*.44,hz)/sr,co=std::cos(w),si=std::sin(w);
        double A=std::sqrt(amp(db)),al=si/(kind==1?1.8:std::sqrt(2.)),z=0;
        if(kind==0){a=c=(1+co)/2;b=-2*a;z=1+al;d=-2*co;e=1-al;}
        if(kind==1){a=1+al*A;b=d=-2*co;c=1-al*A;z=1+al/A;e=1-al/A;}
        if(kind>=2){
            double sign=kind==2?-1.:1.,t=2*std::sqrt(A)*al;
            a=A*(A+1+sign*(A-1)*co+t); b=-2*A*(sign*(A-1)+(A+1)*co);
            c=A*(A+1+sign*(A-1)*co-t);z=A+1-sign*(A-1)*co+t;
            d=2*(sign*(A-1)-(A+1)*co);e=A+1-sign*(A-1)*co-t;
        }
        a/=z;b/=z;c/=z;d/=z;e/=z;
    }
    double run(double x){double y=a*x+u;u=b*x-d*y+v;v=c*x-e*y;return y;}
};
struct Delay {
    std::vector<float> buf;
    int idx=0;
    void prepare(int n){buf.assign(n,0);idx=0;}
    void clear(){std::fill(buf.begin(),buf.end(),0.f);idx=0;}
    double read(double samples)const{
        double at=idx-samples;if(at<0)at+=buf.size();int i=int(at);
        return buf[i]+(buf[(i+1)%buf.size()]-buf[i])*(at-i);
    }
    void push(double x){buf[idx]=float(x);if(++idx==int(buf.size()))idx=0;}
    double comb(double x,double fb){double y=buf[idx];push(x+fb*y);return y;}
};
struct Channel {
    Biquad eq[5],sibilance;
    Delay pitch,tap,room[4],scatter[2];
    double damp=0,env=0;
    void prepare(double sr,int right){
        pitch.prepare(int(sr*.065)+32); tap.prepare(int(sr)+64);
        for(int i=0;i<4;i++)room[i].prepare(int(sr*(.0283+i*.00473+right*.00137+i*i*.00013)));
        scatter[0].prepare(int(sr*(.0047+right*.0004)));
        scatter[1].prepare(int(sr*(.0019+right*.0002)));
        sibilance.set(sr,5600,0,0);
    }
    void clear(){
        pitch.clear();tap.clear();for(auto& r:room)r.clear();for(auto& r:scatter)r.clear();
        for(auto& f:eq)f.clear();sibilance.clear();damp=env=0;
    }
    double color(double x,double rate,const Values& k,double phase,double decay){
        pitch.push(x);
        if(k[10]!=0){
            double p2=phase+.5;if(p2>=1)p2--;
            double w=.5-.5*std::cos(phase*2*pi);
            x=w*pitch.read(rate*.045*phase+2)+(1-w)*pitch.read(rate*.045*p2+2);
        }
        for(auto& f:eq)x=f.run(x);
        const double h=sibilance.run(x);
        env=std::max(std::abs(h),env*decay);
        return x-h*.009*k[17]*std::clamp((env-.033)*12,0.,1.);
    }
    double space(double x,double rate,const Values& k){
        double echo=tap.read(rate*k[12]*.001);
        tap.push(x+echo*.29);
        damp+=.38*(x-damp);
        double wet=0;
        for(int i=0;i<4;i++)wet+=room[i].comb(damp,.78-.029*i);
        wet*=.29;
        for(auto& s:scatter){double z=s.comb(wet,.55);wet=.6975*z-.55*wet;}
        return x+.01*k[13]*echo+.01*k[14]*wet;
    }
};
struct Engine {
    Channel ch[2];
    Values k{};
    double sr=48000,phase=0,step=0,env=0,att=0,rel=0,decay=0,lim=1,peak=1,tr=1,output=1,drive=0,scale=1,gains[2]{};
    bool ready=false;
    void setup(double rate){
        sr=rate;att=std::exp(-1/(sr*.006));rel=std::exp(-1/(sr*.102));decay=std::exp(-1/(sr*.018));
        for(int i=0;i<2;i++)ch[i].prepare(sr,i);ready=false;
        reset();
    }
    void reset(){for(auto& c:ch)c.clear();phase=env=0;lim=1;}
    void configure(Values v){
        if(ready&&v==k)return;
        for(int i=0;i<N;i++)k[i]=safe(i,v[i]);ready=true;
        step=(1.-std::pow(2.,k[10]/1200.))/(.045*sr);
        gains[0]=amp(k[0])*std::min(1.,1-k[1]*.01);
        gains[1]=amp(k[0])*std::min(1.,1+k[1]*.01);
        for(auto& c:ch){
            c.eq[0].set(sr,k[2],0,0);c.eq[1].set(sr,100,k[3],2);
            c.eq[2].set(sr,350,k[4],1);c.eq[3].set(sr,3000,k[5],1);
            c.eq[4].set(sr,10000,k[6],3);
        }
        tr=amp(k[7]);peak=amp(k[16]);output=amp(k[15]);
        drive=k[9]*.047;scale=drive?1/std::tanh(drive):1;
    }
    void tick(float l,float r,float &ol,float &orr){
        double a=ch[0].color(std::isfinite(l)?gains[0]*l:0,sr,k,phase,decay);
        double b=ch[1].color(std::isfinite(r)?gains[1]*r:0,sr,k,phase,decay);
        phase+=step;phase-=std::floor(phase);
        double x=std::max(std::abs(a),std::abs(b));double blend=x>env?att:rel;
        env=blend*env+(1-blend)*x;
        if(env>tr&&k[8]>1){double g=std::pow(tr/env,1-1/k[8]);a*=g;b*=g;}
        if(drive>0){a=std::tanh(a*drive)*scale;b=std::tanh(b*drive)*scale;}
        a=ch[0].space(a,sr,k);b=ch[1].space(b,sr,k);
        double mid=(a+b)*.5*output,side=(a-b)*.005*k[11]*output;
        a=mid+side;b=mid-side;
        double g=peak/std::max({peak,std::abs(a),std::abs(b)});
        lim=std::min(g,lim*rel+1-rel);
        ol=float(a*lim);orr=float(b*lim);
    }
};
