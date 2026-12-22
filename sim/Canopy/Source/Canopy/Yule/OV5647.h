#pragma once
#include <cmath>
#include <algorithm>
#include <cstdint>

// Northstar Pi 4 / OV5647, 640 x 480 YUV420, 241 frames on 2026-12-21.
// See Tools/measure_ov5647.py. Sensor-to-request excludes network and display.
// {"sensor": "ov5647", "size": [640, 480], "frames": 241, "sensor_to_request_ms": [18.0327, 19.592, 20.8853], "sensor_ms": [29.072, 29.074, 29.076], "delivery_ms": [26.4475, 29.0074, 31.7445], "fps": 34.395, "exposure_us": [15725.0, 15725.0, 15725.0], "analogue_gain": [2.0, 2.0, 2.0], "luma": [45.0, 77.0, 234.0], "stable_pixels": 17115, "yuv_rms": [4.176, 0.489, 0.516], "bands": [{"lo": 0, "hi": 64, "n": 3145, "rms": [3.855, 0.54, 0.631]}, {"lo": 64, "hi": 128, "n": 12246, "rms": [4.266, 0.478, 0.498]}, {"lo": 128, "hi": 192, "n": 267, "rms": [6.525, 0.409, 0.419]}, {"lo": 192, "hi": 256, "n": 1457, "rms": [0.0, 0.0, 0.0]}]}
namespace Yule::SensorV1 {
inline constexpr double deliveryMs[]={
    30.71,27.49,30.76,27.27,31.25,27.25,30.76,27.33,30.82,27.49,30.68,27.56,
    30.72,27.24,30.76,27.31,30.86,27.47,30.73,27.43,30.67,27.41,32.9,25.18,
    30.87,27.29,30.69,27.48,30.77,27.32,30.8,27.45,30.74,27.34,30.76,27.37,
    30.79,27.33,30.89,27.23,30.94,27.42,33.51,24.66,30.89,27.09,30.45,27.51,
    30.65,27.47,30.58,27.55,31.25,27.22,30.78,27.44,30.64,27.44,30.67,29.11,
    28.87,27.5,30.89,27.36,31.53,26.67,32.55,25.59,30.6,27.42,30.83,27.44,
    30.65,28.64,29.62,27.28,30.7,27.64,30.62,27.05,32.9,25.3,30.81,27.34,
    30.74,27.4,30.66,29.35,28.91,27.25,30.89,27.3,30.81,27.32,32.64,25.55,
    30.66,27.46,30.72,27.42,30.78,27.35,32.87,25.25,30.84,27.37,30.63,27.5,
    32.79,25.37,30.65,27.57,30.86,27.26,30.81,27.32,30.67,27.45,30.73,27.45,
    30.83,27.3,32.75,25.56,30.68,27.4,30.61,27.54,30.59,27.57,30.59,27.58,
    30.63,27.55,30.58,27.43,30.58,27.69,30.64,27.33,30.69,27.45,30.75,27.43,
    30.74,27.48,30.68,27.4,30.73,27.46,30.64,27.45,30.69,27.52,30.61,27.63,
    30.8,27.24,30.81,27.33,30.8,27.34,32.46,25.8,30.61,27.4,30.65,27.46,
    30.81,27.45,30.65,27.48,30.74,27.34,30.68,27.5,30.72,27.39,30.59,28.2,
    30.15,27.43,30.97,27.41,30.66,27.21,30.72,27.44,30.71,27.46,30.71,27.47,
    30.57,27.52,30.67,27.45,30.75,27.39,30.75,27.4,30.74,27.43,32.96,25.58,
    30.41,27.39,30.59,27.55,30.86,27.26,31.49,26.67,30.72,27.44,30.75,27.51,
    30.64,28.68,29.51,27.37,30.72,27.47,32.0,26.21,32.29,25.83,30.56,27.5,
    30.76,27.36,30.77,28.35,29.77,27.43,30.84,27.31,31.12,27.02,31.73,26.46,
};
constexpr double delay=.019592;
constexpr double exposure=.015725;
constexpr double hfov=.933751; // nominal 53.5 degrees, not measured
// Approximate the roughly three-pixel transition at a dark part edge on
// the white workbench. This is an estimate at 640x480, not a lens fit.
template<class Pixel> void soften(Pixel* image,Pixel* scratch,int w,int h){
    for(int pass=0;pass<2;pass++){
        const Pixel* src=pass?scratch:image;
        Pixel* dst=pass?image:scratch;
        int stride=pass?w:1;
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int i=y*w+x, pos=pass?y:x, limit=pass?h:w;
            if(pos<2 || pos>=limit-2){dst[i]=src[i];continue;}
            auto channel=[&](auto member){
                return (src[i-2*stride].*member+4*(src[i-stride].*member)+
                        6*(src[i].*member)+4*(src[i+stride].*member)+src[i+2*stride].*member+8)/16;
            };
            dst[i].R=channel(&Pixel::R);
            dst[i].G=channel(&Pixel::G);
            dst[i].B=channel(&Pixel::B);
            dst[i].A=255;
        }
    }
}
struct Noise {
    uint32_t seed=619177;
    double normal(){
        seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;
        return (double((seed&255)+((seed>>8)&255)+((seed>>16)&255)+(seed>>24))-510.)/147.8;
    }
    static unsigned char byte(double x){
        return static_cast<unsigned char>(std::clamp(x+.5,0.,255.));
    }
    // Apply processed YUV residuals in code space. The brightest bin was
    // saturated, so taper the measured mid-high variance towards clipping.
    template<class Pixel> void apply(Pixel* image,int w,int h){
        for(int y=0;y<h;y+=2)for(int x=0;x<w;x+=2){
            auto* block=image+y*w+x;
            const auto& p=*block;
            double luma=.257*p.R+.504*p.G+.098*p.B+16;
            double light=std::clamp((234.-luma)/42.,0.,1.);
            double u=normal()*(luma<64?.540:luma<128?.478:.409)*light;
            double v=normal()*(luma<64?.631:luma<128?.498:.419)*light;
            for(int j=0;j<4;j++){
                auto& pixel=block[(j/2)*w+j%2];
                double dy=normal()*(luma<64?3.855:luma<128?4.266:6.525)*light*1.164;
                pixel.R=byte(pixel.R+dy+1.596*v);
                pixel.G=byte(pixel.G+dy-.392*u-.813*v);
                pixel.B=byte(pixel.B+dy+2.017*u);
                pixel.A=255;
            }
        }
    }
};
}
