// Run in Play Mode. Inspect actual rendered skeleton state after the rig/VRM frame update.
using MyBot.WorkScene;
using UnityEngine.Animations.Rigging;
var loader=UnityEngine.Object.FindFirstObjectByType<WorkAvatarLoader>();
var session=UnityEngine.Object.FindFirstObjectByType<WorkSession>();
await Wait.Until(()=>loader.Avatar&&loader.Avatar.GetComponent<AvatarWorkMotion>().RigReady,timeoutMs:60000);
var motion=loader.Avatar.GetComponent<AvatarWorkMotion>();
var animator=loader.Avatar.GetComponent<Animator>();
var constraints=loader.Avatar.GetComponentsInChildren<TwoBoneIKConstraint>();
if(constraints.Length!=2||constraints.Any(c=>!c.data.target||!c.data.hint||c.data.targetRotationWeight!=1))throw new Exception("Incomplete IK binding");
session.externalState=true;
var fingerBones=new List<Transform>();
foreach(var side in new[]{"Left","Right"})foreach(var finger in new[]{"Thumb","Index","Middle","Ring","Little"})foreach(var joint in new[]{"Proximal","Intermediate","Distal"})
{
    var bone=animator.GetBoneTransform((HumanBodyBones)Enum.Parse(typeof(HumanBodyBones),side+finger+joint));if(bone)fingerBones.Add(bone);
}
if(fingerBones.Count!=30)throw new Exception("Original model must bind all 30 finger joints");
try
{
    session.ReceiveTaskState("{\"status\":\"idle\"}");await Task.Delay(2200);
    var restHands=constraints.Select(c=>c.data.tip.position).ToArray();
    var foot=animator.GetBoneTransform(HumanBodyBones.LeftFoot);var footRest=foot.position;
    if(footRest.y<.1f||footRest.y>.22f)throw new Exception("Standing pose height changed");
    session.ReceiveTaskState("{\"status\":\"running\"}");await Task.Delay(2200);
    var initial=fingerBones.Select(b=>b.localRotation).ToArray();var ranges=new float[initial.Length];
    var palms=constraints.Select(c=>c.data.tip.rotation).ToArray();var palmRanges=new float[2];
    float maxTargetError=0,maxFootDrift=0,maxPalmSpeed=0,maxPalmAngularSpeed=0;
    // The eval continuations run in Update, before this frame's LateUpdate IK.
    // The rendered bones belong to the previous frame, including its timestep.
    double PoseTime() => Time.timeAsDouble - Time.deltaTime;
    var previous=constraints.Select(c=>c.data.tip.position).ToArray();var previousRot=constraints.Select(c=>c.data.tip.rotation).ToArray();double previousTime=PoseTime();
    for(int frame=0;frame<160;frame++)
    {
        var before=Time.frameCount;await Wait.Until(()=>Time.frameCount>before,timeoutMs:3000,pollMs:0);
        double now=PoseTime();
        float dt=(float)(now-previousTime);
        for(int j=0;j<fingerBones.Count;j++)ranges[j]=Mathf.Max(ranges[j],Quaternion.Angle(initial[j],fingerBones[j].localRotation));
        for(int hand=0;hand<2;hand++)
        {
            var bone=constraints[hand].data.tip;palmRanges[hand]=Mathf.Max(palmRanges[hand],Quaternion.Angle(palms[hand],bone.rotation));
            maxTargetError=Mathf.Max(maxTargetError,Vector3.Distance(bone.position,constraints[hand].data.target.position));
            if(dt>.001f){maxPalmSpeed=Mathf.Max(maxPalmSpeed,Vector3.Distance(previous[hand],bone.position)/dt);maxPalmAngularSpeed=Mathf.Max(maxPalmAngularSpeed,Quaternion.Angle(previousRot[hand],bone.rotation)/dt);}
            previous[hand]=bone.position;previousRot[hand]=bone.rotation;
        }
        previousTime=now;maxFootDrift=Mathf.Max(maxFootDrift,Vector3.Distance(foot.position,footRest));
    }
    if(ranges.Min()<2||palmRanges.Min()<5)throw new Exception("Missing hand animation: fingers="+ranges.Min()+", palms="+palmRanges.Min());
    if(maxTargetError>.015f||maxFootDrift>.01f||maxPalmSpeed>.9f||maxPalmAngularSpeed>190)throw new Exception($"Unstable IK: target={maxTargetError}, foot={maxFootDrift}, speed={maxPalmSpeed}, angular={maxPalmAngularSpeed}");
    session.ReceiveTaskState("{\"status\":\"verifying\"}");await Task.Delay(2200);
    float checkError=constraints.Max(c=>Vector3.Distance(c.data.tip.position,c.data.target.position));
    if(checkError>.015f)throw new Exception("Screen unreachable: "+checkError);
    session.ReceiveTaskState("{\"status\":\"completed\"}");await Task.Delay(2300);
    float returnError=constraints.Select((c,i)=>Vector3.Distance(c.data.tip.position,restHands[i])).Max();
    if(returnError>.012f)throw new Exception("Did not return to rest: "+returnError);
    return new {fingerJoints=fingerBones.Count,minFingerMotionDegrees=ranges.Min(),minPalmMotionDegrees=palmRanges.Min(),maxTargetError,maxFootDrift,maxPalmSpeed,maxPalmAngularSpeed,checkError,returnError};
}
finally { session.ReceiveTaskState(JsonUtility.ToJson(WorkTask.Idle())); }
