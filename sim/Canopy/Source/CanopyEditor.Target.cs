using UnrealBuildTool;
public class CanopyEditorTarget : TargetRules
{
    public CanopyEditorTarget(TargetInfo target) : base(target)
    {
        Type=TargetType.Editor;
        DefaultBuildSettings=BuildSettingsVersion.V7;
        IncludeOrderVersion=EngineIncludeOrderVersion.Unreal5_8;
        ExtraModuleNames.Add("Canopy");
    }
}
