// Reads the real scale of a VST3 plugin's parameters, outside Live.
// Usage: vst3_scale PATH.vst3 [part total]   -> one JSON line per parameter.
// Declares by hand the small part of the VST3 binary interface it needs, so no SDK is required.
#import <Cocoa/Cocoa.h>
#include <string>
#include <vector>
#include <cmath>
#include <unistd.h>
typedef int32_t R; typedef char16_t S128[128]; typedef unsigned char U[16];
static const U iFU={0,0,0,0,0,0,0,0,0xC0,0,0,0,0,0,0,0x46};
static const U iComp={0xE8,0x31,0xFF,0x31,0xF2,0xD5,0x43,0x01,0x92,0x8E,0xBB,0xEE,0x25,0x69,0x78,0x02};
static const U iCtl={0xDC,0xD7,0xBB,0xE3,0x77,0x42,0x44,0x8D,0xA8,0x74,0xAA,0xCC,0x97,0x9C,0x75,0x9E};
static const U iCP={0x70,0xA4,0x15,0x6F,0x6E,0x6E,0x40,0x26,0x98,0x91,0x48,0xBF,0xAA,0x60,0xD8,0xD1};
static const U iHA={0x58,0xE5,0x95,0xCC,0xDB,0x2D,0x49,0x69,0x8B,0x6A,0xAF,0x8C,0x36,0xA6,0x64,0xE5};
static const U iAP={0x42,0x04,0x3F,0x99,0xB7,0xDA,0x45,0x3C,0xA5,0x69,0xE7,0x9D,0x9A,0xAE,0xC3,0x3D};
struct FU{virtual R qi(const U,void**)=0;virtual uint32_t ar()=0;virtual uint32_t rl()=0;};
struct ClassInfo{U cid;int32_t card;char cat[32];char name[64];};
struct Factory:FU{virtual R info(void*)=0;virtual int32_t n()=0;virtual R ci(int32_t,ClassInfo*)=0;virtual R mk(const U,const U,void**)=0;};
struct Base:FU{virtual R init(FU*)=0;virtual R term()=0;};
struct Comp:Base{virtual R ctlId(U)=0;virtual R io(int)=0;virtual int32_t busCount(int,int)=0;virtual R bi(int,int,int,void*)=0;
  virtual R ri(void*,void*)=0;virtual R activateBus(int,int,int,unsigned char)=0;virtual R active(unsigned char)=0;};
struct ParamInfo{uint32_t id;S128 title,shortTitle,units;int32_t steps;double def;int32_t unit,flags;};
struct Ctl:Base{virtual R scs(void*)=0;virtual R ss(void*)=0;virtual R gs(void*)=0;virtual int32_t n()=0;virtual R pi(int32_t,ParamInfo*)=0;
  virtual R str(uint32_t,double,S128)=0;virtual R val(uint32_t,char16_t*,double*)=0;virtual double n2p(uint32_t,double)=0;
  virtual double p2n(uint32_t,double)=0;virtual double get(uint32_t)=0;virtual R set(uint32_t,double)=0;};
struct Setup{int32_t mode,size,maxn;double sr;};
struct Bus{int32_t nc;uint64_t silent;float**b;};
struct Obj:FU{R qi(const U,void**o)override{*o=this;return 0;}uint32_t ar()override{return 9;}uint32_t rl()override{return 9;}};
struct Queue:Obj{uint32_t id=0;double v=0;virtual uint32_t pid(){return id;}virtual int32_t pc(){return 1;}
  virtual R gp(int32_t,int32_t*o,double*x){*o=0;*x=v;return 0;}virtual R ap(int32_t,double,int32_t*){return -1;}};
struct Changes:Obj{Queue*q=0;int32_t k=0;virtual int32_t cnt(){return k;}virtual Queue*get(int32_t i){return i<k?q:0;}
  virtual Queue*add(const uint32_t*,int32_t*){return 0;}};
struct Data{int32_t mode,size,n,ni,no;Bus*in,*out;Changes*ic,*oc;void*ie,*oe,*ctx;};
struct Proc:FU{virtual R sba(uint64_t*,int32_t,uint64_t*,int32_t)=0;virtual R gba(int,int,uint64_t*)=0;virtual R can(int32_t)=0;
  virtual uint32_t lat()=0;virtual R setup(Setup*)=0;virtual R processing(unsigned char)=0;virtual R process(Data*)=0;};
struct Conn:FU{virtual R con(Conn*)=0;virtual R dis(Conn*)=0;virtual R notify(void*)=0;};
struct Host:FU{R qi(const U i,void**o)override{if(!memcmp(i,iFU,16)||!memcmp(i,iHA,16)){*o=this;return 0;}*o=0;return -1;}
  uint32_t ar()override{return 9;}uint32_t rl()override{return 9;}
  virtual R getName(S128 s){memcpy(s,u"Scale",12);return 0;}virtual R ci(U,U,void**o){*o=0;return -1;}};

