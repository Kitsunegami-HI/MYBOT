var loader=UnityEngine.Object.FindFirstObjectByType<MyBot.WorkScene.WorkAvatarLoader>();
var session=UnityEngine.Object.FindFirstObjectByType<MyBot.WorkScene.WorkSession>();
var before=Time.frameCount;
await System.Threading.Tasks.Task.Delay(1000);
return new { frames=Time.frameCount-before, frame=Time.frameCount, avatar=loader?.LoadMessage,
    loaded=loader&&loader.Avatar, activity=session?.Activity,
    renderers=UnityEngine.Object.FindObjectsByType<Renderer>(FindObjectsSortMode.None).Length };
