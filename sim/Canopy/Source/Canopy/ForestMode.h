#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "Balance.h"
#include "ContactBench.h"
#include "BenchPolicy.h"
#include "ForestMode.generated.h"

UCLASS()
class ACanopyHUD : public AHUD
{
    GENERATED_BODY()
public:
    void DrawHUD() override;
};

UCLASS()
class AForestMode : public AGameModeBase
{
    GENERATED_BODY()
public:
    AForestMode();
    void BeginPlay() override;
    void Tick(float DT) override;
private:
    friend class ACanopyHUD;
    bool Bench=false,BenchTest=false,Arducam=false;
    FBenchPolicy Policy;
    float ArmFov=90,ArmBack=5,ArmUp=15,ArmPitch=-56;
    int BenchTarget(FVector2D Pixel) const;
    UPROPERTY(Transient)
    TObjectPtr<class UTextureRenderTarget2D> SideView;
    UPROPERTY(Transient)
    TObjectPtr<class USceneCaptureComponent2D> SideCapture;
    bool External=false,WristLocked=false;
    void SetBenchViews(bool Enabled,bool Wide);
    bool ViewButton(FVector2D Pixel);
    void CreateSideView();
    void BenchTick(float DT);
    void BenchClick(FVector2D Pixel);
    void BenchReset();
    void BenchRig();
    void ArmChain(FTransform* Chain,const double* Aim,double DT);
    void CheckBench(float DT);
    void Forest();
    void BuildForest();
    bool Hanging=false;
    ContactBench::World Contact;
    void HangingTick(float DT);
    void HangingClick(FVector2D Pixel);
    int HangingRay(FVector2D Pixel,FVector& Point) const;
    void HangingReset();
    void HangingRig();
    void CheckHanging(float DT);
    void ResetRun();
    void Fly(FVector Input,float Turn,float DT);
    void Reach(FVector2D Pixel);
    void Rig(float DT,bool Render);
    void ResetBalance();
    FCanopyBalance Balance;
    double Remainder=0;
    void CheckRun(float DT);
    void Message(FString Text);
    UStaticMeshComponent* Part(int Shape, const TCHAR* Color);
    TMap<FString, class UMaterialInstanceDynamic*> Paint;
    UStaticMesh* Shapes[4];
    class ACameraActor* Camera;
    TArray<UStaticMeshComponent*> RigParts;
    TArray<int> Links;
    TArray<FVector4> Obstacles;
    double Joints[5]={-.48,-1.05,-.1,0,.65};
    double ArmYaw=0,GoalYaw=0;
    FVector Forward,Side;
    int Attempts=0;
    float Countdown=0;
    TArray<UStaticMeshComponent*> Pods;
    TArray<FVector> Pins;
    FVector Pos,Vel,Desired,Target,Hand,Respawn;
    FQuat Attitude;
    float Yaw=0,Time=0,Spin=0,ReachTime=0,Flash=0,Warning=0,Recovery=0;
    int Score=0,Hits=0,Candidate=-1,Phase=0;
    FString Hint;
    bool Overhead=false,Won=false,Paused=false,Smoke=false,Started=false;
    float TestTime=0;
};
