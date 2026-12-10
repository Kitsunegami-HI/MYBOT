using System;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Rendering;

namespace MyBot.WorkScene
{
    public sealed class WorkWebBridge : MonoBehaviour
    {
        [Serializable] class Command
        {
            public string command,view;
            public bool enabled,configured;
            public WorkTask state;
        }
        public WorkSession session;
        public WorkAvatarLoader avatar;
        public WorkCamera orbit;
        public WorkHud hud;
        bool announced;
#if UNITY_WEBGL && !UNITY_EDITOR
        [DllImport("__Internal")] static extern void MyBotSceneState(string state,string message);
#endif
        void Update()
        {
            if(announced)return;
            if(avatar.Avatar){announced=true;Notify("ready","Unity 场景和人物已就绪");}
            else if(avatar.LoadMessage.StartsWith("人物载入失败")||avatar.LoadMessage.StartsWith("未找到"))
            {announced=true;Notify("error",avatar.LoadMessage);}
        }
        void Notify(string state,string message)
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            MyBotSceneState(state,message);
#endif
        }
        public void ReceiveCommand(string json)
        {
            Command cmd;
            try{cmd=JsonUtility.FromJson<Command>(json);}catch{return;}
            if(cmd==null)return;
            switch(cmd.command)
            {
                case "work-state":
                    if(cmd.state!=null)session.ReceiveTaskState(JsonUtility.ToJson(cmd.state));
                    session.SetExternalConnection(cmd.configured);break;
                case "preview-action": session.SetPreview(cmd.enabled);break;
                case "view": if(cmd.view=="close")orbit.Close();else orbit.Wide();break;
                case "pause": Time.timeScale=cmd.enabled?0:1;OnDemandRendering.renderFrameInterval=cmd.enabled?12:2;break;
                case "reduced-motion":hud.SetReducedMotion(cmd.enabled);break;
            }
        }
    }
}
