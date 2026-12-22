#pragma once
// Public SI interface. World X forward at zero yaw, Y right, Z up.
struct Axes {
    V x{1,0,0},y{0,1,0},z{0,0,1};
    V rotate(V a) const {return x*a.x+y*a.y+z*a.z;}
};
struct RigFrame {
    Axes deck,link[7];
    V position{},velocity{},tool{},toolVelocity{},load{},desired{},anchor{};
    V joint[7]{},hub[6]{},external{};
    double yaw=0,headingTarget=0,rotorN[6]{},torqueNm[6]{},angle[6]{};
    double command[6]={0,-1.25,1.5,-1.2,0,.55};
    // Neutral inner faces are +/-7.9 mm. Approximate the moving pad arc.
    static constexpr double neutralGap=.0158, lever=.075;
    static double gap(double q){return neutralGap+lever*q;}
    double maxN=18,jawGap=0;
};
using RigStep=void*(*)(void*,const char*,RigFrame*);
