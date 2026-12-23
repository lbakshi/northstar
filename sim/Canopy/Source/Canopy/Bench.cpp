#include "ForestMode.h"
#include "B0033.h"
#include "Engine/World.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/StaticMeshComponent.h"
#include "UnrealClient.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/TextureRenderTarget2D.h"

void AForestMode::SetBenchViews(bool Enabled,bool Wide){
    External=Enabled && !WristLocked;
    Overhead=External && Wide;
    if(External && !Overhead){
        if(!SideCapture)CreateSideView();
    }else if(SideCapture){
        SideCapture->DestroyComponent();
        SideCapture=nullptr;
        SideView=nullptr;
    }
}

bool AForestMode::ViewButton(FVector2D Pixel){
    int W,H;
    GetWorld()->GetFirstPlayerController()->GetViewportSize(W,H);
    float S=FMath::Min(W/1280.f,H/800.f);
    if(!FBox2D({W-393*S,24*S},{W-176*S,76*S}).IsInside(Pixel))return false;
    SetBenchViews(!External,false);
    return true;
}

void AForestMode::CreateSideView(){
    SideView=NewObject<UTextureRenderTarget2D>(this);
    SideView->InitCustomFormat(720,500,PF_B8G8R8A8,false);
    auto* Capture=NewObject<USceneCaptureComponent2D>(this);
    SideCapture=Capture;
    Capture->TextureTarget=SideView;
    Capture->CaptureSource=SCS_FinalColorLDR;
    Capture->FOVAngle=43;
    Capture->bCaptureEveryFrame=true;
    Capture->ShowFlags.SetMotionBlur(false);
    FVector Eye=Hanging?FVector(30,82,32):FVector(37,74,43);
    Capture->SetWorldLocationAndRotation(Eye,(FVector(14,0,Hanging?17:12)-Eye).Rotation());
    Capture->RegisterComponent();
}

void AForestMode::BenchReset(){
    Policy=FBenchPolicy{};
    // Lift the folded pose slightly to frame the stands with the narrower lens.
    if(Arducam)Policy.Start=Policy.Tool=Policy.Home={12,17.5,0,-.15};
    Candidate=INDEX_NONE;
    Flash=0;
    for(int i=0;i<Pods.Num();++i)Pods[i]->SetWorldLocation(Pins[i]);
    BenchRig();
}

void AForestMode::BenchClick(FVector2D Pixel){
    if(ViewButton(Pixel))return;
    auto* PC=GetWorld()->GetFirstPlayerController();
    int W,H;
    PC->GetViewportSize(W,H);
    float S=FMath::Min(W/1280.f,H/800.f);
    if(FBox2D({W-164*S,24*S},{W-24*S,76*S}).IsInside(Pixel)){
        BenchReset();
        return;
    }
    if(Policy.State!=FBenchPolicy::Ready)return;
    int I=BenchTarget(Pixel);
    if(I!=INDEX_NONE){
        FVector P=Pins[I];
        if(Policy.Pick(P.Size2D(),FMath::Atan2(P.Y,P.X))){
            Candidate=I;
            Flash=0;
            return;
        }
    }
    Message(TEXT("No target  /  Click an orange ball"));
}

int AForestMode::BenchTarget(FVector2D Pixel) const{
    FVector Origin,Ray;
    auto* PC=GetWorld()->GetFirstPlayerController();
    if(!PC->DeprojectScreenPositionToWorld(Pixel.X,Pixel.Y,Origin,Ray))return INDEX_NONE;
    if(SideCapture){
        int W,H;
        PC->GetViewportSize(W,H);
        float S=FMath::Min(W/1280.f,H/800.f);
        float Top=Arducam?H-348*S:24*S;
        if(FBox2D({24*S,Top},{388*S,Top+254*S}).IsInside(Pixel))return INDEX_NONE;
    }
    for(int i=0;i<Pins.Num();++i){
        double Along=(Pins[i]-Origin).Dot(Ray);
        if(Along>0 && FVector::Dist(Origin+Ray*Along,Pins[i])<=1.7)return i;
    }
    return INDEX_NONE;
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
    double Aim[]={A,B,Pitch-A-B,Arducam?B0033::Roll:UE_HALF_PI,P.Jaw};
    FTransform Chain[6];
    ArmChain(Chain,Aim,0);
    FQuat Q=FQuat(FVector::UpVector,P.Pan)*FQuat(FVector::ForwardVector,UE_PI);
    FTransform Body(Q,FVector(0,0,10)-Q.RotateVector({0,0,-9.26}));
    for(int i=0;i<Links.Num();++i)RigParts[i]->SetWorldTransform(Chain[Links[i]]*Body);
    Hand=Body.TransformPosition(Chain[4].TransformPosition({30.8,0,-21.1}));
    const float Fov=Arducam?B0033::HorizontalFov:FMath::Clamp(ArmFov,30.f,130.f);
    Camera->GetCameraComponent()->SetFieldOfView(Overhead?61.f:Fov);
    if(Overhead){
        FVector Eye(66,55,59);
        Camera->SetActorLocationAndRotation(Eye,(FVector(17,0,9)-Eye).Rotation());
    }else if(Arducam){
        const FTransform Wrist=Chain[4]*Body;
        Camera->SetActorLocationAndRotation(Wrist.TransformPosition(B0033::Eye),
            Wrist.TransformVectorNoScale(B0033::Forward).Rotation());
    }else{
        FVector Eye=Hand+FQuat(FVector::UpVector,P.Pan).RotateVector({-ArmBack,0,ArmUp});
        Camera->SetActorLocationAndRotation(Eye,FRotator(ArmPitch,FMath::RadiansToDegrees(P.Pan),0));
    }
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
        int W,H;
        PC->GetViewportSize(W,H);
        if(PC->ProjectWorldLocationToScreen(Pins[I],Pixel) && Pixel.X>0 && Pixel.X<W && Pixel.Y>0 && Pixel.Y<H)BenchClick(Pixel);
    };
    auto Folded=[&](){
        return Policy.State==FBenchPolicy::Ready && Hand.Equals({12,0,Policy.Home.Height},.1)
            && FMath::IsNearlyEqual(Joints[4],-.15);
    };
    if(Phase==0 && TestTime>2){
        if(!Folded())return;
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
    }else if(Phase==2 && Policy.State==FBenchPolicy::Close && Policy.Elapsed==0){
        FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir()/FString::Printf(TEXT("BenchClose%d.png"),Score),true,false);
    }else if(Phase==2 && Policy.State==FBenchPolicy::Hold){
        FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir()/FString::Printf(TEXT("BenchHold%d.png"),Score),true,false);
        Phase=3;
        Countdown=.6;
    }else if(Phase==3){
        if(Candidate!=Score || !Hand.Equals({12,0,Policy.Home.Height},.1) || !FMath::IsNearlyEqual(Joints[4],.20) || !Pods[Score]->GetComponentLocation().Equals(Hand,.01))return;
        int W,H;
        PC->GetViewportSize(W,H);
        float S=FMath::Min(W/1280.f,H/800.f);
        BenchClick({W-90*S,50*S});
        if(!Folded() || Candidate!=INDEX_NONE || !Pods[Score]->GetComponentLocation().Equals(Pins[Score],.01))return;
        if(++Score==3){
            UE_LOG(LogTemp,Display,TEXT("BenchTest PASS 3 holds and resets"));
            Phase=4;
            FPlatformMisc::RequestExit(false);
        }else {Phase=1;Countdown=.25;}
    }
}
