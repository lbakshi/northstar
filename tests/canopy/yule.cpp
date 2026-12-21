#include "../../sim/Canopy/Source/Canopy/Yule/Flight.h"
#include <cassert>
#include <cstdio>
using namespace Yule;
void advance(Mission& m,int ticks, Motion input={}){
    for(int i=0;i<ticks;i++){
        m.flight(input);
        m.ornament({});
        assert(std::isfinite(m.star.len()));
    }
}
int main(){
    Mission m;
    for(int id=1;id<=3;id++){
        assert(m.launch() && m.active==id && !m.grab(m.star));
        auto initial=m.fleet[id].p;
        advance(m,90,{{0,0,1}});
        assert(m.fleet[id].p.z>initial.z+.2);
        advance(m,100);
    }
    for(int i=0;i<StringLights::count;i++){
        auto p=m.lights.p[i];
        if(StringLights::clipped(i))assert((p-StringLights::clip(i)).len()<1e-9);
        assert(p.z>.011 && (p-bucket).flat().len()<.26);
        if(i)assert((p-m.lights.p[i-1]).len()<StringLights::spacing*1.14);
    }
    assert(m.lights.p[StringLights::count-1].z<.15);
    assert(m.select(0) && m.grab(m.star));
    advance(m,1100);
    assert(m.held && m.state==Mission::Carry);
    auto miss=m;
    assert(m.approach(m.tip()));
    advance(m,1400);
    assert(m.state==Mission::Aligned && m.drop());
    advance(m,480);
    printf("phase %d, load %.2f mm, settled %.2f s\n",int(m.state),-m.tipOffset.z*1000,m.stable);
    assert(m.state==Mission::Seated && m.tipOffset.z<0);
    assert(miss.approach(miss.tip()+V{0,.09,0}));
    advance(miss,1400);
    assert(miss.drop());
    advance(miss,480);
    assert(!miss.threaded && miss.state!=Mission::Seated);
}
