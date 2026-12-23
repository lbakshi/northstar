#include "ForestMode.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Engine/World.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "Components/SkyLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/StaticMesh.h"

#include "MeshDescriptionBuilder.h"
#include "StaticMeshAttributes.h"
#include "ImageUtils.h"
#include "Engine/Texture2D.h"
#include "Components/PointLightComponent.h"

namespace {
UStaticMesh* ReadGeo(const FString& Name, UMaterialInterface* Material)
{
    TArray<uint8> Data;
    if(!FFileHelper::LoadFileToArray(Data,*(FPaths::ProjectDir()/TEXT("Data")/(Name+TEXT(".geo")))))
        UE_LOG(LogTemp,Fatal,TEXT("Missing mesh %s"),*Name);
    const int32* Header=reinterpret_cast<const int32*>(Data.GetData());
    const int32 V=Header[0],F=Header[1];
    check(Data.Num()==8+V*32+F*12);
    const float* Rows=reinterpret_cast<const float*>(Header+2);
    const int32* Index=reinterpret_cast<const int32*>(Rows+V*8);
    FMeshDescription Mesh;
    FStaticMeshAttributes Attributes(Mesh);
    Attributes.Register();
    FMeshDescriptionBuilder B;
    B.SetMeshDescription(&Mesh);
    B.SetNumUVLayers(1);
    auto Group=B.AppendPolygonGroup(TEXT("Surface"));
    TArray<FVertexID> Points;
    for(int i=0;i<V;i++){
        const float* R=Rows+i*8;
        Points.Add(B.AppendVertex(FVector(R[0],R[1],R[2])));
    }
    B.SuspendMeshDescriptionIndexing();
    for(int i=0;i<F;i++){
        FVertexInstanceID Inst[3];
        FVector P[3];
        FVector2D UV[3];
        for(int j=0;j<3;j++){
            int k=Index[3*i+j];
            const float* R=Rows+8*k;
            Inst[j]=B.AppendInstance(Points[k]);
            P[j]=FVector(R[0],R[1],R[2]);
            UV[j]=FVector2D(R[6],R[7]);
            B.SetInstanceUV(Inst[j],UV[j]);
        }
        FVector2D D=UV[1]-UV[0],E=UV[2]-UV[0];
        FVector Tangent=(P[1]-P[0])*E.Y-(P[2]-P[0])*D.Y;
        double Sign=D.X*E.Y<D.Y*E.X?-1.:1.;
        for(int j=0;j<3;j++){
            const float* R=Rows+8*Index[3*i+j];
            FVector N=FVector(R[3],R[4],R[5]).GetSafeNormal();
            FVector T=FVector::VectorPlaneProject(Tangent*Sign,N).GetSafeNormal();
            if(T.IsNearlyZero()){FVector Other;N.FindBestAxisVectors(T,Other);}
            B.SetInstanceTangentSpace(Inst[j],N,T,Sign);
        }
        B.AppendTriangle(Inst[0],Inst[1],Inst[2],Group);
    }
    B.ResumeMeshDescriptionIndexing();
    auto* Result=NewObject<UStaticMesh>();
    Result->GetStaticMaterials().Add(FStaticMaterial(Material,TEXT("Surface")));
    UStaticMesh::FBuildMeshDescriptionsParams Params;
    Params.bFastBuild=true;
    Params.bBuildSimpleCollision=false;
    Params.bCommitMeshDescription=false;
    Result->BuildFromMeshDescriptions({&Mesh},Params);
    return Result;
}
}

UStaticMeshComponent* AForestMode::Part(int Shape,const TCHAR* Color)
{
    auto* C=NewObject<UStaticMeshComponent>(this);
    C->SetStaticMesh(Shapes[Shape]);
    C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    C->SetMaterial(0,Paint.FindChecked(Color));
    C->RegisterComponent();
    return C;
}

