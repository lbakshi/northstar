#include "YuleMode.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/Texture2D.h"
#include "RHI.h"
#include "Engine/StaticMesh.h"
#include "StaticMeshResources.h"
#include "ImageUtils.h"
#include "Misc/FileHelper.h"
#include "HAL/FileManager.h"

namespace {
bool ExportFrame(int feed,TArray<FColor>& data,int w,int h){
    FString base=FPaths::ProjectSavedDir()/FString::Printf(TEXT("Yule-%d"),feed);
    auto& files=IFileManager::Get();
    if(!files.FileExists(*(base+TEXT(".snap"))) || !files.Delete(*(base+TEXT(".snap")),true))return false;
    for(auto& pixel:data)pixel.A=255;
    TArray64<uint8> png;
    FImageUtils::PNGCompressImageArray(w,h,data,png);
    FString temp=base+TEXT(".part");
    return FFileHelper::SaveArrayToFile(png,*temp) && files.Move(*(base+TEXT(".png")),*temp,true);
}
}
void AYuleMode::RefreshFeeds(){
    int count=int(M.fleet.size())+1;
    while(Feeds.Num()<count){
        int i=Feeds.Num();
        auto* rt=NewObject<UTextureRenderTarget2D>(this);
        int width=i==0?704:i==1?640:480,height=i==0?396:i==1?480:270;
        rt->InitCustomFormat(width,height,PF_B8G8R8A8,false);
        Images.Add(rt);
        auto* capture=NewObject<USceneCaptureComponent2D>(this);
        capture->TextureTarget=rt;
        capture->CaptureSource=SCS_FinalColorLDR;
        capture->bCaptureEveryFrame=false;
        capture->bCaptureOnMovement=false;
        capture->bAlwaysPersistRenderingState=true;
        capture->ShowFlags.SetMotionBlur(false);
        capture->RegisterComponent();
        Feeds.Add(capture);
        if(i==1){
            Sensor=UTexture2D::CreateTransient(width,height,PF_B8G8R8A8);
            Sensor->SRGB=true;
            Sensor->UpdateResource();
        }
    }
    // Delay whole images together with their rays, keeping the jaws registered.
    while(!Pending.IsEmpty() && Pending[0].time+Yule::SensorV1::delay<=M.time){
        auto& ready=Pending[0];
        if(FParse::Param(FCommandLine::Get(),TEXT("YuleCrew")) && ExportFrame(1,ready.pixels,640,480))
            Exported[1]=ready.exposure;
        auto* pixels=new TArray<FColor>(MoveTemp(ready.pixels));
        static const FUpdateTextureRegion2D region(0,0,0,0,640,480);
        Sensor->UpdateTextureRegions(0,1,&region,640*4,4,reinterpret_cast<uint8*>(pixels->GetData()),
            [pixels](uint8*,const FUpdateTextureRegion2D*){delete pixels;});
        LastView[1]=ready.exposure.view;
        Displayed[1]=MoveTemp(ready.exposure);
        Stamp[1]=ready.time;
        Pending.RemoveAt(0,1,EAllowShrinking::No);
    }
    for(int i=0;i<count;i++){
        if(i>1 && (i-2)/3!=Page && !(FParse::Param(FCommandLine::Get(),TEXT("YuleCrew")) &&
            IFileManager::Get().FileExists(*(FPaths::ProjectSavedDir()/FString::Printf(TEXT("Yule-%d.snap"),i)))))continue;
        if(M.time+1e-7>=NextFrame[i])Capture(i);
    }
}

