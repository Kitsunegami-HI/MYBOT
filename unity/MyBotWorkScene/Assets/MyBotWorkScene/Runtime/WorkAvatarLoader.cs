using System;
using System.IO;
using System.Threading;
using UniGLTF;
using UniVRM10;
using UnityEngine;
using UnityEngine.Networking;
using System.Threading.Tasks;

namespace MyBot.WorkScene
{
    public sealed class WorkAvatarLoader : MonoBehaviour
    {
        public WorkSession session;
        public string modelFile="Chocolat.vrm";
        public bool reduceMotion;
        public string LoadMessage { get; private set; }="准备载入原版 Chocolat";
        public Vrm10Instance Avatar { get; private set; }
        CancellationTokenSource cancellation;
        async void Start()
        {
            cancellation=new CancellationTokenSource();
            try
            {
                string path=Path.Combine(Application.streamingAssetsPath,modelFile);
#if UNITY_WEBGL && !UNITY_EDITOR
                var page = new Uri(Application.absoluteURL);
                string modelPath = "/static/vrm/Chocolat.vrm";
                foreach(var part in page.Query.TrimStart('?').Split('&'))
                    if(part.StartsWith("model=")) modelPath=Uri.UnescapeDataString(part.Substring(6));
                var modelUrl = new Uri(page, modelPath);
                if(modelUrl.GetLeftPart(UriPartial.Authority)!=page.GetLeftPart(UriPartial.Authority)||!modelUrl.AbsolutePath.StartsWith("/static/vrm/",StringComparison.Ordinal))
                    throw new InvalidOperationException("无效的人物模型地址");
                using(var request=UnityWebRequest.Get(modelUrl.AbsoluteUri))
                {
                    request.timeout=60;
                    var operation=request.SendWebRequest();
                    while(!operation.isDone){ cancellation.Token.ThrowIfCancellationRequested(); await Task.Yield(); }
                    if(request.result!=UnityWebRequest.Result.Success)throw new InvalidOperationException("人物文件请求失败");
                    Avatar=await Vrm10.LoadBytesAsync(request.downloadHandler.data,canLoadVrm0X:true,controlRigGenerationOption:ControlRigGenerationOption.None,showMeshes:false,awaitCaller:new RuntimeOnlyNoThreadAwaitCaller(),materialGenerator:new UrpVrm10MaterialDescriptorGenerator(),ct:cancellation.Token);
                }
#else
                if(!File.Exists(path)){LoadMessage="未找到人物文件：请使用本地启动器准备 Chocolat.vrm";return;}
                Avatar=await Vrm10.LoadPathAsync(path,canLoadVrm0X:true,controlRigGenerationOption:ControlRigGenerationOption.None,showMeshes:false,materialGenerator:new UrpVrm10MaterialDescriptorGenerator(),ct:cancellation.Token);
#endif
                if(!this){if(Avatar)Destroy(Avatar.gameObject);return;}
                Avatar.name="Chocolat";
                var animator=Avatar.GetComponent<Animator>();
                if(!animator||!animator.isHuman)throw new InvalidOperationException("人物没有可用的 Humanoid 骨骼");
                var renderers=Avatar.GetComponentsInChildren<Renderer>();
                var bounds=new Bounds();bool first=true;
                foreach(var r in renderers){if(first){bounds=r.bounds;first=false;}else bounds.Encapsulate(r.bounds);}
                float height=bounds.size.y;
                var hips=animator.GetBoneTransform(HumanBodyBones.Hips);
                Vector3 origin=hips?hips.position:bounds.center;
                Avatar.transform.position+=new Vector3(-origin.x,.096f-bounds.min.y,-origin.z);
                Avatar.transform.SetParent(transform,true);
                var runtime=Avatar.GetComponent<RuntimeGltfInstance>();runtime.ShowMeshes();runtime.EnableUpdateWhenOffscreen();
                var motion=Avatar.gameObject.AddComponent<AvatarWorkMotion>();motion.reduceMotion=reduceMotion;motion.Initialize(animator,session,height);
                motion.ApplyBlink=value=>{if(Avatar)Avatar.Runtime.Expression.SetWeight(ExpressionKey.Blink,value);};
                motion.ApplyGaze=(yaw,pitch)=>{if(Avatar)Avatar.Runtime.LookAt.SetYawPitchManually(yaw,pitch);};
                LoadMessage="Chocolat 已就绪";
                await motion.LoadClipsAsync(cancellation.Token);
            }
            catch(OperationCanceledException){}
            catch(Exception error){LoadMessage="人物载入失败："+error.Message;Debug.LogError("[MyBot WorkScene] "+LoadMessage);}
        }
        void OnDestroy(){cancellation?.Cancel();cancellation?.Dispose();if(Avatar)Destroy(Avatar.gameObject);}
    }
}
