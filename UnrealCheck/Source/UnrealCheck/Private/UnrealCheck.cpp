#include "CoreMinimal.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "AssetRegistry/AssetData.h"
#include "Editor.h"
#include "EdGraph/EdGraph.h"
#include "EdGraph/EdGraphNode.h"
#include "EdGraph/EdGraphPin.h"
#include "Engine/Blueprint.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Framework/Commands/UIAction.h"
#include "Logging/MessageLog.h"
#include "HAL/FileManager.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Logging/TokenizedMessage.h"
#include "Materials/MaterialInstance.h"
#include "MessageLogModule.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/ScopedSlowTask.h"
#include "Modules/ModuleManager.h"
#include "PhysicsEngine/BodySetup.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Subsystems/AssetEditorSubsystem.h"
#include "ToolMenus.h"
#include "UObject/UObjectIterator.h"

#define LOCTEXT_NAMESPACE "UnrealCheck"
namespace
{
const FName LogName(TEXT("UnrealCheck"));

void Finding(FMessageLog& Log, UObject* Asset, const FString& Reason)
{
    TSoftObjectPtr<UObject> Target(Asset);
    Log.Warning(FText::FromString(Asset->GetPathName() + TEXT(" — ") + Reason))->AddToken(
        FActionToken::Create(LOCTEXT("Open", "Open asset"), LOCTEXT("Jump", "Open this asset in its editor"),
        FOnActionTokenExecuted::CreateLambda([Target]()
        {
            if (GEditor)
            {
                if (UObject* Object = Target.LoadSynchronous())
                {
                    GEditor->GetEditorSubsystem<UAssetEditorSubsystem>()->OpenEditorForAsset(Object);
                }
            }
        })));
}

void InspectBlueprint(FMessageLog& Log, UBlueprint* BP)
{
    if (BP->Status == BS_Error)
    {
        Finding(Log, BP, TEXT("Blueprint compiler errors"));
    }
    TArray<UEdGraph*> Graphs;
    BP->GetAllGraphs(Graphs);
    for (UEdGraph* Graph : Graphs)
    {
        if (!Graph) continue;
        for (UEdGraphNode* Node : Graph->Nodes)
        {
            if (!Node) continue;
            bool bConnected = false;
            bool bOrphan = false;
            bool bExec = false;
            for (const UEdGraphPin* Pin : Node->Pins)
            {
                if (!Pin) continue;
                bConnected |= Pin->LinkedTo.Num() > 0;
                bOrphan |= Pin->bOrphanedPin;
                bExec |= Pin->PinType.PinCategory == FName(TEXT("exec"));
            }
            if (bOrphan || (bExec && !bConnected))
            {
                Finding(Log, BP, Graph->GetName() + TEXT(" / ") + Node->GetNodeTitle(ENodeTitleType::ListView).ToString()
                    + (bOrphan ? TEXT(" — orphaned pin") : TEXT(" — isolated execution node")));
            }
        }
    }
}

void BeforePlay(bool)
{
    FMessageLog Log(LogName);
    for (TObjectIterator<UBlueprint> It; It; ++It)
    {
        if (It->IsAsset() && It->GetPathName().StartsWith(TEXT("/Game/")))
        {
            InspectBlueprint(Log, *It);
        }
    }
    Log.Notify(LOCTEXT("Review", "Review Unreal Check findings"), EMessageSeverity::Info);
}

void Scan()
{
    FMessageLog Log(LogName);
    Log.NewPage(LOCTEXT("Scan", "Project scan"));
    IAssetRegistry& Registry = FModuleManager::LoadModuleChecked<FAssetRegistryModule>("AssetRegistry").Get();
    if (Registry.IsLoadingAssets())
    {
        Log.Warning(LOCTEXT("Wait", "Asset Registry is still loading. Retry after indexing."));
        Log.Open();
        return;
    }
    TArray<FAssetData> Items;
    Registry.GetAssetsByPath(FName(TEXT("/Game")), Items, true);
    FScopedSlowTask Progress(Items.Num(), LOCTEXT("Reading", "Unreal Check — inspecting project assets"));
    Progress.MakeDialog(true);
    TArray<TSharedPtr<FJsonValue>> Rows;
    for (const FAssetData& Data : Items)
    {
        if (Progress.ShouldCancel()) return;
        Progress.EnterProgressFrame(1.f, FText::FromName(Data.AssetName));
        const FName Class = Data.AssetClassPath.GetAssetName();
        const FString Type = Class.ToString();
        if (Type != TEXT("StaticMesh") && Type != TEXT("Texture2D") &&
            Type != TEXT("MaterialInstanceConstant") && !Type.EndsWith(TEXT("Blueprint"))) continue;
        UObject* Asset = Data.GetAsset();
        if (!Asset)
        {
            Log.Warning(FText::FromString(TEXT("Could not load ") + Data.PackageName.ToString()));
            continue;
        }
        TArray<FName> Refs;
        Registry.GetReferencers(Data.PackageName, Refs, UE::AssetRegistry::EDependencyCategory::Package,
                                UE::AssetRegistry::FDependencyQuery());
        TSharedRef<FJsonObject> Row = MakeShared<FJsonObject>();
        Row->SetStringField(TEXT("path"), Data.PackageName.ToString());
        Row->SetStringField(TEXT("type"), Type);
        Row->SetNumberField(TEXT("referencers"), Refs.Num());
        if (UBlueprint* BP = Cast<UBlueprint>(Asset))
        {
            InspectBlueprint(Log, BP);
        }
        if (UStaticMesh* Mesh = Cast<UStaticMesh>(Asset))
        {
            const UBodySetup* Body = Mesh->GetBodySetup();
            const bool bCollision = Body && (Body->AggGeom.GetElementCount() > 0 ||
                                             Body->CollisionTraceFlag == CTF_UseComplexAsSimple);
            Row->SetBoolField(TEXT("collision"), bCollision);
            Row->SetBoolField(TEXT("nanite"), Mesh->IsNaniteEnabled());
            Row->SetNumberField(TEXT("lods"), Mesh->GetNumLODs());
            Row->SetNumberField(TEXT("triangles"), Mesh->GetNumLODs() ? Mesh->GetNumTriangles(0) : 0);
            Row->SetBoolField(TEXT("degenerateBounds"), Mesh->GetBounds().BoxExtent.GetMin() <= KINDA_SMALL_NUMBER);
            if (!bCollision) Finding(Log, Asset, TEXT("Check simple collision or complex-as-simple settings"));
        }
        if (UTexture2D* Texture = Cast<UTexture2D>(Asset))
        {
            Row->SetNumberField(TEXT("width"), Texture->GetSizeX());
            Row->SetNumberField(TEXT("height"), Texture->GetSizeY());
            if (FMath::Max(Texture->GetSizeX(), Texture->GetSizeY()) > 4096)
                Finding(Log, Asset, TEXT("Texture dimension exceeds 4096"));
        }
        if (UMaterialInstance* MI = Cast<UMaterialInstance>(Asset))
        {
            if (MI->Parent) Row->SetStringField(TEXT("materialParent"), MI->Parent->GetPathName());
        }
        Rows.Add(MakeShared<FJsonValueObject>(Row));
    }
    FString Json;
    const FString Folder = FPaths::ProjectSavedDir() / TEXT("UnrealCheck");
    IFileManager::Get().MakeDirectory(*Folder, true);
    const FString File = Folder / TEXT("assets.json");
    if (FJsonSerializer::Serialize(Rows, TJsonWriterFactory<>::Create(&Json)) &&
        FFileHelper::SaveStringToFile(Json, *File, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
        Log.Info(FText::FromString(TEXT("Exported ") + File));
    else
        Log.Error(LOCTEXT("WriteError", "Could not write asset inventory"));
    Log.Open(EMessageSeverity::Info, true);
}
}

class FUnrealCheckModule final : public IModuleInterface
{
    FDelegateHandle PlayHandle;
    void RegisterMenu()
    {
        FToolMenuOwnerScoped Owner(this);
        UToolMenu* Menu = UToolMenus::Get()->ExtendMenu("LevelEditor.MainMenu.Tools");
        FToolMenuSection& Section = Menu->FindOrAddSection("UnrealCheck");
        Section.AddMenuEntry("UnrealCheckScan", LOCTEXT("Title", "Unreal Check — Scan Project"),
            LOCTEXT("Description", "Review assets and Blueprint graphs before packaging"),
            FSlateIcon(), FUIAction(FExecuteAction::CreateStatic(&Scan)));
    }

public:
    virtual void StartupModule() override
    {
        if (IsRunningCommandlet()) return;
        FModuleManager::LoadModuleChecked<FMessageLogModule>("MessageLog").RegisterLogListing(
            LogName, LOCTEXT("Log", "Unreal Check"));
        UToolMenus::RegisterStartupCallback(FSimpleMulticastDelegate::FDelegate::CreateRaw(
            this, &FUnrealCheckModule::RegisterMenu));
        PlayHandle = FEditorDelegates::PreBeginPIE.AddStatic(&BeforePlay);
    }

    virtual void ShutdownModule() override
    {
        if (IsRunningCommandlet()) return;
        FEditorDelegates::PreBeginPIE.Remove(PlayHandle);
        UToolMenus::UnRegisterStartupCallback(this);
        UToolMenus::UnregisterOwner(this);
        if (FModuleManager::Get().IsModuleLoaded("MessageLog"))
            FModuleManager::GetModuleChecked<FMessageLogModule>("MessageLog").UnregisterLogListing(LogName);
    }
};
IMPLEMENT_MODULE(FUnrealCheckModule, UnrealCheck)
#undef LOCTEXT_NAMESPACE
