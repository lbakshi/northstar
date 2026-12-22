#include "ArmMonitor.h"
#include "Engine/Canvas.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

AArmMonitor::AArmMonitor(){
    HUDClass=AMonitorHUD::StaticClass();
}

void AArmMonitor::BeginPlay(){
    Super::BeginPlay();
    if(FParse::Param(FCommandLine::Get(),TEXT("PiLive")))SwitchSource(true);
}

void AArmMonitor::SwitchSource(bool Enable){
    Live=Enable;
    Last=Rate=0;
    Count=0;
    Pending.Empty();
    Frame=nullptr;
    if(CameraProcess.IsValid()){
        if(FPlatformProcess::IsProcRunning(CameraProcess))FPlatformProcess::TerminateProc(CameraProcess);
        FPlatformProcess::CloseProc(CameraProcess);
    }
    FPlatformProcess::ClosePipe(Reader,Writer);
    Reader=Writer=nullptr;
    if(!Enable || !FPlatformProcess::CreatePipe(Reader,Writer))return;
    FString Path=FPaths::ConvertRelativePathToFull(FPaths::ProjectDir()/TEXT("Tools/pi_camera.py"));
    CameraProcess=FPlatformProcess::CreateProc(TEXT("/usr/bin/python3"),*FString::Printf(TEXT("\"%s\""),*Path),
        false,true,true,nullptr,0,nullptr,Writer);
    Start=FPlatformTime::Seconds();
}

void AArmMonitor::EndPlay(const EEndPlayReason::Type Reason){
    SwitchSource(false);
    Super::EndPlay(Reason);
}

void AArmMonitor::Tick(float Delta){
    auto* PC=GetWorld()->GetFirstPlayerController();
    if(PC && PC->WasInputKeyJustPressed(EKeys::P)){
        SwitchSource(!Live);
        return;
    }
    if(!Live){Super::Tick(Delta);return;}
    if(!Reader || !CameraProcess.IsValid())return;
    constexpr int Bytes=640*480*4;
    TArray<uint8> Chunk;
    for(int i=0;i<512 && Pending.Num()<Bytes*2;i++){
        Chunk.Reset();
        if(!FPlatformProcess::ReadPipeToArray(Reader,Chunk) || !Chunk.Num())break;
        Pending.Append(Chunk);
    }
    int Complete=Pending.Num()/Bytes;
    if(!Complete)return;
    if(!Frame){
        Frame=UTexture2D::CreateTransient(640,480,PF_B8G8R8A8);
        Frame->UpdateResource();
    }
    auto* Pixels=new uint8[Bytes];
    FMemory::Memcpy(Pixels,Pending.GetData()+(Complete-1)*Bytes,Bytes);
    Pending.RemoveAt(0,Complete*Bytes,EAllowShrinking::No);
    static const FUpdateTextureRegion2D Region(0,0,0,0,640,480);
    Frame->UpdateTextureRegions(0,1,&Region,2560,4,Pixels,
        [](uint8* Data,const FUpdateTextureRegion2D*){delete[] Data;});
    Last=FPlatformTime::Seconds();
    ++Count;
    if(!Rate && Count==1)UE_LOG(LogTemp,Display,TEXT("Pi camera received 640x480"));
    if(Last-Start>=1){
        Rate=Count/(Last-Start);
        UE_LOG(LogTemp,Verbose,TEXT("Pi display %.1f fps"),Rate);
        if(FParse::Param(FCommandLine::Get(),TEXT("PiTest")) && Count>=4){
            UE_LOG(LogTemp,Display,TEXT("Pi test %.1f fps, returning to simulation"),Rate);
            SwitchSource(false);
            return;
        }
        Start=Last;
        Count=0;
    }
}

void AMonitorHUD::DrawHUD(){
    auto* Mode=GetWorld()->GetAuthGameMode<AArmMonitor>();
    if(!Canvas || !Mode)return;
    float W=Canvas->SizeX,H=Canvas->SizeY;
    if(!Mode->Live){
        Super::DrawHUD();
        DrawRect(FLinearColor::Black,(W-178)/2,12,178,30);
        DrawText(TEXT("SIM    /    P   Pi camera"),FLinearColor::White,(W-178)/2+12,18);
        return;
    }
    DrawRect(FLinearColor::Black,0,0,W,H);
    bool Online=Mode->CameraProcess.IsValid() && FPlatformProcess::IsProcRunning(Mode->CameraProcess);
    bool Fresh=Online && Mode->Frame && FPlatformTime::Seconds()-Mode->Last<1;
    if(Fresh){
        float h=FMath::Min(H-40,W*.75f),w=h*4/3;
        DrawTexture(Mode->Frame,(W-w)/2,(H-h+40)/2,w,h,0,0,1,1,FLinearColor::White,BLEND_Opaque);
    }
    FString Status=Fresh?FString::Printf(TEXT("LIVE   %.1f fps"),Mode->Rate):
        !Online?TEXT("OFFLINE"):Mode->Frame?TEXT("STALE"):TEXT("CONNECTING");
    DrawText(TEXT("PI   /   ")+Status+TEXT("      VIEW ONLY"),Fresh?FLinearColor::Green:FLinearColor::Yellow,16,12);
    DrawText(TEXT("P   Return to simulation"),FLinearColor::White,W-184,12);
}
