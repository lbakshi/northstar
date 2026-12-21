#pragma once
#include "CoreMinimal.h"

// SI internally. Canopy gives us the same local transforms used by the mesh.
// Roll and pitch evolve dynamically. Heading follows the game's yaw servo.
struct FCanopyBalance
{
    static constexpr double Step=.004;
    FVector Com{},Rate{},Tilt{},Momentum{},Trim{},PrevWorldOffset{};
    FVector Previous[8]{};
    double Thrust[6]{};
    bool Ready=false;
    double Peak=0,PeakRate=0,PeakSplit=0,PeakOffset=0;
    double Degrees() const {return FMath::RadiansToDegrees(Tilt.Size2D());}
    void Advance(const FTransform* Chain,double Heading,const FVector& Desired,
                 FVector& Pos,FVector& Vel,FQuat& Attitude);
};