void AForestMode::Forest()
{
    auto* W=GetWorld();
    auto* Sun=W->SpawnActor<ADirectionalLight>();
    auto* Light=CastChecked<UDirectionalLightComponent>(Sun->GetLightComponent());
    Light->SetMobility(EComponentMobility::Movable);
    Sun->SetActorRotation(FRotator(Hanging?-64:-28,214,0));
    Light->SetAtmosphereSunLight(true);
    Light->SetIntensity(10);
    Light->SetDynamicShadowDistanceMovableLight(Hanging?240:3900);
    Light->SetDynamicShadowCascades(3);
    Light->SetVolumetricScatteringIntensity(2.2);
    Light->SetLightColor(Bench?FLinearColor(.82,.92,1):FLinearColor(1,.79,.5));
    NewObject<USkyAtmosphereComponent>(this)->RegisterComponent();
    auto* Sky=W->SpawnActor<ASkyLight>()->GetLightComponent();
    Sky->SetMobility(EComponentMobility::Movable);
    Sky->SetIntensity(.82);
    Sky->RecaptureSky();
    auto* Fog=NewObject<UExponentialHeightFogComponent>(this);
    Fog->SetFogDensity(.16f);
    Fog->SetStartDistance(260);
    Fog->SetFogHeightFalloff(.055f);
    Fog->SetFogInscatteringColor(FLinearColor(.45,.55,.58));
    Fog->SetVolumetricFog(true);
    Fog->SetVolumetricFogDistance(4300.f);
    Fog->SetVolumetricFogScatteringDistribution(.55f);
    Fog->RegisterComponent();
    Shapes[0]=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Cube.Cube"));
    Shapes[1]=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
    Shapes[2]=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Sphere.Sphere"));
    Shapes[3]=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Cone.Cone"));
    auto* Base=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    for(auto Color:{TEXT("151A1E"),TEXT("242B2D"),TEXT("A1A29E"),TEXT("D53715"),TEXT("EEE7DA"),TEXT("FF8815")}){
        auto* M=UMaterialInstanceDynamic::Create(Base,this);
        M->SetVectorParameterValue(TEXT("Color"),FLinearColor::FromSRGBColor(FColor::FromHex(Color)));
        Paint.Add(Color,M);
    }
    auto add=[&](FString Name,int Link){
        FString Key=Name.EndsWith(TEXT("White"))?TEXT("EEE7DA"):Name==TEXT("Red")?TEXT("D53715"):
            Name==TEXT("Alloy")?TEXT("A1A29E"):Name==TEXT("Carbon")?TEXT("242B2D"):TEXT("151A1E");
        auto* C=Part(0,*Key);
        C->SetStaticMesh(ReadGeo(Name,Paint[Key]));
        RigParts.Add(C);
        Links.Add(Link);
    };
    if(Hanging){
        auto Place=[&](int Shape,const TCHAR* Color,FVector Center,FVector Size){
            auto* C=Part(Shape,Color);
            C->SetWorldTransform(FTransform(FQuat::Identity,Center,Size/100.));
        };
        Place(0,TEXT("242B2D"),{15,0,-2},{300,300,4});
        Place(0,TEXT("151A1E"),{-5,0,36},{34,34,2.7});
        Place(0,TEXT("A1A29E"),{-5,0,34.6},{34,34,.45});
        Place(1,TEXT("151A1E"),{0,0,33.8},{12,12,1.3});
        for(int i=0;i<Contact.count;i++){
            const auto& Mat=Contact.balls[i].mat;
            const TCHAR* Color=Mat.stiffness<200?TEXT("FF8815"):Mat.friction<.1?TEXT("A1A29E"):TEXT("D53715");
            Pods.Add(Part(2,Color));
        }
    }else if(Bench){
        auto Place=[&](int Shape,const TCHAR* Color,FVector Center,FVector Size){
            auto* C=Part(Shape,Color);
            C->SetWorldTransform(FTransform(FQuat::Identity,Center,Size/100.));
            return C;
        };
        Place(0,TEXT("242B2D"),{15,0,-2},{200,200,4});
        Place(1,TEXT("151A1E"),{0,0,1.75},{13,13,3.5});
        Place(1,TEXT("A1A29E"),{0,0,3.35},{12,12,.3});
        if(Arducam){
            add(TEXT("B0033Mount"),4);
            add(TEXT("B0033Camera"),4);
            add(TEXT("B0033Hardware"),4);
            Pins={{23.7,-8.4,3.5},{25.1,0,3.5},{23.7,8.4,3.5}};
        }else Pins={{23,-15,3.5},{31,0,3.5},{23,15,3.5}};
        for(auto Pin:Pins){
            Place(1,TEXT("151A1E"),{Pin.X,Pin.Y,.8},{8,8,1.6});
            Place(1,TEXT("A1A29E"),{Pin.X,Pin.Y,1.7},{7,7,.2});
            Pods.Add(Place(2,TEXT("FF8815"),Pin,{3.4,3.4,3.4}));
        }
    }else{
        BuildForest();
        for(auto N:{TEXT("Carbon"),TEXT("Red"),TEXT("Alloy"),TEXT("Black"),TEXT("White")})add(N,0);
    }
    for(int j=3;j<=8;j++){
        add(FString::Printf(TEXT("Arm%dWhite"),j),j-3);
        if(j<8)add(FString::Printf(TEXT("Arm%dBlack"),j),j-3);
    }
    if(!Bench)for(int j=0;j<6;j++)RigParts.Add(Part(0,TEXT("151A1E")));
}

