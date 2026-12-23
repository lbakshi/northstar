#include "../../sim/Canopy/Source/Canopy/Yule/FlightRisk.h"
#include <cassert>
using namespace Yule;
int main(){
    Mission m;
    for(int i=0;i<4;++i)m.launch();
    FlightRisk r;
    r.sample(m);
    assert(!r.contacts && !r.exposure && r.firstMajor<0);
    auto& a=m.fleet[1];
    a.p=m.fleet[0].p+V{.3,0,0};
    r.sample(m);
    assert(r.exposure==dt && !r.contacts);
    a.p=m.fleet[0].p+V{.235,0,0};
    a.velocity={-1.2,0,0};
    m.time=2;
    r.sample(m);
    r.sample(m);
    assert(r.firstMajor==2 && r.contacts==1 && r.other==1 && r.aircraft==0);
    a.p={0,0,1};
    r.sample(m);
    a.p.z=.066;
    a.velocity={0,0,-.3};
    r.sample(m);
    assert(r.contacts==2 && r.firstMajor==2);
    FlightRisk soft;
    soft.sample(m);
    assert(soft.contacts==1 && soft.firstMajor<0);
}
