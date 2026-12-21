#include "../../sim/Canopy/Source/Canopy/ContactBench.h"
#include <cassert>
#include <cstdio>
using namespace ContactBench;

static void run(World& w,int steps){
    while(steps--){
        w.step();
        Angles q{};
        assert(solve(w.tool,q));
        for(const auto& b:w.balls)assert(std::isfinite(b.p.length()) && b.p.z>=b.radius);
    }
}

int main(){
    for(int i=0;i<World::count;i++){
        World w;
        Ball& b=w.balls[i];
        assert(!w.aim({.40,0,.021},-1));
        assert(w.aim(b.p,i));
        assert(!w.aim(w.balls[0].p,0));
        run(w,6000);
        printf("%s  compression %.1f%%  z %.1f mm\n",b.mat.name,100*w.peak,1000*b.p.z);
        assert(w.tool.reach==.11 && w.tool.pan==0);
        if(b.mat.friction<.1){
            assert(w.state==World::Miss && b.p.z==b.radius);
            continue;
        }
        assert(w.state==World::Hold && b.p.z>.07 && w.force>0);
        if(b.mat.stiffness<200)assert(w.peak>.3 && w.tool.gap<.03);
        else assert(w.peak<.06 && w.tool.gap>.038);
        w.release();
        run(w,1500);
        assert(b.p.z==b.radius && w.state==World::Ready && b.squeeze<.001);
    }
    World w;
    assert(w.aim({.21,0,.021},-1));
    run(w,5000);
    assert(w.state==World::Miss);
    // Change friction alone, holding geometry and mass constant.
    World grip;
    grip.balls[2].mat.friction=.9;
    assert(grip.aim(grip.balls[2].p,2));
    run(grip,5000);
    assert(grip.state==World::Hold);
    World hit;
    hit.balls[0].p={.20,0,.021};
    hit.balls[0].v={1,0,0};
    run(hit,50);
    assert(hit.balls[1].p.x>.265);
    // Offset approach makes unilateral contact with a neighbor.
    World brush;
    V initial=brush.balls[1].p;
    assert(brush.aim({.255,.035,.021},-1));
    run(brush,2000);
    assert((brush.balls[1].p-initial).length()>.001);
}
