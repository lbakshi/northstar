#pragma once
// Public SI interface. World X forward at zero yaw, Y right, Z up.
struct RigFrame {
    V position{},velocity{},tool{},toolVelocity{},load{},desired{},anchor{};
    V joint[7]{},hub[6]{},external{};
    double yaw=0,headingTarget=0,rotorN[6]{},torqueNm[6]{},angle[6]{};
    double command[6]={0,-1.25,1.5,-1.2,0,.55};
    double maxN=18,jawGap=0;
};
using RigStep=void*(*)(void*,const char*,RigFrame*);
