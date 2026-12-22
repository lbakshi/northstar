#include "../../sim/Canopy/Source/Canopy/Yule/Optics.h"
#include <cassert>
#include <cstdio>
using namespace Yule;
static Fir fir;
void advance(Mission& m,int ticks, Motion input={}){
    for(int i=0;i<ticks;i++){
        m.flight(input);
        m.ornament(fir.step(m));
        assert(std::isfinite(m.star.len()));
    }
}
// Projection belongs only to the test pilot. The application receives pixels.
bool aim(Mission& m,int feed,V world){
    auto view=View::at(m,feed);
    V d=world-view.eye;
    double denom=2*d.dot(view.forward)*std::tan(view.fov*.5);
    assert(denom>0);
    return point(m,fir,view,.5+d.dot(view.right)/denom,.5-d.dot(view.vertical)*1.6/denom,1.6);
}
int main(){
    Mission m;
    assert(!m.grip(0));
    for(int id=1;id<=3;id++){
        assert(m.launch() && m.active==id && !m.grip(id));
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
    auto initial=m.fleet[0].p;
    assert(aim(m,2,m.tip()));
    assert(m.fleet[1].moving && !m.fleet[0].moving && !m.fleet[2].moving);
    advance(m,50);
    assert((initial-m.fleet[0].p).len()<1e-6);
    assert(m.select(1));
    advance(m,1,{{0,0,-1}});
    assert(!m.fleet[1].moving);
    assert(m.select(0) && aim(m,0,m.star));
    advance(m,560);
    assert(!m.held && !m.fleet[0].moving);
    assert(m.grip(0));
    auto ground=m.fleet[0].p;
    advance(m,180);
    assert((m.fleet[0].p-ground).len()<.001);
    advance(m,201,{{0,0,1}});
    advance(m,120);
    assert(m.held && m.state==Mission::Carry);
    auto miss=m;
    assert(aim(m,0,m.tip()));
    advance(m,550);
    printf("error %.2f mm\n",(m.mouth()-m.tip()).flat().len()*1000);
    assert(m.held && m.drop(0));
    advance(m,480);
    printf("phase %d, load %.2f mm, settled %.2f s\n",int(m.state),-m.tipOffset.z*1000,m.stable);
    assert(m.state==Mission::Seated && m.tipOffset.z<0);
    assert(miss.command(0,miss.tip()+V{0,.09,.565}));
    advance(miss,550);
    assert(miss.drop(0));
    advance(miss,480);
    assert(!miss.threaded && miss.state!=Mission::Seated);

    Mission floor;
    floor.lights.layOut();
    advance(floor,120);
    auto& strand=floor.lights;
    for(int i=1;i<StringLights::count;i++){
        assert(strand.p[i].y>strand.p[i-1].y);
        assert(strand.p[i].z>=StringLights::bead(i)-1e-6);
    }
    floor.fleet[0].pitch=-.6;
    assert(aim(floor,0,strand.p[88]));
    advance(floor,600);
    assert(!floor.grip(1) && floor.grip(0));
    int index=strand.heldIndex;
    assert(index==88 && !floor.held);
    advance(floor,105,{{0,0,1}});
    advance(floor,180);
    assert((strand.p[index]-floor.gripPoint()).len()<1e-6);
    assert(strand.p[index-4].z>.55 && strand.p[index+4].z>.55);
    assert(!floor.drop(1) && floor.drop(0));
    advance(floor,450);
    assert(strand.heldIndex==-1 && strand.p[index].z<.15);
    puts("Floor strand pickup, lift and release passed");
}
