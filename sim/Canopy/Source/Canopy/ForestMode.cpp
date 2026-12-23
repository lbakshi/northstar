#include "ForestMode.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Engine/Canvas.h"
#include "Engine/GameViewportClient.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/StaticMeshComponent.h"
#include "UnrealClient.h"
#include "TimerManager.h"

IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl,Canopy,"Canopy");
AForestMode::AForestMode(){
    PrimaryActorTick.bCanEverTick=true;
    DefaultPawnClass=nullptr;
    HUDClass=ACanopyHUD::StaticClass();
}

void AForestMode::BeginPlay(){
    Super::BeginPlay();
    SetActorHiddenInGame(false);
    GEngine->SetMaxFPS(60);
    Smoke=FParse::Param(FCommandLine::Get(),TEXT("FlightTest"));
    BenchTest=FParse::Param(FCommandLine::Get(),TEXT("BenchTest"));
    Bench=BenchTest || FParse::Param(FCommandLine::Get(),TEXT("Bench"));
    Arducam=Bench && FParse::Param(FCommandLine::Get(),TEXT("Arducam"));
    Hanging=Bench && !FParse::Param(FCommandLine::Get(),TEXT("Arducam"));
    Forest();
    Camera=GetWorld()->SpawnActor<ACameraActor>();
    Camera->GetCameraComponent()->SetConstraintAspectRatio(false);
    Camera->GetCameraComponent()->SetFieldOfView(73);
    auto* PC=GetWorld()->GetFirstPlayerController();
    PC->bAutoManageActiveCameraTarget=false;
    PC->SetViewTarget(Camera);
    PC->DefaultMouseCursor=EMouseCursor::Crosshairs;
    PC->bShowMouseCursor=true;
    PC->SetInputMode(FInputModeGameAndUI().SetHideCursorDuringCapture(false));
    if(Bench){
        PC->ConsoleCommand(TEXT("r.SetNearClipPlane 1"));
        Overhead=FParse::Param(FCommandLine::Get(),TEXT("Wide"));
        if(Hanging){ArmBack=-1.5;ArmUp=20;ArmPitch=-76;ArmFov=94;}
        FParse::Value(FCommandLine::Get(),TEXT("ArmFov="),ArmFov);
        FParse::Value(FCommandLine::Get(),TEXT("ArmBack="),ArmBack);
        FParse::Value(FCommandLine::Get(),TEXT("ArmUp="),ArmUp);
        FParse::Value(FCommandLine::Get(),TEXT("ArmPitch="),ArmPitch);
        if(Hanging)HangingReset();else BenchReset();
        WristLocked=FParse::Param(FCommandLine::Get(),TEXT("WristOnly"));
        SetBenchViews(Overhead || FParse::Param(FCommandLine::Get(),TEXT("SideCam")),Overhead);
        if(Hanging)HangingRig();else BenchRig();
    }else ResetRun();
}
void AForestMode::ResetBalance(){
    Balance=FCanopyBalance{};
    Vel=Desired=FVector::ZeroVector;
    Yaw=ArmYaw=GoalYaw=0;
    Attitude=FQuat::Identity;
    const double Rest[]={-.48,-1.05,-.1,0,.72};
    for(int j=0;j<5;j++)Joints[j]=Rest[j];
}
void AForestMode::ResetRun(){
    Pos=Respawn=FVector(0,0,174);
    ResetBalance();
    Forward=FVector::ForwardVector;
    Side=FVector::RightVector;
    Yaw=ArmYaw=GoalYaw=Time=ReachTime=Recovery=Flash=Warning=0;
    Score=Hits=Attempts=0;
    Candidate=-1;
    Started=Won=Paused=false;
    for(auto* P:Pods){
        P->SetVisibility(true,true);
        P->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
    }
}
void AForestMode::Message(FString Text){
    Hint=Text;
    Flash=1.5;
}

