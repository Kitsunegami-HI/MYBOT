using System;
using TMPro;
using UnityEngine;

namespace MyBot.WorkScene
{
    public sealed class WorkHud : MonoBehaviour
    {
        public WorkSession session;
        public WorkAvatarLoader avatar;
        public WorkCamera orbit;
        public WorkRoom room;
        public TMP_Text status, objective, connection, model, previewLabel, clock, activityLabel, plan, tools;
        public UnityEngine.UI.Button preview, wide, close, motion, quit;
        public TMP_Text motionLabel;
        bool reduced, closeLayout, stacked;
        Action<bool> positionPanels;
        void Awake()
        {
            if(preview)preview.onClick.AddListener(session.TogglePreview);
            if(wide)wide.onClick.AddListener(orbit.Wide);
            if(close)close.onClick.AddListener(orbit.Close);
            if(motion)motion.onClick.AddListener(ToggleMotion);
            if(quit)quit.onClick.AddListener(() => Application.Quit());
            if (!activityLabel || !objective || !status || !clock) return;
            // Keep the boards in world space so the orbit camera can pass around them.
            var work = activityLabel.rectTransform.parent as RectTransform;
            var mission = status.rectTransform.parent as RectTransform;
            var system = clock.rectTransform.parent.gameObject;
            var systemGlass = GameObject.Find("SystemPanelGlass");
            var workGlass = GameObject.Find("FloatingMainDisplay");
            var missionGlass = GameObject.Find("MissionPanelGlass");
            if (!work || !mission || !workGlass || !missionGlass || !systemGlass) return;
            var facing = Quaternion.Euler(0, WorkCamera.CloseYaw, 0);
            var center = new Vector3(0, 1.045f, .105f);
            positionPanels = PanelPose(work, workGlass.transform, center + facing * Vector3.right * .56f,
                facing * Quaternion.Euler(0, -10, 0), new Vector2(490, 332), .00082f);
            positionPanels += PanelPose(mission, missionGlass.transform, center + facing * Vector3.left * .58f,
                facing * Quaternion.Euler(0, 10, 0), mission.sizeDelta, .00054f);
            var title = (RectTransform)work.GetChild(0);
            positionPanels += LabelPose(title, -23, 42);
            positionPanels += LabelPose(activityLabel.rectTransform, -83, 93);
            positionPanels += LabelPose(objective.rectTransform, -195, 116);
            positionPanels += compact => {
                system.SetActive(!compact);
                systemGlass.SetActive(!compact);
                mission.gameObject.SetActive(!stacked);
                missionGlass.SetActive(!stacked);
                title.gameObject.SetActive(!stacked);
                if (!stacked) return;
                // On portrait displays one short readout fits above the ears.
                var top = new Vector3(0, 1.415f, .105f);
                workGlass.transform.SetPositionAndRotation(top, facing);
                workGlass.transform.localScale = new Vector3(.78f, .155f, .003f);
                work.SetPositionAndRotation(top + facing * Vector3.forward * .004f, facing * Quaternion.Euler(0, 180, 0));
                work.localScale = Vector3.one * .001f;
                work.sizeDelta = new Vector2(780, 155);
                activityLabel.rectTransform.anchoredPosition = new Vector2(24, -14);
                activityLabel.rectTransform.sizeDelta = new Vector2(732, 48);
                objective.rectTransform.anchoredPosition = new Vector2(24, -66);
                objective.rectTransform.sizeDelta = new Vector2(732, 80);
            };
        }
        // Cache the authored layout once. Switching back to wide restores it exactly.
        static Action<bool> PanelPose(RectTransform canvas, Transform glass, Vector3 center,
            Quaternion rotation, Vector2 dimensions, float scale)
        {
            var size = canvas.sizeDelta;
            var textPose = new Pose(canvas.position, canvas.rotation);
            var glassPose = new Pose(glass.position, glass.rotation);
            var textScale = canvas.localScale;
            var glassScale = glass.localScale;
            // Transparent sorting by distance can put the portrait glass over its labels.
            var readout = canvas.GetComponent<Canvas>();
            int order = readout.sortingOrder;
            var renderer = glass.GetComponent<Renderer>();
            var panel = new MaterialPropertyBlock();
            panel.SetFloat("_Readout", 1);
            return compact => {
                readout.sortingOrder = compact ? renderer.sortingOrder + 1 : order;
                renderer.SetPropertyBlock(compact ? panel : null);
                canvas.sizeDelta = compact ? dimensions : size;
                canvas.localScale = compact ? Vector3.one * scale : textScale;
                glass.localScale = compact ? new Vector3(dimensions.x * scale, dimensions.y * scale, glassScale.z) : glassScale;
                glass.SetPositionAndRotation(compact ? center : glassPose.position, compact ? rotation : glassPose.rotation);
                canvas.SetPositionAndRotation(compact ? center + rotation * Vector3.forward * .004f : textPose.position,
                    compact ? rotation * Quaternion.Euler(0, 180, 0) : textPose.rotation);
            };
        }
        static Action<bool> LabelPose(RectTransform label, float top, float height)
        {
            var size = label.sizeDelta;
            var position = label.anchoredPosition;
            return compact => {
                label.sizeDelta = compact ? new Vector2(442, height) : size;
                label.anchoredPosition = compact ? new Vector2(24, top) : position;
            };
        }
        public void SetReducedMotion(bool value)
        {
            reduced=value;
            room.reduceMotion=reduced; avatar.reduceMotion=reduced;
            if(avatar.Avatar)
            {
                var movement=avatar.Avatar.GetComponent<AvatarWorkMotion>();
                if(movement) movement.reduceMotion=reduced;
            }
            if(room.glass)room.glass.SetFloat("_ScanSpeed",reduced?0:.12f);
            if(motionLabel)motionLabel.text=reduced?"动态效果：关":"动态效果：开";
        }
        void ToggleMotion()=>SetReducedMotion(!reduced);
        void Update()
        {
            if(!session)return;
            if (orbit && (orbit.IsClose != closeLayout || orbit.StackPanels != stacked))
            {
                closeLayout = orbit.IsClose;
                stacked = orbit.StackPanels;
                positionPanels?.Invoke(closeLayout);
            }
            var task=session.DisplayTask;
            if(status)status.text=(session.Previewing?"预览 · ":"")+WorkSession.StatusLabel(task.status);
            if(objective)objective.text=WorkScreenText.Line(task.goal,46);
            if(connection)connection.text=session.Previewing?"演示流程 · 不会创建任务":WorkScreenText.Outcome(task,session.ConnectionMessage);
            if(model)model.text=avatar.LoadMessage;
            if(clock)clock.text=DateTime.Now.ToString("HH:mm:ss");
            bool active=session.Current.status=="running"||session.Current.status=="planning"||session.Current.status=="queued"||session.Current.status=="verifying";
            if(preview)preview.interactable=!active;
            if(previewLabel)previewLabel.text=session.Previewing?"停止动作预览":"预览工作动作";
            if(activityLabel)activityLabel.text=WorkScreenText.Line(WorkScreenText.Activity(task),23);
            if(tools)tools.text=session.Previewing?"动作演示 · 无实际工具调用":"工具调用  "+task.tool_calls;
            if(plan)plan.text=WorkScreenText.Plan(task);
        }
    }

