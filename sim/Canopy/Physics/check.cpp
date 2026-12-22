#include "../Source/Canopy/Yule/Optics.h"
#include <cstdio>
#include <cassert>
using namespace Yule;
extern "C" void* canopyStep(void*,const char*,RigFrame*);
int main(){
    RigFrame f;
    f.position={0,0,2};
    auto p=canopyStep(nullptr,"Physics/x6-v1.xml",&f);
    assert(p);
    double baseline=0,elbow=0;
    for(int j=0;j<4;j++){
        if(j==1)f.load={0,0,-1.55};
        if(j==2)f.command[1]=-.4;
        if(j==3)f.maxN=7;
        for(int i=0;i<(j==3?90:480);i++)canopyStep(p,nullptr,&f);
        V tool=f.tool-f.position;
        double sum=0;
        for(double n:f.rotorN)sum+=n;
        if(j==0){baseline=sum;elbow=f.torqueNm[2];}
        if(j==1){
            assert(std::abs(sum-baseline-1.55)<.03);
            assert(f.torqueNm[2]>elbow+.2);
        }
        if(j<3)assert((f.position-V{0,0,2}).len()<.01);
        if(j==3)assert(f.position.z<1.7);
        printf("pos %.3f %.3f %.3f tool %.3f %.3f %.3f thrust %.3f shoulder %.3f elbow %.3f\n",
          f.position.x,f.position.y,f.position.z,tool.x,tool.y,tool.z,sum,f.torqueNm[1],f.torqueNm[2]);
    }
    canopyStep(p,nullptr,nullptr);
    Mission scene;
    auto& rig=scene.rig;
    rig.position=scene.fleet[0].p;
    scene.solve=canopyStep;
    scene.plant=canopyStep(nullptr,"Physics/x6-v1.xml",&rig);
    for(int i=0;i<3;i++)assert(scene.launch());
    scene.select(0);
    auto step=[&](int count,Motion motion=Motion{}){
        for(int i=0;i<count;i++){
            scene.flight(motion);
            scene.ornament({});
        }
    };
    step(120);
    auto wrist=View::at(scene,1);
    V fixed=wrist.eye-rig.tool;
    rig.command[4]=.65;
    step(180);
    auto turned=View::at(scene,1);
    assert(std::abs((turned.eye-rig.tool).len()-fixed.len())<1e-5);
    assert((turned.right-wrist.right).len()>.3);
    assert((turned.ray(.5,.5,4./3)-turned.forward).len()<1e-6);
    rig.command[4]=0;
    step(180);
    auto target=scene.lights.p[88];
    scene.command(0,target+rig.position-rig.tool);
    step(900);
    printf("tool error %.4f\n",(rig.tool-target).len());
    assert(scene.grip(0));
    step(60);
    assert(std::abs(rig.torqueNm[5])>.1);
    assert(std::abs(RigFrame::gap(rig.angle[5])-.032)<.003);
    step(45,{{0,0,1}});
    printf("lift %.4f load %.4f\n",scene.lights.p[88].z,rig.load.len());
    assert(scene.lights.p[88].z>.04 && rig.load.len()>.001);
    assert(scene.drop(0));
    step(240);
    assert(scene.lights.p[88].z<.03 && rig.load.len()==0);
    canopyStep(scene.plant,nullptr,nullptr);
}
