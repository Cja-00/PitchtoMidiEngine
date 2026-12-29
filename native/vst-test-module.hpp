#pragma once
#include "test-host.hpp"
#include <pluginterfaces/vst/ivsthostapplication.h>
#include <pluginterfaces/vst/ivstmessage.h>
#include <pluginterfaces/vst/ivstnoteexpression.h>
#include <deque>
#include <string>
struct Application final : IHostApplication {
    tresult PLUGIN_API queryInterface(const TUID id,void** p) override {
        *p=nullptr;
        if(!equal(id,FUnknown_iid)&&!equal(id,IHostApplication_iid))return kNoInterface;
        *p=static_cast<IHostApplication*>(this);return kResultOk;
    }
    uint32 PLUGIN_API addRef() override{return 1;}
    uint32 PLUGIN_API release() override{return 1;}
    tresult PLUGIN_API getName(String128 name) override {wide(name,"PitchtoMidiEngine test");return kResultOk;}
    tresult PLUGIN_API createInstance(TUID,TUID,void** p) override{*p=nullptr;return kNotImplemented;}
};
struct Queue final : IParamValueQueue {
    ParamID id;
    std::vector<std::pair<int32,ParamValue>> points;
    tresult PLUGIN_API queryInterface(const TUID,void**) override{return kNoInterface;}
    uint32 PLUGIN_API addRef() override{return 1;}
    uint32 PLUGIN_API release() override{return 1;}
    ParamID PLUGIN_API getParameterId() override{return id;}
    int32 PLUGIN_API getPointCount() override{return int(points.size());}
    tresult PLUGIN_API getPoint(int32 i,int32& u,ParamValue& v) override{
        if(unsigned(i)>=points.size())return kResultFalse;
        u=points[i].first;v=points[i].second;return kResultOk;
    }
    tresult PLUGIN_API addPoint(int32 u,ParamValue v,int32& i) override{
        i=int(points.size());points.emplace_back(u,v);return kResultOk;
    }
};
struct Changes final : IParameterChanges {
    std::deque<Queue> queues;
    tresult PLUGIN_API queryInterface(const TUID,void**) override{return kNoInterface;}
    uint32 PLUGIN_API addRef() override{return 1;}
    uint32 PLUGIN_API release() override{return 1;}
    int32 PLUGIN_API getParameterCount() override{return int(queues.size());}
    IParamValueQueue* PLUGIN_API getParameterData(int32 i) override {
        return unsigned(i)<queues.size()?&queues[i]:nullptr;
    }
    IParamValueQueue* PLUGIN_API addParameterData(const ParamID& id,int32& i) override{
        i=0;
        for(auto& q:queues){if(q.id==id)return &q;i++;}
        queues.emplace_back();queues.back().id=id;
        return &queues.back();
    }
};
template<class T>T* optional(FUnknown* c,const TUID id){
    void* v=nullptr;
    return c->queryInterface(id,&v)==kResultOk?static_cast<T*>(v):nullptr;
}
struct Module {
    HMODULE lib;
    IPluginFactory* f;
    Module(const char* path){
        lib=LoadLibraryA(path);CHECK(lib);
        auto init=reinterpret_cast<bool(*)()>(GetProcAddress(lib,"InitDll"));
        auto factory=reinterpret_cast<IPluginFactory*(*)()>(GetProcAddress(lib,"GetPluginFactory"));
        CHECK(init&&factory&&init());f=factory();CHECK(f);
    }
    ~Module(){
        f->release();
        auto end=reinterpret_cast<bool(*)()>(GetProcAddress(lib,"ExitDll"));
        CHECK(end&&end());FreeLibrary(lib);
    }
};
