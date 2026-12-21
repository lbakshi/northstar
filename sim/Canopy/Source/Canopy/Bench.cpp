#include "ForestMode.h"
#include "Engine/World.h"
#include "Components/StaticMeshComponent.h"
#include "UnrealClient.h"

void AForestMode::BenchReset(){
    Policy=FBenchPolicy{};
    Candidate=INDEX_NONE;
    Flash=0;
    for(int i=0;i<Pods.Num();++i)Pods[i]->SetWorldLocation(Pins[i]);
    BenchRig();
}

void AForestMode::BenchClick(FVector2D Pixel){
    auto* PC=GetWorld()->GetFirstPlayerController();
    int W,H;
    PC->GetViewportSize(W,H);
    float S=FMath::Min(W/1280.f,H/800.f);
    if(FBox2D({W-164*S,24*S},{W-24*S,76*S}).IsInside(Pixel)){
        BenchReset();
        return;
    }
    if(Policy.State!=FBenchPolicy::Ready)return;
    FVector Origin,Ray;
    if(!PC->DeprojectScreenPositionToWorld(Pixel.X,Pixel.Y,Origin,Ray))return;
    for(int i=0;i<Pins.Num();++i){
        FVector P=Pins[i];
        double Along=(P-Origin).Dot(Ray);
        if(Along<=0 || FVector::Dist(Origin+Ray*Along,P)>1.7)continue;
        if(Policy.Pick(P.Size2D(),FMath::Atan2(P.Y,P.X))){
            Candidate=i;
            Flash=0;
            return;
        }
    }
    Message(TEXT("No target  /  Click an orange ball"));
}

void AForestMode::BenchRig(){
    // Flip the hanging mesh upright. Solve in its original X/Z plane
    // with fixed tool pitch and a horizontal jaw opening.
    const auto& P=Policy.Tool;
    constexpr double Pitch=.65;
    const double X=P.Radius-14.51*cos(Pitch);
    const double Z=10-P.Height-14.51*sin(Pitch);
    const double L=FMath::Sqrt(2.8*2.8+11.257*11.257);
    const double R=FMath::Sqrt(13.49*13.49+.52*.52);
    double Bend=FMath::Acos(FMath::Clamp((X*X+Z*Z-L*L-R*R)/(2*L*R),-1.,1.));
    double Lift=FMath::Atan2(Z,X)-FMath::Atan2(R*sin(Bend),L+R*cos(Bend));
    double A=Lift+FMath::Atan2(11.257,2.8);
    double B=Lift+Bend+FMath::Atan2(.52,13.49)-A;
    double Aim[]={A,B,Pitch-A-B,UE_HALF_PI,P.Jaw};
    FTransform Chain[6];
    ArmChain(Chain,Aim,0);
    FQuat Q=FQuat(FVector::UpVector,P.Pan)*FQuat(FVector::ForwardVector,UE_PI);
    FTransform Body(Q,FVector(0,0,10)-Q.RotateVector({0,0,-9.26}));
    for(int i=0;i<Links.Num();++i)RigParts[i]->SetWorldTransform(Chain[Links[i]]*Body);
    Hand=Body.TransformPosition(Chain[4].TransformPosition({30.8,0,-21.1}));
    if(Policy.State>=FBenchPolicy::Lift){
        if(Policy.State==FBenchPolicy::Lift && Policy.Elapsed==0 && FVector::Dist(Hand,Pins[Candidate])>.5){
            BenchReset();
            Message(TEXT("Miss  /  Try again"));
            return;
        }
        Pods[Candidate]->SetWorldLocation(Hand);
    }
}

void AForestMode::BenchTick(float DT){
    auto* PC=GetWorld()->GetFirstPlayerController();
    Flash=FMath::Max(0.f,Flash-DT);
    if(PC->WasInputKeyJustPressed(EKeys::R))BenchReset();
    float X,Y;
    if(PC->WasInputKeyJustPressed(EKeys::LeftMouseButton) && PC->GetMousePosition(X,Y))BenchClick({X,Y});
    Policy.Advance(DT);
    BenchRig();
    if(BenchTest)CheckBench(DT);
}

void AForestMode::CheckBench(float DT){
    TestTime+=DT;
    Countdown-=DT;
    if(TestTime>22){
        UE_LOG(LogTemp,Error,TEXT("BenchTest timeout"));
        FPlatformMisc::RequestExit(false);
        return;
    }
    if(Countdown>0)return;
    auto* PC=GetWorld()->GetFirstPlayerController();
    auto Click=[&](int I){
        FVector2D Pixel;
        if(PC->ProjectWorldLocationToScreen(Pins[I],Pixel))BenchClick(Pixel);
    };
    if(Phase==0 && TestTime>2){
        FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir()/TEXT("BenchReady.png"),true,false);
        BenchClick({10,10});
        if(Candidate!=INDEX_NONE || Flash<=0)return;
        Flash=0;
        Phase=1;
        Countdown=.5;
    }else if(Phase==1){
        Click(Score);
        Click((Score+1)%3);
        if(Candidate==Score)Phase=2;
    }else if(Phase==2 && Policy.State==FBenchPolicy::Hold){
        FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir()/FString::Printf(TEXT("BenchHold%d.png"),Score),true,false);
        Phase=3;
        Countdown=.6;
    }else if(Phase==3){
        if(Candidate!=Score || !Hand.Equals({18,0,17},.5) || !Pods[Score]->GetComponentLocation().Equals(Hand,.01))return;
        int W,H;
        PC->GetViewportSize(W,H);
        float S=FMath::Min(W/1280.f,H/800.f);
        BenchClick({W-90*S,50*S});
        if(Candidate!=INDEX_NONE || !Pods[Score]->GetComponentLocation().Equals(Pins[Score],.01))return;
        if(++Score==3){
            UE_LOG(LogTemp,Display,TEXT("BenchTest PASS 3 holds and resets"));
            Phase=4;
            FPlatformMisc::RequestExit(false);
        }else Phase=1;
    }
}