void AYuleMode::Capture(int i){
    using namespace Yule;
    auto view=View::at(M,i);
    auto* capture=Feeds[i].Get();
    double sample=M.time;
    capture->FOVAngle=FMath::RadiansToDegrees(view.fov);
    capture->SetWorldLocationAndRotation(FVector(view.eye.x,view.eye.y,view.eye.z)*100,
        FRotationMatrix::MakeFromXY(FVector(view.forward.x,view.forward.y,view.forward.z),
            FVector(view.right.x,view.right.y,view.right.z)).Rotator());
    Exposure exposure{view,{},sample};
    for(const auto& part:VehicleParts)
        if(FMath::Max(0,part.owner)==view.id && part.mesh->IsVisible())
            exposure.hull.Add({part.mesh->GetStaticMesh(),part.mesh->GetComponentTransform()});
    auto& post=capture->PostProcessSettings;
    post.bOverride_FilmGrainIntensity=true;
    post.FilmGrainIntensity=i==1?0:M.weather.grain;
    post.bOverride_AutoExposureBias=true;
    post.AutoExposureBias=-.35-(M.weather.elevation<15?1.4:0);
    capture->CaptureScene();
    // Export only explicitly requested onboard frames, with identical sensor processing.
    static const bool crew=FParse::Param(FCommandLine::Get(),TEXT("YuleCrew"));
    FString base=FPaths::ProjectSavedDir()/FString::Printf(TEXT("Yule-%d"),i);
    auto& files=IFileManager::Get();
    FString request=base+TEXT(".snap");
    bool snapshot=crew && i!=1 && files.FileExists(*request);
    if(i==1 || snapshot){
        TArray<FColor> data;
        auto* source=Images[i]->GameThread_GetRenderTargetResource();
        int w=Images[i]->SizeX,h=Images[i]->SizeY;
        if(!source->ReadPixels(data) || data.Num()!=w*h)return;
        if(i==1){
            TArray<FColor> scratch;
            scratch.SetNumUninitialized(data.Num());
            SensorV1::soften(data.GetData(),scratch.GetData(),640,480);
            SensorV1::Noise grain;
            grain.seed+=uint32(Frame[i])*2654435761u;
            grain.apply(data.GetData(),640,480);
        }
        if(snapshot && ExportFrame(i,data,w,h))Exported[i]=exposure;
        if(i==1)Pending.Add(WristSample{MoveTemp(exposure),sample,MoveTemp(data)});
    }
    if(i!=1){
        Displayed[i]=MoveTemp(exposure);
        LastView[i]=view;
        Stamp[i]=sample;
    }
    do{
        NextFrame[i]+=i==1?SensorV1::deliveryMs[Frame[i]%240]*.001:i==0?1./30:1./18;
        Frame[i]++;
    }while(NextFrame[i]<=M.time);
}

// Test the captured triangles, including moving rotors and jaw, before issuing a command.
bool AYuleMode::PickImage(int i,double u,double v,bool remote){
    const auto& sample=remote && Exported[i].time>=0?Exported[i]:Displayed[i];
    if(sample.time<0 || !(u>=0 && u<=1 && v>=0 && v<=1))return false;
    const auto& camera=sample.view;
    auto dir=camera.ray(u,v,i==1?4./3:16./9);
    auto hit=Yule::range(M,Pine,camera,dir);
    auto reject=[&](const TCHAR* reason){
        Notice=reason;
        NoticeUntil=M.time+1.5;
        Log(reason,camera.id);
        return false;
    };
    FVector origin(camera.eye.x*100,camera.eye.y*100,camera.eye.z*100);
    FVector direction(dir.x,dir.y,dir.z);
    double nearCm=1./dir.dot(camera.forward);
    for(const auto& part:sample.hull){
        auto start=part.pose.InverseTransformPosition(origin+direction*nearCm);
        auto end=part.pose.InverseTransformPosition(origin+direction*(hit.distance*100));
        if(!FMath::LineBoxIntersection(part.mesh->GetBoundingBox(),start,end,end-start))continue;
        const auto& lod=part.mesh->GetRenderData()->LODResources[0];
        auto indices=lod.IndexBuffer.GetArrayView();
        auto vertex=[&](int k){return FVector(lod.VertexBuffers.PositionVertexBuffer.VertexPosition(indices[k]));};
        for(int k=0;k<indices.Num();k+=3){
            FVector point,normal;
            if(FMath::SegmentTriangleIntersection(start,end,vertex(k),vertex(k+1),vertex(k+2),point,normal))
                return reject(TEXT("Airframe blocked"));
        }
    }
    if(!hit.hit)return reject(TEXT("No range"));
    return Yule::point(M,Pine,camera,u,v,i==1?4./3:16./9);
}
