#include "../../sim/Canopy/Source/Canopy/Yule/Fir.h"
#include <cstdio>
#include <cassert>
using namespace Yule;
int main(){
    Fir treeModel;
    Mission m;
    size_t total=0;
    for(auto& b:treeModel.limbs)total+=b.needles.size();
    auto& b=treeModel.limbs.front();
    auto& needle=b.needles.back();
    m.fleet[0].p=needle.base+up*.095;
    int contacts=0;
    for(int i=0;i<24;i++){treeModel.step(m);contacts+=treeModel.touches;}
    printf("%zu boughs %zu needles, contacts %d, needle %.3f mm, branch %.3f mm\n",
        treeModel.limbs.size(),total,contacts,needle.offset.len()*1000,b.bend.len()*1000);
    assert(contacts && needle.offset.len()>.0001 && b.bend.len()>.0001);
    m.fleet[0].p={0,0,2};
    for(int i=0;i<480;i++)treeModel.step(m);
    assert(b.bend.len()<.001 && needle.offset.len()<.001);
    assert(m.grab(m.star));
    for(int i=0;i<3000;i++){
        m.flight({});
        m.ornament(treeModel.step(m));
        if(m.state==Mission::Carry)assert(m.approach(m.tip()));
        if(m.state==Mission::Aligned)assert(m.drop());
    }
    assert(m.state==Mission::Seated);
}
