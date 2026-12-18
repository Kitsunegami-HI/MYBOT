// Play Mode, default Chocolat. Exercise the same states the web bridge sends.
using MyBot.WorkScene;
var loader = UnityEngine.Object.FindFirstObjectByType<WorkAvatarLoader>();
var session = loader.session;
await Wait.Until(() => loader.Avatar && loader.Avatar.GetComponent<AvatarWorkMotion>().RigReady, timeoutMs:30000);
var motion = loader.Avatar.GetComponent<AvatarWorkMotion>();
var animator = loader.Avatar.GetComponent<Animator>();
var display = loader.Avatar.transform.Find("CommandProjection").GetComponent<MeshRenderer>();
var mesh = display.GetComponent<MeshFilter>().sharedMesh;
var initial = session.Current;
bool reduced = motion.reduceMotion, external = session.externalState;
Vector3 Position(HumanBodyBones id) => animator.GetBoneTransform(id).position;
void State(string status) => session.ReceiveTaskState(JsonUtility.ToJson(new WorkTask {status=status}));
try
{
    session.externalState = true;
    motion.reduceMotion = false;
    State("planning");
    await Task.Delay(1640);
    Vector3 forward = Position(HumanBodyBones.LeftMiddleProximal) - Position(HumanBodyBones.LeftHand);
    Vector3 across = Position(HumanBodyBones.LeftIndexProximal) - Position(HumanBodyBones.LeftLittleProximal);
    float palmUp = Vector3.Dot(Vector3.Cross(forward,across).normalized, Vector3.down);
    int linked = mesh.vertexCount;
    if (!display.enabled || linked < 1400 || palmUp < .64f)
        throw new Exception($"Missing projection or inverted palm: vertices={linked}, up={palmUp}");
    State("running");
    await Task.Delay(1300);
    if (display.enabled) throw new Exception("Projection still visible over keys");
    State("verifying");
    await Task.Delay(550);
    Vector3 before = Position(HumanBodyBones.RightIndexDistal);
    await Task.Delay(1100);
    float sweep = Mathf.Abs(Position(HumanBodyBones.RightIndexDistal).x - before.x);
    int locked = mesh.vertexCount;
    if (!display.enabled || sweep < .085f || locked < 300 || locked >= linked)
        throw new Exception($"Missing sweep or reticle: distance={sweep}, vertices={locked}");
    motion.reduceMotion = true;
    await Task.Delay(250);
    if (display.enabled) throw new Exception("Reduced motion should hide the projection");
    motion.reduceMotion = false;
    State("idle");
    await Task.Delay(1100);
    if (display.enabled) throw new Exception("Stale scan trail at rest");
    return new {palmUp, linked, locked, sweep, shader=display.sharedMaterial.shader.name};
}
finally
{
    motion.reduceMotion = reduced;
    session.ReceiveTaskState(JsonUtility.ToJson(initial));
    session.externalState = external;
}
