#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "Optics.h"
#include "FlightRisk.h"
#include "YuleMode.generated.h"

class UInstancedStaticMeshComponent;

UCLASS()
class AYuleHUD : public AHUD {
    GENERATED_BODY()
public:
    void DrawHUD() override;
};

UCLASS()
class AYuleMode : public AGameModeBase {
    GENERATED_BODY()
public:
    AYuleMode();
    void EndPlay(const EEndPlayReason::Type Reason) override;
    void BeginPlay() override;
    void Tick(float Delta) override;
private:
    friend class AYuleHUD;
    void InitRig();
    FString TrialDir;
    Yule::FlightRisk Risk;
    double TrialStart=0,NextSample=0;
    double NextReview[2]={};
    int Budget=300;
    bool Finished=false;
    void RecordTrial();
    void SetWeather(int index);
    int Climate=1;
    class UDirectionalLightComponent* Sun=nullptr;
    class UDirectionalLightComponent* Fill=nullptr;
    class UExponentialHeightFogComponent* Mist=nullptr;
    void* Library=nullptr;
    int SelectedJoint=1;
    struct MountedPart {
        UStaticMeshComponent* mesh;
        int owner;
        FTransform local;
        double spin;
    };
    TArray<MountedPart> VehicleParts;
    int BuiltScouts=0;
    void RenderVehicles();
    Yule::Mission M;
    Yule::Fir Pine;
    class ACameraActor* Camera=nullptr;
    TMap<FString,class UMaterialInstanceDynamic*> Paint;
    TArray<UStaticMesh*> Shapes;
    TArray<UStaticMeshComponent*> Stars,Wires,Bulbs;
    TArray<class UPointLightComponent*> Lamps;
    UStaticMeshComponent* Leader=nullptr;
    TArray<UInstancedStaticMeshComponent*> Needles,Wood;
    UMaterialInstanceDynamic* Tint(const TCHAR* Hex);
    UStaticMeshComponent* Part(int Shape,const TCHAR* Hex,Yule::V P,Yule::V Size);
    void Scene();
    void Foliage(bool Init);
    void Render();
    void Click(FVector2D Pixel);
    void Action(int Button);
    void Reset();
    void Log(const TCHAR* Event,int Id);
    void RefreshFeeds();
    void Capture(int Feed);
    void Focus(int Id);
    UPROPERTY(Transient)
    TArray<TObjectPtr<class USceneCaptureComponent2D>> Feeds;
    UPROPERTY(Transient)
    TArray<TObjectPtr<class UTextureRenderTarget2D>> Images;
    UPROPERTY(Transient)
    TObjectPtr<class UTexture2D> Sensor;
    struct HullPose {UStaticMesh* mesh; FTransform pose;};
    struct Exposure {
        Yule::View view{};
        TArray<HullPose> hull;
        double time=-1;
    };
    Exposure Displayed[14],Exported[14];
    bool PickImage(int i,double u,double v,bool remote);
    struct WristSample {
        Exposure exposure;
        double time;
        TArray<FColor> pixels;
    };
    TArray<WristSample> Pending;
    Yule::View LastView[14]{};
    double NextFrame[14]{},Stamp[14]{};
    int Frame[14]{};
    int Page=0;
    FDateTime SessionStart;
    double PollAt=0;
    double Remaining=0;
    FString Notice;
    double NoticeUntil=0;
};
