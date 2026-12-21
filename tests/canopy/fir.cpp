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
    // Approach above the leader without any direct geometric contact.
    m.fleet[0].p=tree+up*2.35;
    double response=0;
    for(int i=0;i<40;i++){
        treeModel.step(m);
        assert(!treeModel.touches);
    }
    for(auto& limb:treeModel.limbs)for(auto& n:limb.needles){
        response=std::max(response,n.offset.len());
        assert(std::abs((n.offset+n.axis).len()-n.axis.len())<1e-7);
    }
    printf("peak wake deflection %.3f mm\n",response*1000);
    assert(response>.0001);
    m=Mission{};
    assert(m.grab(m.star));
    for(int i=0;i<3000;i++){
        m.flight({});
        m.ornament(treeModel.step(m));
        if(m.state==Mission::Carry)assert(m.approach(m.tip()));
        if(m.state==Mission::Aligned)assert(m.drop());
    }
    assert(m.state==Mission::Seated);
}