static NSString*ns(const char16_t*s){size_t n=0;while(n<128&&s[n])n++;return [NSString stringWithCharacters:(const unichar*)s length:n]?:@"";}
static NSString*trim(NSString*s){return [s stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];}
static void emit(id o){NSData*d=[NSJSONSerialization dataWithJSONObject:o options:0 error:nil];
  printf("@@%s\n",[[NSString alloc]initWithData:d encoding:NSUTF8StringEncoding].UTF8String);fflush(stdout);}
static void pump(double s){[[NSRunLoop currentRunLoop]runUntilDate:[NSDate dateWithTimeIntervalSinceNow:s]];}

int main(int argc,char**argv){alarm(55);@autoreleasepool{
  if(argc<2){fprintf(stderr,"usage: vst3_scale PATH.vst3 [part total]\n");return 2;}
  int part=argc>3?atoi(argv[2]):0,total=argc>3?atoi(argv[3]):1;
  [NSApplication sharedApplication];
  CFBundleRef b=CFBundleCreate(0,(CFURLRef)[NSURL fileURLWithPath:@(argv[1])]);
  if(!b||!CFBundleLoadExecutable(b)){fprintf(stderr,"could not load the plugin\n");return 1;}
  auto entry=(bool(*)(CFBundleRef))CFBundleGetFunctionPointerForName(b,CFSTR("bundleEntry"));if(entry)entry(b);
  auto getf=(Factory*(*)())CFBundleGetFunctionPointerForName(b,CFSTR("GetPluginFactory"));
  if(!getf){fprintf(stderr,"not a valid VST3\n");return 1;}
  Factory*f=getf();static Host host;
  for(int i=0;i<f->n();i++){ClassInfo k{};f->ci(i,&k);if(strcmp(k.cat,"Audio Module Class"))continue;
    Comp*co=0;Ctl*ct=0;if(f->mk(k.cid,iComp,(void**)&co)||!co)continue;co->init(&host);
    if(co->qi(iCtl,(void**)&ct)||!ct){U id;co->ctlId(id);f->mk(id,iCtl,(void**)&ct);if(!ct)continue;ct->init(&host);
      Conn*a=0,*d=0;co->qi(iCP,(void**)&a);ct->qi(iCP,(void**)&d);if(a&&d){a->con(d);d->con(a);}}
    pump(1);
    Proc*ap=0;co->qi(iAP,(void**)&ap);
    int ni=std::min(8,(int)co->busCount(0,0)),no=std::min(8,(int)co->busCount(0,1));
    if(ap){uint64_t st[8];for(auto&x:st)x=3;ap->sba(st,ni,st,no);Setup su{0,0,512,48000};ap->setup(&su);
      for(int j=0;j<ni;j++)co->activateBus(0,0,j,1);for(int j=0;j<no;j++)co->activateBus(0,1,j,1);
      co->active(1);ap->processing(1);}
    static float buf[2][512];float*ch[2]={buf[0],buf[1]};
    // Many plugins only apply a change while processing audio: process silence, then wait for the controller.
    auto put=[&](uint32_t id,double v){ct->set(id,v);if(ap){memset(buf,0,sizeof buf);Queue q;q.id=id;q.v=v;Changes in,out;in.q=&q;in.k=1;
        std::vector<Bus>I(8,Bus{2,0,ch}),O(8,Bus{2,0,ch});Data d{0,0,512,ni,no,I.data(),O.data(),&in,&out,0,0,0};ap->process(&d);in.k=0;ap->process(&d);}
      for(int w=0;w<25;w++){pump(0.004);if(fabs(ct->get(id)-v)<1e-4)break;}pump(0.004);};
    emit(@{@"device":@(k.name)});
    int seen=0;
    for(int p=0;p<ct->n();p++){ParamInfo q{};ct->pi(p,&q);NSString*t=trim(ns(q.title));
      if(!t.length||[t hasPrefix:@"MIDI"]||[t containsString:@"CC "]||(q.flags&0x18000))continue; // program change and bypass
      if(seen++%total!=part)continue;
      int n=q.steps>0&&q.steps<=128?q.steps:50;NSMutableArray*pts=[NSMutableArray array];
      for(int j=0;j<=n;j++){double v=(double)j/n;put(q.id,v);S128 o{};ct->str(q.id,v,o);
        [pts addObject:@[@(round(v*1e6)/1e6),trim(ns(o))]];}
      put(q.id,q.def);
      emit(@{@"order":@(p),@"name":t,@"units":trim(ns(q.units)),@"steps":@(q.steps),@"points":pts});}
    emit(@{@"done":@YES});break;}
  fflush(stdout);_exit(0);}}