// A click never commands translation. The velocity loop reacts to actual tilt.
void AForestMode::Fly(FVector Input,float Turn,float DT){
    Yaw+=Turn*DT*90.f;
    Forward=FRotator(0,Yaw,0).Vector();
    Side=FVector(-Forward.Y,Forward.X,0);
    float Speed=GetWorld()->GetFirstPlayerController()->IsInputKeyDown(EKeys::LeftShift)?65:290;
    Desired=(Forward*Input.X+Side*Input.Y).GetClampedToMaxSize(1)*Speed;
    Desired.Z=Input.Z*Speed*.67;
    const FVector Next=Pos;
    bool Strike=Next.Z<52 || Next.Z>620 || Next.X<-520 || Next.X>5640 || FMath::Abs(Next.Y)>1120;
    for(const FVector4& O:Obstacles){
        if(Next.Z<O.Z+10 && FVector::DistSquared2D(Next,FVector(O))<FMath::Square(66.+O.W)){
            Strike=true;
            break;
        }
    }
    if(Strike){
        if(Smoke) UE_LOG(LogTemp,Display,TEXT("Impact at %s"),*Next.ToString());
        ++Hits;
        Warning=1;
        ResetBalance();
        ReachTime=0;
        Candidate=-1;
        Pos=Respawn;
        Yaw=ArmYaw=0;
        Recovery=.55;
        Message(TEXT("Impact   /   Checkpoint restored"));
    }
}

