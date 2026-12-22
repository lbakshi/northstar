#pragma once
#include "Flight.h"
#include <cstdint>

namespace Yule {
// A bough's cantilever mode moves its twigs. Each tapered needle has its
// own compliant tip, bending velocity and recovery. Rest lengths in metres.
struct Needle {
    V base,axis;
    double fraction;
    V offset{},speed{};
};
struct Stick {V a,b;double radius,f0,f1;};
struct Bough {
    V root,center;
    double bound,length;
    std::vector<Stick> wood;
    std::vector<Needle> needles;
    V bend{},speed{},sway{};
    bool awake=false,dirty=true;

};
struct Fir {
    std::vector<Bough> limbs;
    unsigned seed=11907;
    int touches=0;
    double random(){
        seed=seed*1664525u+1013904223u;
        return double(seed>>8)/16777216;
    }
    void spray(Bough& b,V a,V axis,double f0,double f1,double radius){
        V line=axis.unit(),side=cross(line,up).unit(),normal=cross(side,line);
        b.wood.push_back({a,a+axis,radius,f0,f1});
        int n=int(axis.len()*510);
        for(int j=0;j<n;j++){
            double t=(j+random())/n;
            double az=j*2.4+.35*random();
            V fan=side*std::cos(az)+normal*std::sin(az);
            V dir=(line*(.48+.46*random())+fan+up*.14).unit();
            b.needles.push_back({a+axis*t,dir*(.018+.019*random()),f0+(f1-f0)*t});
        }
    }
    Fir(){
        for(int level=0;level<15;level++){
            int count=level>11?5:8;
            for(int arm=0;arm<count;arm++){
                double z=.29+level*.110+.065*random();
                double angle=2*pi*arm/count+level*2.4+.29*random();
                V out=heading(angle),side=cross(up,out);
                double len=(.69-(z-.29)*.392)*(.83+.22*random());
                Bough b;
                b.root=tree+up*z;
                b.length=len;
                b.center=b.root+out*(len*.50);
                b.bound=.16+len*.72;
                auto spine=[&](double t){
                    return b.root+out*(t*len)+up*(len*t*(.22*t-.30+.018*level));
                };
                int pairs=std::max(3,int(18*len));
                for(int j=0;j<pairs;j++){
                    double f=double(j)/pairs,g=double(j+1)/pairs;
                    V p=spine(f),q=spine(g);
                    spray(b,p,q-p,f,g,.002+len*(1-f)*.012);
                    for(int sign:{-1,1}){
                        double t=f+.5*(g-f)*random();
                        V u=spine(t);
                        double size=(.040+len*.33*(1-t))*(.8+.38*random());
                        V dir=(out*.68+side*sign+up*(.04+.47*random())).unit();
                        V v=u+dir*size;
                        double h=std::min(1.,t+.23);
                        spray(b,u,v-u,t,h,.002);
                        for(int s:{-1,1}){
                            double k=.32+.38*random();
                            V stem=(dir+side*(s*.8)+up*(.16+.63*random())).unit();
                            spray(b,u+(v-u)*k,stem*(.04+.49*size),t+(h-t)*k,h,.0012);
                        }
                    }
                }
                limbs.push_back(std::move(b));
            }
        }
    }
    static V nearest(V a,V b,V p){
        V d=b-a;
        return a+d*std::clamp((p-a).dot(d)/std::max(1e-10,d.dot(d)),0.,1.);
    }
    // Reaction is returned to the contacting body. Only a coarse bounding
    // sphere is tested for sleeping, untouched branches.
    // A short expanding wake transfers distributed drag to the foliage.
    // Drag is perpendicular to the blade and falls off with rotor distance.
    static V wash(V point,V axis,const Flyer& craft){
        V d=point-craft.p;
        double height=-d.z;
        if(height<0 || height>.90)return {};
        double radius=craft.spec.radius*1.18+.21*height;
        double fraction=1-d.flat().dot(d.flat())/(radius*radius);
        if(fraction<=0)return {};
        double speed=(craft.spec.tool?8.:4.)*fraction*(1-height/.90);
        V air=(d.flat()*(.28/radius)-up).unit();
        V normal=air-axis*air.dot(axis);
        return normal*(.5*1.20*speed*speed*.000041*normal.len());
    }
    V step(Mission& m){
        V starForce{};
        touches=0;
        struct Probe {V p;double r;int id;};
        Probe probes[15];
        int count=0;
        probes[count++]={m.star,.096,-1};
        for(auto& d:m.fleet)probes[count++]={d.p,d.spec.radius,d.id};
        V breeze=m.weather.air(m.time);
        for(auto& b:limbs){
            b.sway=(breeze*(.0025*b.root.z)-up*(.014*m.weather.wet*b.length));

            int neighbors[15],near=0;
            for(int i=0;i<count;i++){
                auto& probe=probes[i];
                if((probe.p-b.center).len()<b.bound+probe.r)neighbors[near++]=i;
            }
            int wake[13],blowing=0;
            for(const auto& d:m.fleet){
                V delta=d.p-b.center;
                if(delta.z>=-b.bound && delta.z<=.90+b.bound &&
                   delta.flat().len()<b.bound+d.spec.radius*1.18+.19)
                    wake[blowing++]=d.id;
            }
            // A loose cable can slide across wood. No branch IDs are retained.
            V cableLoad{};
            for(int i=0;i<StringLights::count;i++){
                auto& q=m.lights.p[i];
                double r=StringLights::bead(i);
                if((q-b.center).len()>b.bound+r)continue;
                for(auto& branch:b.wood){
                    V d=q-nearest(branch.a+b.sway+b.bend*branch.f0,branch.b+b.sway+b.bend*branch.f1,q);
                    double depth=r+branch.radius-d.len();
                    if(depth<=0)continue;
                    V correction=d.unit()*depth;
                    q+=correction;
                    auto& old=m.lights.old[i];
                    old+=correction;
                    V v=q-old;
                    old+=(v-d.unit()*v.dot(d.unit())).limit((.4-.24*m.weather.wet)*depth);
                    cableLoad+=correction*(-30*branch.f1);
                }
            }
            if(!near && !blowing && !b.awake && cableLoad.len()==0)continue;
            V force=cableLoad;
            auto transfer=[&](const Probe& obj,V reaction,double f){
                force+=reaction*(-f);
                if(obj.id<0)starForce+=reaction;
                else m.fleet[obj.id].velocity+=reaction*(dt/(obj.id==0?1.6:.26));
            };
            for(int j=0;j<near;++j){
                auto& obj=probes[neighbors[j]];
                for(auto& branch:b.wood){
                    V a=branch.a+b.sway+b.bend*branch.f0,c=branch.b+b.sway+b.bend*branch.f1;
                    V d=obj.p-nearest(a,c,obj.p);
                    double overlap=obj.r+branch.radius-d.len();
                    if(overlap>0)transfer(obj,d.unit()*(overlap*branch.radius*3900),branch.f1);
                }
            }
            bool moving=false;
            for(auto& n:b.needles){
                V base=n.base+b.sway+b.bend*n.fraction;
                V contact{};
                for(int j=0;j<blowing;j++){
                    V drag=wash(base+n.axis*.5,n.axis.unit(),m.fleet[wake[j]]);
                    contact+=drag;
                    force+=drag*n.fraction;
                }
                for(int j=0;j<near;++j){
                    auto& obj=probes[neighbors[j]];
                    V d=obj.p-nearest(base,base+n.axis+n.offset,obj.p);
                    double overlap=obj.r+.0007-d.len();
                    if(overlap>0){
                        ++touches;
                        V push=d.unit()*std::min(.002,overlap*.13);
                        contact+=push*(-1);
                        transfer(obj,push,n.fraction);
                    }
                }
                n.speed+=(contact*11500-n.offset*(1600-300*m.weather.wet)-n.speed*(41+15*m.weather.wet))*dt;
                n.offset=(n.offset+n.speed*dt).limit(n.axis.len()*.75);
                // The blade bends without stretching along its long axis.
                n.offset=(n.axis+n.offset).unit()*n.axis.len()-n.axis;
                moving|=n.offset.len()>.00008;
            }
            double compliance=.012+.039*b.length;
            b.speed+=((force.limit(4)*compliance-b.bend)*120-b.speed*8)*dt;
            b.bend=(b.bend+b.speed*dt).limit(.13);
            b.dirty|=b.awake;
            b.awake=moving || b.bend.len()>.0001 || b.speed.len()>.001;
            b.dirty|=b.awake;
        }
        return starForce.limit(7);
    }
};
}
