// Play Mode, original Chocolat with the repository's default work-motion.json.
using MyBot.WorkScene;
var loader = UnityEngine.Object.FindFirstObjectByType<WorkAvatarLoader>();
var session = loader.session;
await Wait.Until(() => loader.Avatar && loader.Avatar.GetComponent<AvatarWorkMotion>().HasClip("idle"), timeoutMs:30000);
var motion = loader.Avatar.GetComponent<AvatarWorkMotion>();
var animator = loader.Avatar.GetComponent<Animator>();
var bones = new[]{HumanBodyBones.Head, HumanBodyBones.Chest, HumanBodyBones.LeftEye,
    HumanBodyBones.LeftShoulder, HumanBodyBones.LeftLowerArm, HumanBodyBones.RightLowerArm};
var observed = bones.Select(b => animator.GetBoneTransform(b)).ToArray();
var keys = UnityEngine.Object.FindObjectsByType<Renderer>(FindObjectsSortMode.None).Where(x => x.name=="HolographicKey").ToArray();
var block = new MaterialPropertyBlock();
var lit = new HashSet<int>();
var original = session.Current;
var reduced = motion.reduceMotion;
async Task Frame() {
    int before = Time.frameCount;
    await Wait.Until(() => Time.frameCount > before, timeoutMs:3000, pollMs:0);
}
try {
    motion.reduceMotion = false;
    session.ReceiveTaskState("{\"status\":\"planning\"}");
    await Task.Delay(1300);
    var initial = observed.Select(b => b.localRotation).ToArray();
    session.ReceiveTaskState("{\"status\":\"running\"}");
    var angles = new float[bones.Length];
    var start = Time.time;
    while (Time.time - start < 6.9f) {
        await Frame();
        for(int i=0; i<angles.Length; ++i)
            angles[i]=Mathf.Max(angles[i],Quaternion.Angle(initial[i],observed[i].localRotation));
        for(int i=0; i<keys.Length; ++i) {
            keys[i].GetPropertyBlock(block);
            if(block.GetColor("_BaseColor").g > .8f) lit.Add(i);
        }
    }
    motion.reduceMotion = true;
    await Task.Delay(1800);
    var still = observed.Select(b => b.localRotation).ToArray();
    await Task.Delay(600);
    float drift = observed.Select((b,i) => Quaternion.Angle(still[i], b.localRotation)).Max();
    string result = string.Join(" ",bones.Select((b,i)=>b+"="+angles[i].ToString("F2")))+" keys="+lit.Count+" reducedMotionDelta="+drift;
    if(angles[0]<5 || angles[1]<1 || angles[2]<1 || angles[3]<1 || angles[4]<10 || angles[5]<10 || lit.Count<3 || drift>.3f)
        throw new Exception(result);
    return result;
}
finally {
    motion.reduceMotion = reduced;
    session.ReceiveTaskState(JsonUtility.ToJson(original));
}
