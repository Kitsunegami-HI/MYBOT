using System;
using System.Collections;
using System.Linq;
using UnityEngine;
using UnityEngine.Networking;

namespace MyBot.WorkScene
{
    [Serializable] public class WorkTask
    {
        public string id, goal, status, phase;
        public string[] plan;
        public int tool_calls;
        public WorkEvent[] events;
        public WorkVerification verification;
        public string error;
        public static WorkTask Idle() => new WorkTask { status = "idle", goal = "等待你的下一个目标", plan = Array.Empty<string>() };
    }
    [Serializable] public class WorkEvent { public string kind, text, tool; public bool ok; }
    [Serializable] public class WorkVerification { public bool passed; public string summary; }
    [Serializable] public class WorkTaskList { public bool enabled, configured; public WorkTask[] tasks; }

    public sealed class WorkSession : MonoBehaviour
    {
        public string endpoint = "http://127.0.0.1:8000";
        public WorkTask Current { get; private set; } = WorkTask.Idle();
        public bool Connected { get; private set; }
        public bool Configured { get; private set; }
        public string ConnectionMessage { get; private set; } = "未连接任务服务";
        public bool Previewing => Time.unscaledTime < previewUntil;
        public WorkTask DisplayTask => Previewing ? PreviewTask(Activity) : Current;
        public event Action StateChanged;
        string adminToken;
        float previewUntil, previewStarted;
        Coroutine polling;
        public bool externalState;
        static readonly WorkTask[] previewTasks = {
            new WorkTask { status="planning", phase="planning", goal="动作演示：阅读需求，整理工作计划", plan=new[]{"阅读任务目标", "操作透明工作台", "检查执行结果"} },
            new WorkTask { status="running", phase="execution", goal="动作演示：在透明工作台上键入与操作", plan=new[]{"阅读任务目标", "操作透明工作台", "检查执行结果"}, events=new[]{new WorkEvent{kind="phase",text="正在演示键入动作"}} },
            new WorkTask { status="verifying", phase="verification", goal="动作演示：查看屏幕，复核工作结果", plan=new[]{"阅读任务目标", "操作透明工作台", "检查执行结果"} }
        };
        static WorkTask PreviewTask(string activity) => previewTasks[activity=="reading"?0:activity=="typing"?1:2];
        public string Activity
        {
            get
            {
                switch (Current.status)
                {
                    case "running": return "typing";
                    case "queued": case "planning": return "reading";
                    case "verifying": return "checking";
                }
                if (!Previewing) return "idle";
                float phase = (Time.unscaledTime - previewStarted) % 9f;
                return phase < 2 ? "reading" : phase < 7 ? "typing" : "checking";
            }
        }
        void Awake()
        {
            Application.runInBackground = true;
#if UNITY_WEBGL && !UNITY_EDITOR
            Application.targetFrameRate = -1;
            externalState = true;
#else
            Application.targetFrameRate = 30;
#endif
            endpoint = Environment.GetEnvironmentVariable("MYBOT_SCENE_URL") ?? endpoint;
            adminToken = Environment.GetEnvironmentVariable("MYBOT_ADMIN_TOKEN");
        }
        void OnEnable() => polling = StartCoroutine(Poll());
        void OnDisable() { if (polling != null) StopCoroutine(polling); }
        public void TogglePreview()
        {
            SetPreview(!Previewing);
        }
        public void SetPreview(bool enabled)
        {
            if (new[] { "running", "queued", "planning", "verifying" }.Contains(Current.status)) return;
            if (!enabled) previewUntil = 0;
            else if(!Previewing) { previewStarted = Time.unscaledTime; previewUntil = previewStarted + 18; }
            StateChanged?.Invoke();
        }
        public void SetExternalConnection(bool configured)
        {
            Connected = true; Configured = configured;
            ConnectionMessage = configured ? "MyBot 已连接 · 子 AI 已就绪" : "MyBot 已连接 · 等待配置子 AI";
        }
        public void ReceiveTaskState(string json)
        {
            WorkTask task;
            try { task = JsonUtility.FromJson<WorkTask>(json); } catch { return; }
            if (task == null || !new[] { "idle", "queued", "planning", "running", "verifying", "completed", "needs_attention", "failed", "cancelled" }.Contains(task.status)) return;
            task.goal = (task.goal ?? "").Substring(0, Math.Min(6000, (task.goal ?? "").Length));
            Current = task;
            if (new[] { "queued", "planning", "running", "verifying" }.Contains(task.status)) previewUntil = 0;
            StateChanged?.Invoke();
        }
        IEnumerator Poll()
        {
            while (true)
            {
                if(externalState) { yield return new WaitForSecondsRealtime(3); continue; }
#if !UNITY_WEBGL || UNITY_EDITOR
                if (string.IsNullOrEmpty(adminToken))
                {
                    ConnectionMessage = "未连接 MyBot · 可以预览工作动作";
                    StateChanged?.Invoke(); yield return new WaitForSecondsRealtime(3); continue;
                }
#endif
                using (var request = UnityWebRequest.Get(endpoint.TrimEnd('/') + "/api/work/tasks"))
                {
                    request.timeout = 8;
                    if (!string.IsNullOrEmpty(adminToken)) request.SetRequestHeader("X-MyBot-Token", adminToken);
                    yield return request.SendWebRequest();
                    Connected = request.result == UnityWebRequest.Result.Success;
                    if (Connected)
                    {
                        WorkTaskList list = null;
                        try { list = JsonUtility.FromJson<WorkTaskList>(request.downloadHandler.text); } catch { }
                        if (list != null)
                        {
                            Configured = list.enabled && list.configured;
                            var tasks = list.tasks ?? Array.Empty<WorkTask>();
                            var active = tasks.FirstOrDefault(t => new[] { "queued", "planning", "running", "verifying" }.Contains(t.status));
                            Current = active ?? tasks.FirstOrDefault() ?? WorkTask.Idle();
                            if (active != null) previewUntil = 0;
                            ConnectionMessage = Configured ? "MyBot 已连接 · 子 AI 已就绪" : "MyBot 已连接 · 等待配置子 AI";
                            // The list endpoint contains summaries; fetch the selected task's live events and plan.
                            if (!string.IsNullOrEmpty(Current.id))
                            {
                                using (var detail = UnityWebRequest.Get(endpoint.TrimEnd('/') + "/api/work/tasks/" + UnityWebRequest.EscapeURL(Current.id)))
                                {
                                    detail.timeout = 8;
                                    if (!string.IsNullOrEmpty(adminToken)) detail.SetRequestHeader("X-MyBot-Token", adminToken);
                                    yield return detail.SendWebRequest();
                                    if (detail.result == UnityWebRequest.Result.Success && !externalState) ReceiveTaskState(detail.downloadHandler.text);
                                }
                            }
                        }
                    }
                    else ConnectionMessage = request.responseCode == 401 ? "管理会话无效，请通过本地启动器连接" : "任务服务暂时不可用";
                    StateChanged?.Invoke();
                }
                yield return new WaitForSecondsRealtime(1.5f);
            }
        }
        public static string StatusLabel(string value)
        {
            switch (value)
            {
                case "queued": return "已排队"; case "planning": return "规划中";
                case "running": return "执行中"; case "verifying": return "复核中";
                case "completed": return "已完成"; case "failed": return "执行失败";
                case "needs_attention": return "需要检查"; case "cancelled": return "已取消";
                default: return "待命";
            }
        }
    }
}
