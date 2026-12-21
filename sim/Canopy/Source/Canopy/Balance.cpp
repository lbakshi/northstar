#include "Balance.h"

namespace {
struct FLinkMass {int Link; double Kg; FVector Rest;};
// SkyArm model.py neutral inertial centers in the X6 mesh frame, reflected Y,
// including the extra 6 mm adapter. Adapter mass estimated from its STL volume.
const FLinkMass Masses[]={
    {0,.080,{0,0,-.023}},
    {0,.050,{.00214,-.00015,-.0392}},
    {0,.065,{0,0,-.0801}},
    {1,.103,{.00838,.00013,-.18245}},
    {2,.104,{.12607,.00001,-.20841}},
    {3,.079,{.20151,.00984,-.21047}},
    {4,.087,{.24919,.00006,-.21060}},
    {5,.012,{.27742,-.00156,-.22895}}
};
constexpr double FrameKg=4.5, FrameInertia=.19, Gravity=9.81, Radius=.48;
const FVector Stations[]={{1,0,0},{.5,.866025404,0},{-.5,.866025404,0},
                           {-1,0,0},{-.5,-.866025404,0},{.5,-.866025404,0}};
}

void FCanopyBalance::Advance(const FTransform* Chain,double Heading,const FVector& Desired,
                             FVector& Pos,FVector& Vel,FQuat& Attitude){
    const FQuat Yaw=FRotator(0,Heading,0).Quaternion();
    double Total=FrameKg;
    FVector Centers[UE_ARRAY_COUNT(Masses)];
    static_assert(UE_ARRAY_COUNT(Masses)==UE_ARRAY_COUNT(Previous));
    Com=FVector::ZeroVector;
    for(int i=0;i<UE_ARRAY_COUNT(Masses);i++){
        const auto& L=Masses[i];
        Centers[i]=Chain[L.Link].TransformPosition(L.Rest*100.)*.01;
        Total+=L.Kg;
        Com+=Centers[i]*L.Kg;
    }
    Com/=Total;
    // Angular momentum of the moving masses about the combined COM. Using
    // relative velocities avoids treating a constant joint speed as a torque.
    FVector Internal=FVector::ZeroVector;
    double Ixx=FrameInertia+FrameKg*(Com.Y*Com.Y+Com.Z*Com.Z);
    double Iyy=FrameInertia+FrameKg*(Com.X*Com.X+Com.Z*Com.Z);
    double Ixy=-FrameKg*Com.X*Com.Y;
    for(int i=0;i<UE_ARRAY_COUNT(Masses);i++){
        const double M=Masses[i].Kg;
        FVector R=Centers[i]-Com;
        if(Ready) Internal+=FVector::CrossProduct(R,Centers[i]-Previous[i])*(M/Step);
        Previous[i]=Centers[i];
        Ixx+=M*(R.Y*R.Y+R.Z*R.Z);
        Iyy+=M*(R.X*R.X+R.Z*R.Z);
        Ixy-=M*R.X*R.Y;
    }
    auto Rates=[&](){
        const FVector H=Yaw.UnrotateVector(Momentum)-Internal;
        const double Det=Ixx*Iyy-Ixy*Ixy;
        return Yaw.RotateVector(FVector(Iyy*H.X-Ixy*H.Y,Ixx*H.Y-Ixy*H.X,0)/Det);
    };
    // Tilt is a horizontal rotation vector in world axes. Feedback operates
    // on the actual body rate, including counterrotation during arm acceleration.
    Rate=Rates();
    const FVector Acc=(Desired-Vel)*.01;
    const FVector Wanted=FVector(-Acc.Y,Acc.X,0).GetClampedToMaxSize(1.45)*.32;
    const FVector Control=Yaw.UnrotateVector(112.*(Wanted-Tilt)-17.*Rate);
    const double Collective=Total*(Gravity+FMath::Clamp(Acc.Z*5.,-5.,5.))/FMath::Max(.7,cos(Tilt.Size2D()));
    if(!Ready){
        Trim=Com;
        PrevWorldOffset=Yaw.RotateVector(Com);
    }
    // The controller's slow trim follows the measured mass distribution.
    // The plant below always sees the actual, instantaneous lever arms.
    Trim+=(Com-Trim)*(1.-exp(-Step/.22));
    FVector Demand(Ixx*Control.X+Ixy*Control.Y+Collective*Trim.Y,
                   Ixy*Control.X+Iyy*Control.Y-Collective*Trim.X,0);
    FVector Torque=FVector::ZeroVector;
    double Lift=0,Min=18,Max=0;
    for(int i=0;i<6;i++){
        FVector Hub=Radius*Stations[i];
        double Command=Collective/6.+(Hub.Y*Demand.X-Hub.X*Demand.Y)/(3.*Radius*Radius);
        Command=FMath::Clamp(Command,0.,18.);
        Thrust[i]=Ready?Thrust[i]+(Command-Thrust[i])*(1.-exp(-Step/.035)):Command;
        Torque+=FVector(Hub.Y-Com.Y,Com.X-Hub.X,0)*Thrust[i];
        Lift+=Thrust[i];
        Min=FMath::Min(Min,Thrust[i]);
        Max=FMath::Max(Max,Thrust[i]);
    }
    Momentum+=Yaw.RotateVector(Torque)*Step;
    Rate=Rates();
    Tilt+=Rate*Step;
    Attitude=FQuat::MakeFromRotationVector(Tilt)*Yaw;
    // Integrate total COM under thrust and gravity. Recover the deck origin
    // from the changing COM so a reach can move the camera and the grasp.
    Vel+=(Attitude.GetUpVector()*(Lift/Total)-Gravity*FVector::UpVector)*(100.*Step);
    FVector Offset=Attitude.RotateVector(Com);
    Pos+=Vel*Step+(PrevWorldOffset-Offset)*100.;
    PrevWorldOffset=Offset;
    Ready=true;
    Peak=FMath::Max(Peak,Degrees());
    PeakRate=FMath::Max(PeakRate,FMath::RadiansToDegrees(Rate.Size2D()));
    PeakSplit=FMath::Max(PeakSplit,Max-Min);
    PeakOffset=FMath::Max(PeakOffset,Com.Size2D()*1000.);
}
