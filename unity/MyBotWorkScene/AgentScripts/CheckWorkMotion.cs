var session=UnityEngine.Object.FindFirstObjectByType<MyBot.WorkScene.WorkSession>();
var loader=UnityEngine.Object.FindFirstObjectByType<MyBot.WorkScene.WorkAvatarLoader>();
if(!loader.Avatar)throw new Exception("Avatar not ready");
var animator=loader.Avatar.GetComponent<Animator>();
var left=animator.GetBoneTransform(HumanBodyBones.LeftHand);
var right=animator.GetBoneTransform(HumanBodyBones.RightHand);
var finger=animator.GetBoneTransform(HumanBodyBones.LeftIndexProximal);
session.externalState=true;
session.ReceiveTaskState("{\"status\":\"idle\",\"goal\":\"动作验证\"}");
await Task.Delay(1000);var restL=left.position;var restR=right.position;
session.ReceiveTaskState("{\"status\":\"planning\",\"goal\":\"读取任务与规划\"}");
await Task.Delay(800);var readingL=left.position;var readingR=right.position;
session.ReceiveTaskState("{\"status\":\"running\",\"goal\":\"操作全息工作台\"}");
await Task.Delay(800);var typingL=left.position;var typingR=right.position;var finger1=finger.localRotation;
float fingerDelta=0;
// Input has deliberate pauses; sample a whole burst instead of one arbitrary frame pair.
for(int sample=0;sample<30;sample++){await Task.Delay(60);fingerDelta=Mathf.Max(fingerDelta,Quaternion.Angle(finger1,finger.localRotation));}
session.ReceiveTaskState("{\"status\":\"verifying\",\"goal\":\"复核工作结果\"}");
await Task.Delay(800);var checkingL=left.position;var checkingR=right.position;
session.ReceiveTaskState("{\"status\":\"completed\",\"goal\":\"动作验证完成\"}");
await Task.Delay(2300);var returnError=Mathf.Max(Vector3.Distance(restL,left.position),Vector3.Distance(restR,right.position));
var distinct=Mathf.Max(Vector3.Distance(readingL,typingL),Vector3.Distance(readingR,typingR))>.05f&&Mathf.Max(Vector3.Distance(checkingL,typingL),Vector3.Distance(checkingR,typingR))>.05f;
session.ReceiveTaskState("{\"status\":\"idle\",\"goal\":\"等待你的下一个目标\"}");
if(!distinct||returnError>.02f||fingerDelta<.05f)throw new Exception($"Motion check failed: distinct={distinct}, return={returnError}, fingers={fingerDelta}");
return new { distinct, returnError, fingerDelta, readingL,typingL,checkingR, frame=Time.frameCount };
