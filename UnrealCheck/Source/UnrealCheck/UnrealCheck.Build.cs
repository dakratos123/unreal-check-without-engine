using UnrealBuildTool;

public class UnrealCheck : ModuleRules
{
    public UnrealCheck(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PrivateDependencyModuleNames.AddRange(new[] {
            "Core", "CoreUObject", "Engine", "UnrealEd", "AssetRegistry", "Json",
            "ToolMenus", "Slate", "SlateCore", "MessageLog", "PhysicsCore"
        });
    }
}
