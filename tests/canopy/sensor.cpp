#include "../../sim/Canopy/Source/Canopy/Yule/OV5647.h"
#include <cassert>
#include <cstdio>
using namespace Yule::SensorV1;
int main(){
    double ms=0;
    for(double x:deliveryMs){
        assert(x>24 && x<34);
        ms+=x;
    }
    assert(std::abs(240000/ms-34.395)<.02);
    struct Pixel{unsigned char R=77,G=77,B=77,A=0;};
    static Pixel sample[640*480];
    Pixel edge[80],scratch[80];
    for(int i=0;i<80;i++)edge[i].R=i%10<5?0:255;
    soften(edge,scratch,10,8);
    assert(edge[33].R==16 && edge[34].R==80 && edge[35].R==175 && edge[36].R==239);
    Noise grain;
    grain.apply(sample,640,480);
    double sum=0,squares=0;
    for(auto p:sample){
        double y=.257*p.R+.504*p.G+.098*p.B-.859*77;
        sum+=y;
        squares+=y*y;
        assert(p.A==255);
    }
    double rms=std::sqrt(squares/(640*480));
    assert(std::abs(sum/(640*480))<.05 && std::abs(rms-4.266)<.1);
    std::printf("Replay %.3f fps, midtone Y RMS %.3f\n",240000/ms,rms);
}
