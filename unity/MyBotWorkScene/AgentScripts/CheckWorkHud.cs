// Run in Play Mode through script eval --file; never included in the Player.
using MyBot.WorkScene;
var session=UnityEngine.Object.FindFirstObjectByType<WorkSession>();
var hud=UnityEngine.Object.FindFirstObjectByType<WorkHud>();
var bridge=UnityEngine.Object.FindFirstObjectByType<WorkWebBridge>();
if(!session||!hud||!bridge)throw new Exception("Work scene not open");
session.externalState=true;
var checks=new List<string>();
async Task Check(WorkTask task,string activity,string status)
{
    bridge.ReceiveCommand("{\"command\":\"work-state\",\"configured\":true,\"state\":"+JsonUtility.ToJson(task)+"}");
    await Task.Delay(120);
    if(!hud.activityLabel.text.Contains(activity)||hud.status.text!=status)throw new Exception("HUD mismatch: "+hud.activityLabel.text+" / "+hud.status.text);
    Canvas.ForceUpdateCanvases();
    foreach(var text in new[]{hud.status,hud.objective,hud.activityLabel,hud.plan,hud.tools,hud.connection})
        if(text.rectTransform.rect.width<=0||text.rectTransform.rect.height<=0)throw new Exception("Empty HUD rect");
    checks.Add(task.status+":"+activity);
}
try
{
    var board = hud.activityLabel.rectTransform.parent;
    var glass = GameObject.Find("FloatingMainDisplay").transform;
    var widePosition = board.position;
    var wideSize = hud.activityLabel.rectTransform.sizeDelta;
    hud.orbit.Close();
    await Task.Delay(180);
    bool blocked = hud.orbit.StackPanels
        ? board.position.y < 1.35f || hud.status.gameObject.activeInHierarchy
        : board.position.x < .35f || hud.status.rectTransform.parent.position.x > -.35f;
    if (blocked || Vector3.Distance(board.position, glass.position) > .01f)
        throw new Exception("Close layout obstructs gestures or text is detached");
    hud.orbit.Wide();
    await Task.Delay(180);
    if (Vector3.Distance(widePosition,board.position) > .001f ||
        hud.activityLabel.rectTransform.sizeDelta != wideSize || !hud.clock.gameObject.activeInHierarchy)
        throw new Exception("Wide layout was not restored");
    checks.Add("view:close/wide");
    var task=new WorkTask{id="hud-test",status="queued",phase="planning",goal="整理项目文档",plan=Array.Empty<string>()};
    await Check(task,"任务已排队","已排队");
    task.status="planning";await Check(task,"拆解计划","规划中");
    if(!hud.plan.text.Contains("正在生成"))throw new Exception("Missing planning message");
    task.plan=new[]{"读取项目说明","整理工作结果","复核并交付"};task.status="running";task.phase="execution";
    task.events=new[]{new WorkEvent{kind="tool_start",tool="read_file"}};await Check(task,"正在调用 · read_file","执行中");
    if(!hud.plan.text.Contains("读取项目说明"))throw new Exception("Plan not updated");
    task.events=new[]{new WorkEvent{kind="tool_result",tool="read_file",ok=true,text="Large tool output"}};task.tool_calls=1;
    await Check(task,"工具已完成","执行中");
    if(hud.tools.text!="工具调用  1")throw new Exception("Tool count not updated");
    task.events[0].ok=false;await Check(task,"工具需检查","执行中");
    task.status="verifying";task.phase="verification";task.events=new[]{new WorkEvent{kind="check",ok=true}};
    await Check(task,"文件检查通过","复核中");
    task.status="completed";task.phase="finished";task.verification=new WorkVerification{passed=true,summary="文档已生成，检查通过"};
    await Check(task,"工作已完成","已完成");
    if(!hud.connection.text.Contains("文档已生成"))throw new Exception("Verification summary not updated");
    task.status="needs_attention";task.verification.passed=false;task.verification.summary="缺少预期产物";
    await Check(task,"需要检查","需要检查");
    if(!hud.connection.text.Contains("缺少预期产物"))throw new Exception("Missing failure detail");
    task.status="failed";task.error="任务达到时间上限";await Check(task,"执行失败","执行失败");
    if(!hud.connection.text.Contains(task.error))throw new Exception("Missing stop reason");
    task.status="cancelled";await Check(task,"任务已取消","已取消");
    await Check(new WorkTask{status="running",phase="execution",goal="新任务"},"正在执行任务","执行中");
    if(hud.plan.text.Contains("读取项目说明")||hud.activityLabel.text.Contains("read_file"))throw new Exception("Stale task data");
    task=WorkTask.Idle();task.goal="<size=999>plain</size>";
    await Check(task,"等待工作指令","待命");
    if(hud.objective.text.Contains("<"))throw new Exception("TMP markup not escaped");
    session.SetPreview(true);await Task.Delay(150);var reading=hud.status.text;
    await Task.Delay(2200);var typing=hud.status.text;
    await Task.Delay(5000);var checking=hud.status.text;
    if(reading!="预览 · 规划中"||typing!="预览 · 执行中"||checking!="预览 · 复核中")throw new Exception("Preview text not following motions");
    checks.Add("preview:reading/typing/checking");
    return new {passed=checks.Count,checks};
}
finally
{
    session.ReceiveTaskState(JsonUtility.ToJson(WorkTask.Idle()));session.SetPreview(false);session.SetExternalConnection(false);
}
