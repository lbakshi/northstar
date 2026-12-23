#pragma once
#include "Flight.h"

namespace Yule {
// Screening estimates, independent of controller and visual task judgment.
// Swept spheres use closing speed BEFORE the solver cancels an impact.
struct FlightRisk {
    double exposure=0, peak=0, closest=1e6, firstMajor=-1;
    int contacts=0, aircraft=-1, other=-1;
    bool touching=false;

    void sample(const Mission& m){
        bool near=false, hit=false;
        auto observe=[&](int id,int obstacle,double gap,double closing){
            closest=std::min(closest,gap);
            near |= gap<=.10;
            if(gap>std::max(0.,closing)*dt)return;
            hit=true;
            peak=std::max(peak,closing);
            if(firstMajor<0 && closing>=1.0){
                firstMajor=m.time;
                aircraft=id;
                other=obstacle;
            }
        };
        for(auto& a:m.fleet){
            auto sphere=[&](V p,double radius){
                auto test=[&](int id,V delta,double r,V velocity){
                    observe(a.id,id,delta.len()-r-radius,-delta.unit().dot(velocity));
                };
                observe(a.id,-1,p.z-radius,-a.velocity.z);
                for(auto& log:grove)test(-2,log.separation(p),log.radius,a.velocity);
                V trunk=tree+up*std::clamp(p.z,0.,Mission::stem);
                test(-3,p-trunk,.037,a.velocity);
                for(auto& b:m.fleet)if(b.id>a.id)
                    test(b.id,p-b.p,b.spec.radius,a.velocity-b.velocity);
            };
            sphere(a.p,a.id?a.spec.radius:.164);
            if(!a.id && m.plant)for(auto hub:m.rig.hub)sphere(hub,.15);
            if(!a.id && m.plant && m.rig.deck.z.z<.5 && firstMajor<0){
                firstMajor=m.time;
                aircraft=a.id;
                other=-4;
            }
        }
        if(near)exposure+=dt;
        if(hit && !touching)++contacts;
        touching=hit;
    }
};
}
