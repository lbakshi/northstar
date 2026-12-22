using UnrealBuildTool;
public class Canopy : ModuleRules
{
    public Canopy(ReadOnlyTargetRules target) : base(target)
    {
        PCHUsage=PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[]{"Core","CoreUObject","Engine","InputCore","MeshConversion","MeshDescription","StaticMeshDescription","Slate","SlateCore","RHI","RenderCore"});
    }
}
