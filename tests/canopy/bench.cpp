#include "../../sim/Canopy/Source/Canopy/BenchPolicy.h"
#include <cassert>
#include <initializer_list>

int main(){
    using P=FBenchPolicy;
    for(double dt:{.004,1./60,.05}){
        for(double pan:{-.58,0.,.58}){
            P arm;
            assert(!arm.Pick(35,0) && !arm.Pick(20,0) && !arm.Pick(30,1));
            assert(arm.Pick(30,pan));
            for(int i=0;i<5/dt;++i){
                auto prior=arm.State;
                assert(!arm.Pick(26,0));
                arm.Advance(dt);
                assert(arm.State==prior || arm.State==prior+1);
                auto t=arm.Tool;
                assert(t.Height>=3.5 && t.Height<=17);
                if(arm.State==P::Close)assert(t.Height==3.5 && t.Pan==pan && t.Radius==30);
                if(arm.State>=P::Lift)assert(t.Jaw==.20);
                if(arm.State==P::Retract)assert(t.Height>=14);
            }
            assert(arm.State==P::Hold && arm.Tool.Radius==18 && arm.Tool.Pan==0);
        }
    }
}