    public static class WorkScreenText
    {
        // Remote task text is plain content; prevent TMP rich-text tags and unbounded wrapping.
        public static string Line(string text,int limit)
        {
            text=(text??"").Replace('<','＜').Replace('>','＞').Replace('\r',' ').Replace('\n',' ').Trim();
            return text.Length<=limit?text:text.Substring(0,limit-1)+"…";
        }
        public static string Activity(WorkTask task)
        {
            switch(task.status)
            {
                case "idle": return "等待工作指令";
                case "queued": return "任务已排队，等待开始";
                case "planning": return "正在阅读目标并拆解计划";
                case "completed": return "工作已完成 · 复核通过";
                case "failed": return "执行失败 · 请查看任务记录";
                case "needs_attention": return "需要检查 · 请查看复核结果";
                case "cancelled": return "任务已取消 · 返回待命";
            }
            if(task.events!=null) for(int i=task.events.Length-1;i>=0;i--)
            {
                var item=task.events[i];if(item==null)continue;
                switch(item.kind)
                {
                    case "tool_start": return "正在调用 · "+item.tool;
                    case "tool_result": return (item.ok?"工具已完成 · ":"工具需检查 · ")+item.tool;
                    case "check": return item.ok?"文件检查通过":"文件检查发现问题";
                    case "phase": case "plan": if(!string.IsNullOrEmpty(item.text))return item.text;break;
                }
            }
            return task.status=="verifying"?"正在核对产物与完成条件":"正在执行任务";
        }
        public static string Plan(WorkTask task)
        {
            string phase=task.phase=="planning"?"当前阶段 / 规划":task.phase=="execution"?"当前阶段 / 执行":task.phase=="verification"?"当前阶段 / 复核":task.phase=="finished"?"任务已结束":"等待任务";
            if(task.plan==null||task.plan.Length==0)return phase+"\n"+(task.status=="planning"?"正在生成任务计划…":task.status=="queued"?"等待工作进程接收":task.phase=="finished"?"查看任务记录了解详情":"收到任务后显示工作计划");
            for(int i=0;i<Math.Min(3,task.plan.Length);i++)phase+="\n"+(i+1).ToString("00")+"  "+Line(task.plan[i],17);
            return phase;
        }
        public static string Outcome(WorkTask task,string connection)
        {
            if(task.status=="completed"||task.status=="needs_attention")
            {
                if(task.verification!=null)return (task.verification.passed?"复核通过":"复核需要检查")+"\n"+Line(task.verification.summary,38);
            }
            if((task.status=="failed"||task.status=="needs_attention")&&!string.IsNullOrEmpty(task.error))return "任务已停止\n"+Line(task.error,38);
            return connection;
        }
    }
}
