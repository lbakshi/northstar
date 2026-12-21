// Deterministic sensitivity check. Perturb the controller's world-space
// target after projection, leaving the physical samples in their places.
#include "../../sim/Canopy/Source/Canopy/ContactBench.h"
#include <cstdio>
#include <initializer_list>

int main(){
    using namespace ContactBench;
    for(int mm:{0,5,10,15,20}){
        int held=0,trials=0,rejected=0,wrong=0;
        // Exclude the slick sample which slips even at zero offset.
        for(int i:{0,1,3,4})for(int k=0;k<(mm?16:1);++k){
            World scene;
            auto point=scene.balls[i].p;
            double angle=k*3.141592653589793/8.;
            point.x+=.001*mm*std::cos(angle);
            point.y+=.001*mm*std::sin(angle);
            ++trials;
            if(!scene.aim(point,i)){++rejected;continue;}
            for(int t=0;t<5000;++t)scene.step();
            if(scene.state==World::Hold){
                if(scene.balls[i].p.z>.07)++held;
                else ++wrong;
            }
        }
        std::printf("%d mm: %d/%d held, %d rejected, %d false holds\n",mm,held,trials,rejected,wrong);
    }
}
