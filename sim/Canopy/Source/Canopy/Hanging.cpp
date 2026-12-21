#include "ForestMode.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "UnrealClient.h"

namespace {
FVector Cm(ContactBench::V p){return {100*p.x,100*p.y,100*p.z};}
}

void AForestMode::HangingReset(){
    Contact=ContactBench::World{};
    Remainder=Flash=0;
    HangingRig();
}

// Return a visible target center, or a table coordinate for an off-center attempt.
int AForestMode::HangingRay(FVector2D Pixel,FVector& Point) const{
    auto* PC=GetWorld()->GetFirstPlayerController();
    FVector Eye,Ray;
    Point=FVector::ZeroVector;
    if(!PC->DeprojectScreenPositionToWorld(Pixel.X,Pixel.Y,Eye,Ray) || Ray.Z>=-.001)return -1;
    Point=Eye-Ray*(Eye.Z/Ray.Z);
    Point.Z=2.1;
    double Nearest=1e6;
    int Pick=-1;
    for(int i=0;i<Contact.count;i++){
        const auto& Ball=Contact.balls[i];
        FVector Delta=Cm(Ball.p)-Eye;
        double T=Delta.Dot(Ray);
        double Squared=FMath::Square(Ball.radius*100)-(Delta-Ray*T).SizeSquared();
        if(T<=0 || Squared<0 || T-FMath::Sqrt(Squared)>=Nearest)continue;
        Nearest=T-FMath::Sqrt(Squared);
        Point=Cm(Ball.p);
        Pick=i;
    }
    return Pick;
}

void AForestMode::HangingClick(FVector2D Pixel){
    int W,H;
    GetWorld()->GetFirstPlayerController()->GetViewportSize(W,H);
    float S=FMath::Min(W/1280.f,H/800.f);
    if(FBox2D({W-164*S,24*S},{W-24*S,76*S}).IsInside(Pixel)){HangingReset();return;}
    if(ViewButton(Pixel))return;
    if(SideCapture && FBox2D({24*S,24*S},{388*S,278*S}).IsInside(Pixel))return;
    using Model=ContactBench::World;
    if(Contact.state==Model::Hold){Contact.release();return;}
    if(Contact.state!=Model::Ready && Contact.state!=Model::Miss)return;
    FVector P;
    int Pick=HangingRay(Pixel,P);
    if(!Contact.aim({P.X*.01,P.Y*.01,P.Z*.01},Pick))Message(TEXT("Outside reach   /   Aim nearer"));
    else Flash=0;
}

void AForestMode::HangingRig(){
    auto P=Contact.tool;
    ContactBench::Angles Joint{};
    if(!ensure(ContactBench::solve(P,Joint)))return;
    // One fixed finger and one moving finger. Offset the wrist from the
    // midpoint of the equivalent pair of contact pads as the aperture changes.
    double Jaw=(P.gap-.019)/.063;
    double Offset=P.gap*.5-.010;
    double Pan=P.pan-FMath::Atan2(Offset,P.reach);
    double Aim[]={Joint.lift,Joint.elbow,Joint.wrist,UE_HALF_PI,Jaw};
    FTransform Chain[6];
    ArmChain(Chain,Aim,0);
    FQuat Q(FVector::UpVector,Pan);
    FTransform Body(Q,FVector(0,0,100*ContactBench::shoulder+9.26));
    for(int i=0;i<Links.Num();i++)RigParts[i]->SetWorldTransform(Chain[Links[i]]*Body);
    Hand=Cm(P.center());
    for(int i=0;i<Contact.count;i++){
        const auto& Ball=Contact.balls[i];
        double D=2*Ball.radius;
        double Bulge=1+.36*Ball.squeeze;
        Pods[i]->SetWorldTransform(FTransform(FQuat(FVector::UpVector,Ball.axis),Cm(Ball.p),
            FVector(D*Bulge,D*(1-Ball.squeeze),D*Bulge)));
    }
    Camera->GetCameraComponent()->SetFieldOfView(Overhead?57.f:FMath::Clamp(ArmFov,30.f,130.f));
    if(Overhead){
        FVector Eye(55,67,41);
        Camera->SetActorLocationAndRotation(Eye,(FVector(12,0,15)-Eye).Rotation());
    }else{
        FVector Eye=Hand-Cm(P.radial())*(ArmBack/100.)+FVector(0,0,ArmUp);
        Camera->SetActorLocationAndRotation(Eye,FRotator(ArmPitch,FMath::RadiansToDegrees(P.pan),0));
    }
}