void AForestMode::BuildForest(){
    auto* Opaque=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Forest.Forest"));
    auto* Cutout=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Foliage.Foliage"));
    TMap<FString,UInstancedStaticMeshComponent*> Groups;
    auto batch=[&](const TCHAR* Name,const TCHAR* Skin,bool Leaf=false){
        auto*& M=Paint.FindOrAdd(Skin);
        if(!M){
            M=UMaterialInstanceDynamic::Create(Leaf?Cutout:Opaque,this);
            FString Root=FString(TEXT("/Game/Surfaces/"))+Skin;
            auto* Diffuse=LoadObject<UTexture2D>(nullptr,*(Root+TEXT(".")+Skin));
            M->SetTextureParameterValue(TEXT("Albedo"),Diffuse);
            if(!Leaf){
                auto* Detail=LoadObject<UTexture2D>(nullptr,*(Root+TEXT("N.")+Skin+TEXT("N")));
                M->SetTextureParameterValue(TEXT("Detail"),Detail);
            }
        }
        auto* C=NewObject<UInstancedStaticMeshComponent>(this);
        C->SetStaticMesh(ReadGeo(Name,M));
        C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        C->SetCanEverAffectNavigation(false);
        C->RegisterComponent();
        Groups.Add(Name,C);
        return C;
    };
    batch(TEXT("Floor"),TEXT("Soil"))->AddInstance(FTransform::Identity);
    auto* Tree=batch(TEXT("Trunk"),TEXT("Bark"));
    auto* Canopy=batch(TEXT("Branches"),TEXT("Needles"),true);
    auto* Fern=batch(TEXT("Fern"),TEXT("Fern"),true);
    auto* Stone=batch(TEXT("Rock"),TEXT("Rock"));
    auto* Log=batch(TEXT("Log"),TEXT("Bark"));
    auto* Stump=batch(TEXT("Stump"),TEXT("Stump"));
    Canopy->SetCastShadow(false);
    Stump->SetCullDistances(950,1450);
    Fern->SetCullDistances(850,1600);
    Stone->SetCullDistances(1800,2500);
    Canopy->SetCullDistances(1900,2900);
    Tree->SetCullDistances(3000,4300);
    FRandomStream Rand(641);
    auto r=[&](double Lo,double Hi){return double(Rand.FRandRange(Lo,Hi));};
    auto path=[](double x){return 310*sin(x*.0021)+120*sin(x*.0039);};
    Pins={{16,24,143},{640,370,196},{1340,5,98},{2110,-175,222},{2960,-140,162},{3730,417,242},{4710,-165,125}};
    for(int i=-6;i<23;i++) for(int j=-11;j<=11;j++){
        double x=i*303+r(-116,116),y=j*282+r(-94,94);
        if(FMath::Abs(y-path(x))<212 || (x<240 && FMath::Abs(y)<360))continue;
        bool Clear=true;
        for(auto P:Pins) if(FVector::Dist2D(FVector(x,y,0),P)<215) Clear=false;
        if(!Clear) continue;
        // Leave a clear corridor between successive pickup stands.
        for(int k=1;k<Pins.Num();k++){
            auto Delta=Pins[k]-Pins[k-1];
            auto From=FVector(x,y,0)-Pins[k-1];
            double Along=FMath::Clamp((From.X*Delta.X+From.Y*Delta.Y)/Delta.SizeSquared2D(),0.,1.);
            if((From-Delta*Along).Size2D()<168)Clear=false;
        }
        if(!Clear)continue;
        double s=r(.28,1.12),h=r(.75,1.35);
        FTransform Pose(FRotator(0,r(0,360),0),FVector(x,y,-15),FVector(s,s,h));
        Tree->AddInstance(Pose);
        if((i+j)%3!=0)Canopy->AddInstance(Pose);
        Obstacles.Add(FVector4(x,y,1600,32*s));
        if(FMath::Abs(y)<1400){
            if((i+j)%5==1)Canopy->AddInstance(FTransform(FRotator(0,r(0,360),0),FVector(x,y,-40),FVector(s*.85,s*.85,h*.85)));
            if((i+j)%3==0)Stump->AddInstance(FTransform(Pose.GetRotation(),FVector(x,y,-11),FVector(s)));
        }
    }
    for(int j=0;j<1040;j++){
        double x=r(-700,5900),y=r(-1250,1250),off=FMath::Abs(y-path(x));
        if(off<124) continue;
        double s=r(.34,1.7);
        FRotator Angle(0,r(0,360),0);
        if(j%13==0 && off>215){
            Stone->AddInstance(FTransform(Angle,FVector(x,y,-13),FVector(.42*s)));
            Obstacles.Add(FVector4(x,y,32*s,44*s));
        }else{
            Fern->AddInstance(FTransform(Angle,FVector(x,y,-3),FVector(s)));
        }
    }
    for(int i=0;i<1750;i++){
        double x=r(-650,5650),y=path(x)+r(-730,730);
        double s=r(.13,.65);
        if(FMath::Abs(y-path(x))<103)continue;
        Fern->AddInstance(FTransform(FRotator(0,r(0,360),0),FVector(x,y,-1),FVector(s)));
        if(i%8==1){
            Stone->AddInstance(FTransform(FRotator(0,r(0,360),0),FVector(x,y,-3),FVector(.15*s)));
        }
    }
    for(FVector Pin:Pins){
        double H=Pin.Z-8;
        Log->AddInstance(FTransform(FQuat::Identity,FVector(Pin.X,Pin.Y,-4),FVector(.72,.72,H/144)));
        Stump->AddInstance(FTransform(FQuat::Identity,Pin-FVector(0,0,23),FVector(.37)));
        Obstacles.Add(FVector4(Pin.X,Pin.Y,H,16));
        auto* Pod=Part(1,TEXT("FF8815"));
        Pod->SetWorldTransform(FTransform(FQuat::Identity,Pin,FVector(.102,.102,.15)));
        Pod->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
        Pod->SetCollisionResponseToAllChannels(ECR_Ignore);
        Pod->SetCollisionResponseToChannel(ECC_Visibility,ECR_Block);
        Pods.Add(Pod);
        for(double Z:{-7.,5.,7.5}){
            auto* Rim=Part(1,Z==5.?TEXT("EEE7DA"):TEXT("151A1E"));
            Rim->SetWorldTransform(FTransform(FQuat::Identity,Pin+FVector(0,0,Z),FVector(.106,.106,.012)));
            Rim->AttachToComponent(Pod,FAttachmentTransformRules::KeepWorldTransform);
        }
        auto* Lamp=NewObject<UPointLightComponent>(this);
        Lamp->SetMobility(EComponentMobility::Movable);
        Lamp->SetIntensity(15);
        Lamp->SetAttenuationRadius(40);
        Lamp->SetLightColor(FLinearColor(1,.22,.02));
        Lamp->SetCastShadows(false);
        Lamp->SetWorldLocation(Pin+FVector(-9,0,3));
        Lamp->RegisterComponent();
        Lamp->AttachToComponent(Pod,FAttachmentTransformRules::KeepWorldTransform);
    }
}
