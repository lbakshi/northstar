#include "YuleMode.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/Texture2D.h"
#include "RHI.h"

void AYuleMode::RefreshFeeds(){
    int count=int(M.fleet.size())+1;
    while(Feeds.Num()<count){
        int i=Feeds.Num();
        auto* rt=NewObject<UTextureRenderTarget2D>(this);
        int width=i==0?832:640,height=i==0?468:i==1?480:360;
        rt->InitCustomFormat(width,height,PF_B8G8R8A8,false);
        Images.Add(rt);
        auto* capture=NewObject<USceneCaptureComponent2D>(this);
        capture->TextureTarget=rt;
        capture->CaptureSource=SCS_FinalColorLDR;
        capture->bCaptureEveryFrame=false;
        capture->bCaptureOnMovement=false;
        capture->bAlwaysPersistRenderingState=true;
        capture->ShowFlags.SetMotionBlur(false);
        capture->HideComponent(Drones[FMath::Max(i-1,0)]);
        capture->RegisterComponent();
        Feeds.Add(capture);
        if(i==1){
            Sensor=UTexture2D::CreateTransient(width,height,PF_B8G8R8A8);
            Sensor->SRGB=true;
            Sensor->UpdateResource();
        }
    }
    for(int i=0;i<count;i++){
        if(i>1 && (i-2)/3!=Page)continue;
        if(M.time+1e-7>=NextFrame[i])Capture(i);
    }
}

void AYuleMode::Capture(int i){
    using namespace Yule;
    auto view=View::at(M,i);
    auto* capture=Feeds[i].Get();
    double sample=M.time;
    if(i==1){
        // Estimate the past pose during steady translation. Timing is in
        // simulation seconds, with missed deadlines dropped rather than queued.
        sample=FMath::Max(0.,sample-SensorV1::delay);
        view.eye+=M.fleet[0].velocity*(sample-M.time);
    }
    capture->FOVAngle=FMath::RadiansToDegrees(view.fov);
    capture->SetWorldLocationAndRotation(FVector(view.eye.x,view.eye.y,view.eye.z)*100,
        FRotator(FMath::RadiansToDegrees(view.pitch),FMath::RadiansToDegrees(view.yaw),0));
    capture->CaptureScene();
    if(i==1){
        TArray<FColor> data;
        auto* source=Images[i]->GameThread_GetRenderTargetResource();
        if(source->ReadPixels(data) && data.Num()==640*480){
            TArray<FColor> scratch;
            scratch.SetNumUninitialized(data.Num());
            SensorV1::soften(data.GetData(),scratch.GetData(),640,480);
            SensorV1::Noise grain;
            grain.seed+=uint32(Frame[i])*2654435761u;
            grain.apply(data.GetData(),640,480);
            auto* pixels=new TArray<FColor>(MoveTemp(data));
            static const FUpdateTextureRegion2D region(0,0,0,0,640,480);
            Sensor->UpdateTextureRegions(0,1,&region,640*4,4,reinterpret_cast<uint8*>(pixels->GetData()),
                [pixels](uint8*,const FUpdateTextureRegion2D*){delete pixels;});
        }
    }
    LastView[i]=view;
    Stamp[i]=sample;
    do{
        NextFrame[i]+=i==1?SensorV1::deliveryMs[Frame[i]%240]*.001:i==0?1./30:1./18;
        Frame[i]++;
    }while(NextFrame[i]<=M.time);
}