void AForestMode::HangingTick(float DT){
    auto* PC=GetWorld()->GetFirstPlayerController();
    Flash=FMath::Max(0.f,Flash-DT);
    if(PC->WasInputKeyJustPressed(EKeys::R))HangingReset();
    float X,Y;
    if(PC->WasInputKeyJustPressed(EKeys::LeftMouseButton) && PC->GetMousePosition(X,Y))HangingClick({X,Y});
    Remainder+=DT;
    while(Remainder>=ContactBench::dt){
        Contact.step();
        Remainder-=ContactBench::dt;
    }
    HangingRig();
    if(BenchTest)CheckHanging(DT);
}

void AForestMode::CheckHanging(float DT){
    using Model=ContactBench::World;
    TestTime+=DT;
    Countdown-=DT;
    if(TestTime>36){
        UE_LOG(LogTemp,Error,TEXT("BenchTest timeout sample %d phase %d"),Score,Phase);
        FPlatformMisc::RequestExit(false);
        return;
    }
    if(Countdown>0 || TestTime<2 || Score>=Contact.count)return;
    auto* PC=GetWorld()->GetFirstPlayerController();
    auto Shot=[&](const TCHAR* Label){
        FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir()/FString::Printf(TEXT("Contact%s%d.png"),Label,Score),true,false);
    };
    auto& B=Contact.balls[Score];
    switch(Phase){
    case 0:{
        if(External || Overhead || SideCapture || SideView)return;
        Shot(TEXT("Wrist"));
        Phase=10;
        Countdown=.25;
        break;
    }
    case 10:{
        int W,H;
        PC->GetViewportSize(W,H);
        float S=FMath::Min(W/1280.f,H/800.f);
        HangingClick({W-284*S,50*S});
        if(Contact.state!=Model::Ready || External==WristLocked || bool(SideCapture)!=External)return;
        Phase=11;
        Countdown=.35;
        break;
    }
    case 11:
        Shot(TEXT("CameraCheck"));
        Phase=12;
        Countdown=.25;
        break;
    case 12:
        SetBenchViews(true,true);
        if(Overhead==WristLocked || SideCapture || SideView)return;
        SetBenchViews(false,false);
        if(Overhead || External || SideCapture || SideView)return;
        Shot(TEXT("Ready"));
        Phase=1;
        Countdown=.3;
        break;
    case 1:{
        FVector2D Pixel;
        int W,H;
        PC->GetViewportSize(W,H);
        if(!PC->ProjectWorldLocationToScreen(Cm(B.p),Pixel) || Pixel.X<0 || Pixel.X>=W || Pixel.Y<0 || Pixel.Y>=H)return;
        HangingClick(Pixel);
        if(Contact.selected==Score)Phase=2;
        break;
    }
    case 2:
        if(Contact.state==Model::Lift){
            Shot(TEXT("Grip"));
            Phase=3;
        }
        break;
    case 3:
        if(Contact.state!=Model::Hold && Contact.state!=Model::Miss)return;
        Shot(TEXT("Return"));
        Phase=4;
        Countdown=.45;
        break;
    case 4:
        UE_LOG(LogTemp,Display,TEXT("Contact sample %d peak %.3f height %.1f mm"),Score,Contact.peak,B.p.z*1000);
        if(Score==2 ? Contact.state!=Model::Miss : (Contact.state!=Model::Hold || B.p.z<.07))return;
        if(Contact.state==Model::Hold)HangingClick({600,400});
        Phase=5;
        Countdown=.85;
        break;
    case 5:
        if(B.p.z>.022 || B.squeeze>.01)return;
        HangingReset();
        if(++Score==Contact.count){
            UE_LOG(LogTemp,Display,TEXT("BenchTest PASS 4 lifts, releases and 1 slip"));
            FPlatformMisc::RequestExit(false);
        }
        Phase=1;
        Countdown=.25;
    }
}
