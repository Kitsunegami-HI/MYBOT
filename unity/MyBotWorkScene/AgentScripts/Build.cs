using System;
using System.IO;
using System.Linq;
using TMPro;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using MyBot.WorkScene;

public static class Build
{
    const string Root="Assets/MyBotWorkScene/";
    const string Generated=Root+"Generated/";
    static TMP_FontAsset font;
    public static string All()
    {
        Directory.CreateDirectory(Generated);
        Directory.CreateDirectory("Assets/Scenes");
        AssetDatabase.Refresh();
        if(!AssetDatabase.IsValidFolder("Assets/TextMesh Pro")) TMP_PackageResourceImporter.ImportResources(true,false,false);
        font=AssetDatabase.LoadAssetAtPath<TMP_FontAsset>(Generated+"InterfaceFont.asset");
        if(!font)
        {
            var source=AssetDatabase.LoadAssetAtPath<Font>(Root+"Fonts/NotoSansCJKsc-Regular.otf");
            if(!source)throw new Exception("Missing Noto font");
            font=TMP_FontAsset.CreateFontAsset(source);
            font.name="MyBot Chinese";font.isMultiAtlasTexturesEnabled=true;
            AssetDatabase.CreateAsset(font,Generated+"InterfaceFont.asset");
            AssetDatabase.AddObjectToAsset(font.material,font);
            foreach(var texture in font.atlasTextures)AssetDatabase.AddObjectToAsset(texture,font);
        }
        var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        RenderSettings.skybox=null;RenderSettings.ambientMode=AmbientMode.Trilight;
        RenderSettings.ambientSkyColor=WorkPalette.Hex("#5B7C96");
        RenderSettings.ambientEquatorColor=WorkPalette.Hex("#31485B");
        RenderSettings.ambientGroundColor=WorkPalette.Hex("#101A2A");
        RenderSettings.fog=true;RenderSettings.fogMode=FogMode.ExponentialSquared;
        RenderSettings.fogColor=WorkPalette.Background;RenderSettings.fogDensity=.025f;
        var bridgeAsset=AssetDatabase.LoadAssetAtPath<GameObject>(Root+"Environment/SciFiCommandBridge.glb");
        if(bridgeAsset)
        {
        var background=(GameObject)PrefabUtility.InstantiatePrefab(bridgeAsset);
        background.name="CommandBridge_CC0";
        var sourceBounds=new Bounds();bool first=true;
        foreach(var renderer in background.GetComponentsInChildren<Renderer>())
        { if(first){sourceBounds=renderer.bounds;first=false;}else sourceBounds.Encapsulate(renderer.bounds); }
        background.transform.position=Vector3.down*sourceBounds.min.y;
        }
        var controller=new GameObject("MyBotSession");
        var session=controller.AddComponent<WorkSession>();
        var loader=new GameObject("OriginalAvatar").AddComponent<WorkAvatarLoader>();loader.session=session;
        var room=new GameObject("HolographicWorkstation").AddComponent<WorkRoom>();room.session=session;room.architecture=!bridgeAsset;
        room.hull=Material("Hull",WorkPalette.Hull);
        room.edge=Material("Frame",WorkPalette.Frame);
        room.luminous=Unlit("Signal",WorkPalette.Cyan*1.7f);
        room.gridMaterial=Unlit("Grid",WorkPalette.Hex("#18374B"));
        var glass=AssetDatabase.LoadAssetAtPath<Material>(Generated+"Glass.mat");
        if(!glass){glass=new Material(Shader.Find("MyBot/Hologram"));AssetDatabase.CreateAsset(glass,Generated+"Glass.mat");}
        glass.SetColor("_Tint",WorkPalette.Cyan);glass.SetFloat("_Opacity",.07f);glass.SetFloat("_ScanSpeed",.12f);room.glass=glass;
        room.Build();
        foreach(var filter in room.GetComponentsInChildren<MeshFilter>())
            if(filter.sharedMesh&&!EditorUtility.IsPersistent(filter.sharedMesh))
                AssetDatabase.CreateAsset(filter.sharedMesh,AssetDatabase.GenerateUniqueAssetPath(Generated+filter.name+".asset"));
        var cameraObject=new GameObject("Main Camera",typeof(Camera),typeof(AudioListener));cameraObject.tag="MainCamera";
        var camera=cameraObject.GetComponent<Camera>();camera.clearFlags=CameraClearFlags.SolidColor;camera.backgroundColor=WorkPalette.Background;
        camera.fieldOfView=42;camera.nearClipPlane=.03f;camera.farClipPlane=80;camera.allowHDR=true;
        var data=cameraObject.AddComponent<UniversalAdditionalCameraData>();data.renderPostProcessing=true;
        data.antialiasing=AntialiasingMode.FastApproximateAntialiasing;
        var orbit=cameraObject.AddComponent<WorkCamera>();orbit.Wide();
        Light("Key",LightType.Directional,WorkPalette.Hex("#DBE7F2"),1.1f,new Vector3(0,3,2),new Vector3(42,-24,0));
        Light("CoolRim",LightType.Point,WorkPalette.Cyan,2.2f,new Vector3(-1.1f,1.6f,-.7f),Vector3.zero);
        Light("SoftFill",LightType.Point,WorkPalette.Hex("#8FB1F0"),1.3f,new Vector3(1.8f,1.3f,.6f),Vector3.zero);
        var profile=AssetDatabase.LoadAssetAtPath<VolumeProfile>(Generated+"CommandRoomVolume.asset");
        if(!profile)
        {
            profile=ScriptableObject.CreateInstance<VolumeProfile>();AssetDatabase.CreateAsset(profile,Generated+"CommandRoomVolume.asset");
            var bloom=profile.Add<Bloom>(true);bloom.intensity.Override(.26f);bloom.threshold.Override(1.15f);
            var tone=profile.Add<Tonemapping>(true);tone.mode.Override(TonemappingMode.Neutral);
            var vignette=profile.Add<Vignette>(true);vignette.intensity.Override(.18f);
            var colors=profile.Add<ColorAdjustments>(true);colors.contrast.Override(5);colors.saturation.Override(-4);
            foreach(var component in profile.components)AssetDatabase.AddObjectToAsset(component,profile);
        }
        var volume=new GameObject("CommandRoomLighting").AddComponent<Volume>();volume.isGlobal=true;volume.sharedProfile=profile;
        var hud=new GameObject("WorkPanels").AddComponent<WorkHud>();hud.session=session;hud.avatar=loader;hud.orbit=orbit;hud.room=room;
        var left=Panel("MissionPanel",new Vector3(-.98f,1.12f,-.02f),new Vector2(750,480),Quaternion.Euler(0,169,0),glass);
        Label(left,"MISSION / 工作进程",32,new Vector2(32,-25),new Vector2(680,55),WorkPalette.Cyan);
        hud.status=Label(left,"待命",50,new Vector2(32,-85),new Vector2(680,100),WorkPalette.Ice);
        hud.plan=Label(left,"",31,new Vector2(32,-190),new Vector2(680,200),WorkPalette.Muted);
        hud.tools=Label(left,"工具调用  0",26,new Vector2(32,-420),new Vector2(680,40),WorkPalette.Cyan);
        var right=Panel("SystemPanel",new Vector3(1.02f,1.10f,-.12f),new Vector2(700,420),Quaternion.Euler(0,193,0),glass);
        Label(right,"MYBOT / 操作核心",32,new Vector2(30,-24),new Vector2(640,60),WorkPalette.Cyan);
        hud.clock=Label(right,"",50,new Vector2(30,-85),new Vector2(640,100),WorkPalette.Ice);
        hud.connection=Label(right,"",27,new Vector2(30,-200),new Vector2(640,90),WorkPalette.Muted);
        hud.model=Label(right,"",27,new Vector2(30,-320),new Vector2(640,60),WorkPalette.Cyan);
        var main=Canvas("WorkDisplay",new Vector3(0,.93f,.327f),new Vector2(800,250),Quaternion.Euler(8,180,0));
        Label(main,"WORKSPACE / 工作台",23,new Vector2(24,-16),new Vector2(750,40),WorkPalette.Cyan);
        hud.activityLabel=Label(main,"",32,new Vector2(24,-68),new Vector2(750,50),WorkPalette.Ice);
        hud.objective=Label(main,"",27,new Vector2(24,-135),new Vector2(750,95),WorkPalette.Cyan);
        var web=new GameObject("MyBotBridge").AddComponent<WorkWebBridge>();web.session=session;web.avatar=loader;web.orbit=orbit;web.hud=hud;
        IncludeRuntimeShader("VRM10/Universal Render Pipeline/MToon10");
        QualitySettings.vSyncCount=0;QualitySettings.shadowDistance=12;
        PlayerSettings.companyName="MyBot";PlayerSettings.productName="MyBot WorkScene";PlayerSettings.runInBackground=true;
        EditorBuildSettings.scenes=new[]{new EditorBuildSettingsScene("Assets/Scenes/MyBotCore.unity",true)};
        EditorSceneManager.SaveScene(scene,"Assets/Scenes/MyBotCore.unity");
        AssetDatabase.SaveAssets();
        return "Saved MyBotCore: holographic command room, original avatar and task bridge";
    }
    static Material Material(string name,Color color,Color emission=default)
    {
        string path=Generated+name+".mat";
        var result=AssetDatabase.LoadAssetAtPath<Material>(path);
        if(!result){result=new Material(Shader.Find("Universal Render Pipeline/Lit"));AssetDatabase.CreateAsset(result,path);}
        result.SetColor("_BaseColor",color);result.SetFloat("_Smoothness",.36f);result.SetFloat("_Metallic",.35f);
        if(emission.maxColorComponent>0){result.EnableKeyword("_EMISSION");result.SetColor("_EmissionColor",emission);}
        return result;
    }
    static Material Unlit(string name,Color color)
    {
        var result=AssetDatabase.LoadAssetAtPath<Material>(Generated+name+".mat");
        if(!result){result=new Material(Shader.Find("Universal Render Pipeline/Unlit"));AssetDatabase.CreateAsset(result,Generated+name+".mat");}
        result.shader=Shader.Find("Universal Render Pipeline/Unlit");result.SetColor("_BaseColor",color);
        EditorUtility.SetDirty(result);return result;
    }
    static void Light(string name,LightType type,Color color,float intensity,Vector3 position,Vector3 angles)
    {
        var result=new GameObject(name).AddComponent<Light>();result.type=type;result.color=color;result.intensity=intensity;
        result.range=5;result.transform.position=position;result.transform.eulerAngles=angles;
        result.shadows=type==LightType.Directional?LightShadows.Soft:LightShadows.None;
    }
    static RectTransform Canvas(string name,Vector3 position,Vector2 size,Quaternion rotation)
    {
        var go=new GameObject(name,typeof(RectTransform),typeof(UnityEngine.Canvas));
        go.GetComponent<UnityEngine.Canvas>().renderMode=RenderMode.WorldSpace;
        var rect=go.GetComponent<RectTransform>();rect.sizeDelta=size;rect.position=position;rect.rotation=rotation;rect.localScale=Vector3.one*.001f;
        return rect;
    }
    static RectTransform Panel(string name,Vector3 position,Vector2 size,Quaternion rotation,Material material)
    {
        var rect=Canvas(name,position,size,rotation);
        var plate=GameObject.CreatePrimitive(PrimitiveType.Cube);plate.name=name+"Glass";
        plate.transform.SetPositionAndRotation(position,rotation);plate.transform.localScale=new Vector3(size.x*.001f,size.y*.001f,.002f);
        plate.GetComponent<Renderer>().sharedMaterial=material;UnityEngine.Object.DestroyImmediate(plate.GetComponent<Collider>());
        rect.position+=rotation*new Vector3(0,0,-.003f);
        return rect;
    }
    static TMP_Text Label(RectTransform parent,string text,float size,Vector2 position,Vector2 bounds,Color color)
    {
        var go=new GameObject("DisplayText",typeof(RectTransform));go.transform.SetParent(parent,false);
        var rect=go.GetComponent<RectTransform>();rect.anchorMin=rect.anchorMax=new Vector2(0,1);rect.pivot=new Vector2(0,1);
        rect.anchoredPosition=position;rect.sizeDelta=bounds;
        var label=go.AddComponent<TextMeshProUGUI>();label.font=font;label.fontSize=size;label.color=color;label.text=text;
        label.richText=false;label.raycastTarget=false;label.overflowMode=TextOverflowModes.Ellipsis;return label;
    }
    static void IncludeRuntimeShader(string name)
    {
        var shader=Shader.Find(name);if(!shader)throw new Exception("Missing shader: "+name);
        var settings=new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/GraphicsSettings.asset")[0]);
        var array=settings.FindProperty("m_AlwaysIncludedShaders");
        for(int i=0;i<array.arraySize;i++)if(array.GetArrayElementAtIndex(i).objectReferenceValue==shader)return;
        int index=array.arraySize;array.InsertArrayElementAtIndex(index);array.GetArrayElementAtIndex(index).objectReferenceValue=shader;
        settings.ApplyModifiedPropertiesWithoutUndo();
    }
    public static string WebSettings()
    {
        var target=UnityEditor.Build.NamedBuildTarget.WebGL;
        PlayerSettings.WebGL.compressionFormat=WebGLCompressionFormat.Gzip;
        PlayerSettings.WebGL.decompressionFallback=false;PlayerSettings.WebGL.dataCaching=true;
        PlayerSettings.WebGL.exceptionSupport=WebGLExceptionSupport.ExplicitlyThrownExceptionsOnly;
        PlayerSettings.WebGL.initialMemorySize=256;PlayerSettings.WebGL.maximumMemorySize=2048;
        PlayerSettings.SetManagedStrippingLevel(target,ManagedStrippingLevel.Low);
        PlayerSettings.SetIl2CppCodeGeneration(target,UnityEditor.Build.Il2CppCodeGeneration.OptimizeSize);
        PlayerSettings.stripEngineCode=true;PlayerSettings.WebGL.debugSymbolMode=WebGLDebugSymbolMode.Off;
        AssetDatabase.SaveAssets();return "Web: Gzip, native decompression, 256MB initial/2048MB max, exceptions for model loading";
    }
}