// Test the camera ray against solid trunk and rock proxies before locking a pod.
static double TraceForest(const TArray<FVector4>& Objects,FVector A,FVector D,double Max){
    for(const auto& O:Objects){
        FVector V=A-FVector(O.X,O.Y,0);
        double H=D.SizeSquared2D();
        if(H<.00001)continue;
        double B=V.X*D.X+V.Y*D.Y;
        double Disc=B*B-H*(V.SizeSquared2D()-O.W*O.W);
        if(Disc<0)continue;
        double T=(-B-FMath::Sqrt(Disc))/H;
        if(T>0 && T<Max && A.Z+T*D.Z<O.Z && A.Z+T*D.Z>0) Max=T;
    }
    return Max;
}
void AForestMode::Reach(FVector2D Pixel){
    if(ReachTime>0 || Won || Paused || Recovery>0)return;
    auto* PC=GetWorld()->GetFirstPlayerController();
    FVector A,D;
    if(!PC->DeprojectScreenPositionToWorld(Pixel.X,Pixel.Y,A,D))return;
    Started=true;
    ++Attempts;
    FHitResult Hit;
    Candidate=-1;
    double Range=TraceForest(Obstacles,A,D,8000.);
    if(D.Z<-.0001) Range=FMath::Min(Range,-A.Z/D.Z);
    Target=A+Range*D;
    if(GetWorld()->LineTraceSingleByChannel(Hit,A,Target,ECC_Visibility)){
        Candidate=Pods.IndexOfByKey(Hit.GetComponent());
        if(Candidate>=0) Target=Pins[Candidate];
    }
    GoalYaw=(Target-Pos).Rotation().Yaw;
    ReachTime=.001;
    Flash=0;
}
void AForestMode::ArmChain(FTransform* Chain,const double* Aim,double DT){
    const FVector Shoulder(0,-1.82778,-9.26);
    const FVector Pivot[]={Shoulder,{2.8,-1.82778,-20.517},{16.29,-1.82778,-21.037},
        {22.4,-.01778,-21.037},{24.74,1.7617,-23.146}};
    const FVector Axis[]={{0,-1,0},{0,-1,0},{0,-1,0},{1,0,0},{0,.99882,-.04866}};
    Chain[0]=FTransform::Identity;
    for(int j=0;j<5;j++){
        Joints[j]=Bench?Aim[j]:FMath::FInterpConstantTo(Joints[j],Aim[j],double(DT),4.5);
        FQuat Q(Axis[j].GetSafeNormal(),Joints[j]);
        Chain[j+1]=FTransform(Q,Pivot[j]-Q.RotateVector(Pivot[j]))*Chain[j];
    }
}
void AForestMode::Rig(float DT,bool Render){
    // All hinges use the pan-free SO-101's neutral mesh frame. Yaw turns
    // the hexacopter, not an imaginary servo under the adapter.
    const bool Out=ReachTime>0 && ReachTime<1.06;
    ArmYaw=FMath::FixedTurn(float(ArmYaw),Out?float(GoalYaw):Yaw,DT*270.f);
    const FTransform Prior(Attitude,Pos);
    const FVector Shoulder(0,-1.82778,-9.26);
    double Aim[]={-.48,-1.05,-.1,0,.72};
    if(Out){
        FVector P=Prior.InverseTransformPosition(Target)-Shoulder;
        // Analytic two-link solution with wrist aligned to the forearm.
        constexpr double L=11.60,R=28.05;
        double Angle=FMath::Acos(FMath::Clamp((P.X*P.X+P.Z*P.Z-L*L-R*R)/(2*L*R),-1.,1.));
        Angle=FMath::Min(Angle,2.7);
        double Base=FMath::Atan2(P.Z,FMath::Max(P.X,.01))-FMath::Atan2(R*sin(Angle),L+R*cos(Angle));
        Aim[0]=FMath::Clamp(Base+1.327,-1.74,1.74);
        Aim[1]=FMath::Clamp(Angle-1.289,-1.68,1.68);
        Aim[2]=-.039;
        Aim[4]=ReachTime>.74?.23:1.32;
    }
    FTransform Chain[6];
    ArmChain(Chain,Aim,DT);
    Balance.Advance(Chain,ArmYaw,Desired,Pos,Vel,Attitude);
    const FTransform Body(Attitude,Pos);
    Hand=Body.TransformPosition(Chain[4].TransformPosition({30.8,0,-21.1}));
    if(Render)for(int i=0;i<Links.Num();i++) RigParts[i]->SetWorldTransform(Chain[Links[i]]*Body);
    Spin=FMath::Fmod(Spin+DT*2680,360.f);
    if(Render)for(int j=0;j<6;j++){
        const FVector Hub=FRotator(0,j*60,0).RotateVector(FVector(48,0,6.1));
        auto Q=FRotator(0,Spin*(j%2?1:-1)+j*22,0).Quaternion();
        RigParts[Links.Num()+j]->SetWorldTransform(FTransform(Q,Hub,FVector(.4572,.023,.003))*Body);
    }
    if(ReachTime>0){
        double Old=ReachTime;
        ReachTime+=DT;
        if(Old<.93 && ReachTime>=.93){
            double Gap=FVector::Dist(Hand,Target);
            UE_LOG(LogTemp,Display,TEXT("Reach attempt %d candidate %d gap %.2f cm"),Attempts,Candidate,Gap);
            if(Candidate!=INDEX_NONE && Gap<7.5){
                Pods[Candidate]->SetVisibility(false,true);
                Pods[Candidate]->SetCollisionEnabled(ECollisionEnabled::NoCollision);
                ++Score;
                Respawn=Pos;
                Message(TEXT("Sample secured"));
                Won=Score==Pods.Num();
            }else Message(Candidate==INDEX_NONE?TEXT("Empty grasp"):TEXT("Miss   /   Reposition and try again"));
        }
        if(ReachTime>1.57)ReachTime=0;
    }
}
void AForestMode::Tick(float Delta){
    Super::Tick(Delta);
    if(!Camera)return;
    if(Bench){
        auto* Pilot=GetWorld()->GetFirstPlayerController();
        if(Pilot->WasInputKeyJustPressed(EKeys::V))SetBenchViews(!External,false);
        if(External && Pilot->WasInputKeyJustPressed(EKeys::C))SetBenchViews(true,!Overhead);
    }
    if(Hanging){HangingTick(FMath::Min(Delta,.05f));return;}
    if(Bench){BenchTick(FMath::Min(Delta,.05f));return;}
    auto* PC=GetWorld()->GetFirstPlayerController();
    if(PC->WasInputKeyJustPressed(EKeys::R)) ResetRun();
    if(PC->WasInputKeyJustPressed(EKeys::P))Paused=!Paused;
    if(PC->WasInputKeyJustPressed(EKeys::C))Overhead=!Overhead;
    if(Paused)return;
    float DT=FMath::Min(Delta,.05f);
    Flash=FMath::Max(0.f,Flash-DT);
    Warning=FMath::Max(0.f,Warning-2*DT);
    Recovery=FMath::Max(0.f,Recovery-DT);
    auto key=[&](FKey K){return PC->IsInputKeyDown(K)?1.f:0.f;};
    FVector Input(key(EKeys::W)-key(EKeys::S),key(EKeys::D)-key(EKeys::A),
        key(EKeys::SpaceBar)-FMath::Max(key(EKeys::LeftControl),key(EKeys::RightControl)));
    float Turn=key(EKeys::E)-key(EKeys::Q);
    if(!Won && Recovery<=0){
        if(!Input.IsNearlyZero() || Turn!=0)Started=true;
        if(Started)Time+=DT;
        if(PC->WasInputKeyJustPressed(EKeys::LeftMouseButton)){
            float X,Y;
            if(PC->GetMousePosition(X,Y)) Reach({X,Y});
        }
    }
    Remainder+=DT;
    constexpr double Step=FCanopyBalance::Step;
    while(Remainder>=Step){
        Remainder-=Step;
        if(!Won && Recovery<=0) Fly(Input,Turn,Step);
        else Desired=FVector::ZeroVector;
        Rig(Step,Remainder<Step);
    }
    FVector Look=Pos+Forward*32+Side*24-FVector(0,0,14);
    FVector EyeGoal=Pos-Forward*203-Side*42+FVector(0,0,35);
    if(Overhead){
        Look=Pos+Forward*22+Side*32-FVector(0,0,40);
        EyeGoal=Pos-Forward*114-Side*104+FVector(0,0,134);
    }
    FVector D=(EyeGoal-Look).GetSafeNormal();
    double Len=TraceForest(Obstacles,Look,D,(EyeGoal-Look).Size()+8);
    FVector Eye=Look+D*FMath::Max(70.,Len-8);
    Camera->SetActorLocationAndRotation(Eye,(Look-Eye).Rotation());
    if(Smoke)CheckRun(DT);
}
void AForestMode::CheckRun(float DT){
    TestTime+=DT;
    if(FParse::Param(FCommandLine::Get(),TEXT("Proof")) && TestTime>4.8 && TestTime<7.5){
        int Frame=FMath::FloorToInt((TestTime-4.8)*18);
        if(FMath::FloorToInt((TestTime-4.8-DT)*18)!=Frame && !FScreenshotRequest::IsScreenshotRequested()){
            FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir()/FString::Printf(TEXT("BalanceFrames/clip%04d.png"),Frame),true,false);
        }
    }
    auto* PC=GetWorld()->GetFirstPlayerController();
    auto Shot=[](const TCHAR* Name){FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir()/Name,true,false);};
    auto Click=[&](int i){FVector2D P; if(PC->ProjectWorldLocationToScreen(Pins[i],P))Reach(P);};
    if(Phase==0 && TestTime>3){Shot(TEXT("Start.png"));Phase++;}
    if(Phase==1 && TestTime>5){
        UE_LOG(LogTemp,Display,TEXT("Static hover peak=%.4f deg offset=%.2f mm"),Balance.Peak,Balance.Com.X*1000.);
        Click(0);Phase++;
    }
    if(TestTime>=5 && TestTime<7.4){
        UE_LOG(LogTemp,Display,TEXT("BalanceTrace %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f"),
            TestTime-5,Balance.Com.X*1000.,Attitude.Rotator().Pitch,Attitude.Rotator().Roll,
            Balance.Degrees(),Balance.Rate.Size2D(),Balance.Thrust[0],Balance.Thrust[3],FVector::Dist(Pos,FVector(0,0,174)));
    }
    if(Phase==2 && TestTime>5.74){Shot(TEXT("Grip.png"));Phase++;}
    if(Phase==3 && TestTime>7.4){
        UE_LOG(LogTemp,Display,TEXT("Hover reach peak=%.3f deg rate=%.3f deg/s maxOffset=%.2f mm motorSplit=%.2f N settled=%.3f deg drift=%.2f cm"),
            Balance.Peak,Balance.PeakRate,Balance.PeakOffset,Balance.PeakSplit,Balance.Degrees(),FVector::Dist(Pos,FVector(0,0,174)));
        Click(1);Phase++;
    }
    if(Phase==4 && TestTime>9){
        UE_LOG(LogTemp,Display,TEXT("Test score=%d attempts=%d impacts=%d"),Score,Attempts,Hits);
        Shot(TEXT("Miss.png"));Phase++;
    }
    if(Phase==5 && TestTime>10){
        auto* View=GetWorld()->GetGameViewport()->Viewport;
        for(auto Key:{EKeys::W,EKeys::D,EKeys::SpaceBar})
            PC->InputKey(FInputKeyEventArgs(View,FInputDeviceId::CreateFromInternalId(0),Key,IE_Pressed,FPlatformTime::Cycles64()));
        Phase++;
    }
    if(Phase==6 && TestTime>11){
        UE_LOG(LogTemp,Display,TEXT("Flight input W D SPACE moved to %s"),*Pos.ToString());
        for(auto Key:{EKeys::W,EKeys::D,EKeys::SpaceBar})
            PC->InputKey(FInputKeyEventArgs(GetWorld()->GetGameViewport()->Viewport,FInputDeviceId::CreateFromInternalId(0),Key,IE_Released,FPlatformTime::Cycles64()));
        Shot(TEXT("Fly.png")); Phase++;
    }
    auto Keys=[&](bool Pressed){
        for(auto Key:{EKeys::S,EKeys::A,EKeys::LeftControl})
            PC->InputKey(FInputKeyEventArgs(GetWorld()->GetGameViewport()->Viewport,FInputDeviceId::CreateFromInternalId(0),Key,Pressed?IE_Pressed:IE_Released,FPlatformTime::Cycles64()));
    };
    if(Phase==7 && TestTime>11.5){ Keys(true);Phase++; }
    if(Phase==8 && TestTime>12.5){
        Keys(false);
        UE_LOG(LogTemp,Display,TEXT("Flight input S A CTRL moved to %s"),*Pos.ToString());
        Phase++;
    }
    // Test pilot uses key presses and the same viewport picking as a player.
    // Ascend to clear the next stand, traverse, settle, then try the claw.
    if(Phase>=9 && !Won && TestTime>13){
        int Goal=(Phase-9)/4+1;
        int Stage=(Phase-9)%4;
        auto SetKey=[&](FKey K,bool On){
            if(PC->IsInputKeyDown(K)==On)return;
            PC->InputKey(FInputKeyEventArgs(GetWorld()->GetGameViewport()->Viewport,
                FInputDeviceId::CreateFromInternalId(0),K,On?IE_Pressed:IE_Released,FPlatformTime::Cycles64()));
        };
        if(Goal<Pods.Num()){
            FVector End=Pins[Goal]-FVector(16,24,-31);
            FVector Diff=End-Pos;
            if(Stage<2)Diff.Z=320-Pos.Z;
            if(Stage==0)Diff.X=Diff.Y=0;
            // Predict coast under the velocity and attitude loops, including
            // the bank already present when the test pilot releases a key.
            FVector Coast=Balance.Tilt*47.4+Balance.Rate*2.79;
            FVector Aim=Diff-Vel*.319-FVector(Coast.Y,-Coast.X,0);
            if(int(TestTime/2)!=int((TestTime-DT)/2))
                UE_LOG(LogTemp,Display,TEXT("Pilot stage %d goal %d diff %s vel %s"),Stage,Goal,*Diff.ToString(),*Vel.ToString());
            Aim.Z=Diff.Z-Vel.Z*.19;
            if(Stage==0)Aim.X=Aim.Y=0;
            if(Stage==1 && Aim.X>40){
                // Pulse strafe to follow this segment, rather than cutting the corner.
                FVector Segment=Pins[Goal]-Pins[Goal-1];
                Aim.Y-=Aim.X*Segment.Y/Segment.X;
            }
            SetKey(EKeys::LeftShift,Diff.Size()<115);
            SetKey(EKeys::W,Aim.X>2);
            SetKey(EKeys::S,Aim.X< -2);
            SetKey(EKeys::D,Aim.Y>2);
            SetKey(EKeys::A,Aim.Y< -2);
            SetKey(EKeys::SpaceBar,Aim.Z>2);
            SetKey(EKeys::LeftControl,Aim.Z< -2);
            if(Stage<3 && Diff.Size()<5 && Vel.Size()<6){
                if(Stage==2){
                    Click(Goal);
                    UE_LOG(LogTemp,Display,TEXT("Pilot at pin=%d pos=%s"),Goal,*Pos.ToString());
                }
                Phase++;
            }else if(Stage==3 && ReachTime==0){
                if(Score==Goal+1)Phase++;
                else Phase--;
            }
        }
    }
    if(Won && Phase<100){
        UE_LOG(LogTemp,Display,TEXT("Route complete score=%d attempts=%d hits=%d time=%.2f"),Score,Attempts,Hits,Time);
        Shot(TEXT("Finish.png"));Phase=100;
        Countdown=1.5;
    }
    if(Phase==100) Countdown-=DT;
    if((Phase==100 && Countdown<0) || TestTime>125)FPlatformMisc::RequestExit(false);
}
