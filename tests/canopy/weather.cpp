#include "../../sim/Canopy/Source/Canopy/Yule/Optics.h"
#include <cassert>
#include <cstdio>
using namespace Yule;
int main(){
    Fir fir;
    for(auto c:climates){
        Mission m;
        m.weather=c;
        for(int i=0;i<3;i++)assert(m.launch());
        for(int t=0;t<48;t++){
            m.flight({});
            m.ornament(fir.step(m));
            assert(std::isfinite(m.star.len()));
            for(auto p:m.lights.p)assert(std::isfinite(p.len()));
        }
        printf("%s sway %.5f\n",c.name,fir.limbs.back().sway.len());
        if(c.wet>0)assert(fir.limbs.back().sway.z<0);
    }
    Mission m;
    m.launch();
    auto& scout=m.fleet[1];
    const auto& limb=grove[1];
    scout.p=(limb.a+limb.b)*.5+up*.025;
    m.flight({});
    assert(limb.separation(scout.p).len()>=limb.radius+scout.spec.radius-1e-6);
}
