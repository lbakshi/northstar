#include "../../sim/Canopy/Source/Canopy/Yule/Flight.h"
#include <cassert>
#include <cstdio>
using namespace Yule;
int main(){
    StringLights s;
    double total=0;
    for(int i=0;i<s.count;i++)total+=s.massKg(i);
    assert(std::abs(total-.158484)<1e-9);
    double lambda=0;
    s.p[1]=s.p[0]+up*.03;
    s.stretch(0,lambda);
    assert(lambda==0);
    s.p[1]=s.p[0]+up*.045;
    s.stretch(0,lambda);
    double strain=(s.p[1]-s.p[0]).len()/s.spacing-1;
    assert(std::abs(lambda/(s.h*s.h)-strain*s.axialN)<1e-8);
    // Suspend a free strand in a tall test volume, with a stronger clamp.
    V top={0,0,7};
    s.pinchN=3;
    s.heldIndex=0;
    for(int i=0;i<s.count;i++)s.p[i]=s.old[i]=top-up*(i*s.spacing);
    for(int k=0;k<1200;k++)s.step(bucket,top,{});
    printf("weight %.4f N, reaction %.4f N, top %.4f N, bottom %.4f N\n",
        total*gravity,-s.toolLoadN.z,s.tensionN[0],s.tensionN[s.count-2]);
    assert(s.heldIndex==0);
    assert(std::abs(-s.toolLoadN.z-total*gravity)<.05);
    assert(std::abs(s.tensionN[0]-(total-s.massKg(0))*gravity)<.05);
    assert(s.tensionN[s.count-2]<.01);
    s.pinchN=.4;
    for(int k=0;k<100;k++)s.step(bucket,top,{});
    assert(s.heldIndex<0);
}
