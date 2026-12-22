#include "../Source/Canopy/Yule/Flight.h"
#include <mujoco/mujoco.h>
#include <cstdio>
using namespace Yule;
namespace {
V read3(const double* p){return {p[0],p[1],p[2]};}
struct Plant {
    mjModel* m=nullptr;
    mjData* d=nullptr;
    int tool=0;
    double kg=0;
    ~Plant(){if(d)mj_deleteData(d);if(m)mj_deleteModel(m);}
    bool init(const char* path,RigFrame& f){
        char error[1024]{};
        m=mj_loadXML(path,nullptr,error,sizeof(error));
        if(!m){fprintf(stderr,"%s\n",error);return false;}
        tool=mj_name2id(m,mjOBJ_SITE,"gripperframe");
        if(m->nu!=12 || m->nq!=13 || tool!=6 || m->nbody!=9)return false;
        d=mj_makeData(m);
        kg=mj_getTotalmass(m);
        f.anchor=f.position;
        d->qpos[0]=f.position.x;d->qpos[1]=f.position.y;d->qpos[2]=f.position.z;
        for(int i=0;i<6;i++){
            d->qpos[i+7]=d->ctrl[i+6]=f.command[i];
            d->ctrl[i]=kg*gravity/6;
        }
        mj_forward(m,d);
        sample(f);
        return true;
    }
    void sample(RigFrame& f){
        auto axes=[&](int body){
            auto r=d->xmat+body*9;
            return Axes{{r[0],r[3],r[6]},{r[1],r[4],r[7]},{r[2],r[5],r[8]}};
        };
        f.deck=axes(1);
        for(int i=0;i<7;i++)f.link[i]=axes(i+2);
        f.position=read3(d->qpos);
        f.velocity=read3(d->qvel);
        f.yaw=atan2(d->xmat[12],d->xmat[9]);
        f.tool=read3(d->site_xpos+3*tool);
        double v[6];
        mj_objectVelocity(m,d,mjOBJ_SITE,tool,v,0);
        f.toolVelocity=read3(v+3);
        for(int i=0;i<7;i++)f.joint[i]=read3(d->xpos+3*(i+2));
        for(int i=0;i<6;i++){
            f.hub[i]=read3(d->site_xpos+3*i);
            f.rotorN[i]=d->actuator_force[i];
            f.torqueNm[i]=d->actuator_force[6+i];
            f.angle[i]=d->qpos[7+i];
        }
    }
    void step(RigFrame& f){
        double h=m->opt.timestep;
        for(int tick=0;tick<4;tick++){
            auto* R=d->xmat+9;
            V z{R[2],R[5],R[8]};
            V omega=read3(d->qvel+3);
            V com=read3(d->subtree_com+3)-f.position;
            V a=((f.anchor-f.position)*5+(f.desired-f.velocity)*3.8).limit(3.2);
            V force=(up*gravity+a)*kg-f.load;
            V error=cross(z,force.unit());
            V world=error*17+cross(com,up*gravity*kg)-cross(f.tool-f.position,f.load);
            double roll=world.dot({R[0],R[3],R[6]})-omega.x*3.5;
            double pitch=world.dot({R[1],R[4],R[7]})-omega.y*3.5;
            double yaw=std::clamp(2*sin(f.headingTarget-f.yaw)-omega.z*1.4,-.65,.65);
            for(int i=0;i<6;i++){
                double angle=i*pi/3;
                double target=force.dot(z)/6+(sin(angle)*roll-cos(angle)*pitch)/(3*.48)
                              +(i%2?-1:1)*yaw/(6*.018);
                d->ctrl[i]+=(std::clamp(target,0.,f.maxN)-d->ctrl[i])*(1-exp(-h/.035));
                d->ctrl[6+i]=f.command[i];
                if(i==5 && f.jawGap>0)d->ctrl[11]=(f.jawGap-RigFrame::neutralGap)/RigFrame::lever-.025;
            }
            double load[]={f.load.x,f.load.y,f.load.z};
            mju_zero(d->qfrc_applied,m->nv);
            mj_applyFT(m,d,load,nullptr,d->site_xpos+3*tool,m->site_bodyid[tool],d->qfrc_applied);
            // Compliant pad reaction at a 75 mm lever, for the selected material thickness.
            if(f.jawGap>0){
                double compression=f.jawGap-RigFrame::gap(d->qpos[12]);
                if(compression>0)d->qfrc_applied[11]+=.075*std::max(0.,42000*compression-6*d->qvel[11]);
            }
            d->qfrc_applied[0]+=f.external.x;
            d->qfrc_applied[1]+=f.external.y;
            d->qfrc_applied[2]+=f.external.z;
            mj_step(m,d);
            sample(f);
        }
    }
};
}
extern "C" void* canopyStep(void* plant,const char* xml,RigFrame* f){
    auto* p=static_cast<Plant*>(plant);
    if(!f){delete p;return nullptr;}
    if(!p){
        p=new Plant;
        if(!p->init(xml,*f)){delete p;return nullptr;}
    }else p->step(*f);
    return p;
}
