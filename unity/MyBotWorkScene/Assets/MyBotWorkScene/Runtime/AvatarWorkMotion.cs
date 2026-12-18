using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using Unity.Collections;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Animations.Rigging;
using UnityEngine.Experimental.Animations;
using UnityEngine.Playables;

namespace MyBot.WorkScene
{
    // Evaluate before UniVRM's spring bones (11000), then apply independent finger poses.
    [DefaultExecutionOrder(10000)]
    public sealed class AvatarWorkMotion : MonoBehaviour
    {
        public WorkSession session;
        public float height = 1.2f;
        public bool reduceMotion;
        public Action<float> ApplyBlink;
        public Action<float, float> ApplyGaze;
        public bool RigReady => rigBuilder && rigBuilder.graph.IsValid();
        WorkMotionClips clips;
        WorkRoom room;
        CommandProjection projection;
        Arm leftArm, rightArm;
        float send, sendVelocity, sweepOut, sweepVelocity;
        public Task LoadClipsAsync(CancellationToken token) => clips.LoadAsync(token);
        public bool HasClip(string activity) => clips != null && clips.HasClip(activity);
        struct JointPose
        {
            public TransformStreamHandle handle;
            public Quaternion local;
        }
        struct StandingBodyJob : IAnimationJob
        {
            public Vector3 position;
            public Quaternion rotation;
            [ReadOnly] public NativeArray<JointPose> upperBody;
            public void ProcessRootMotion(AnimationStream stream) { }
            public void ProcessAnimation(AnimationStream stream)
            {
                if (!stream.isHumanStream) return;
                var human = stream.AsHuman();
                human.ResetToStancePose();
                human.bodyPosition = position; human.bodyRotation = rotation;
                // ResetToStancePose marks the humanoid channels as animated. Write the
                // sampled rotations explicitly so the scene sync mask cannot drop them.
                for (int i = 0; i < upperBody.Length; ++i)
                {
                    var joint = upperBody[i];
                    joint.handle.SetLocalRotation(stream, joint.local);
                }
            }
        }
        StandingBodyJob standingBody;
        Animator rigAnimator;
        sealed class Finger
        {
            public int number;
            public readonly List<Transform> joints = new List<Transform>();
            public readonly List<Vector3> axes = new List<Vector3>();
            public readonly float[] angles = new float[3], velocities = new float[3];
        }
        sealed class Arm
        {
            public Transform shoulder, upper, lower, hand, target, hint, middle, index, little;
            public bool right;
            public float sign;
            public Quaternion handFrameOffset;
            public Vector3 targetVelocity;
            public float[] presses = new float[5];
            public float stroke, keyWeight, gestureWeight, forearmRoll;
            public Transform pointer;
            public readonly List<Finger> fingers = new List<Finger>();
        }
        readonly List<Arm> arms = new List<Arm>();
        readonly Dictionary<Transform, Quaternion> rest = new Dictionary<Transform, Quaternion>();
        readonly Dictionary<Transform, Vector3> restPositions = new Dictionary<Transform, Vector3>();
        readonly List<Transform> bodyBones = new List<Transform>();
        readonly List<Transform> upperBody = new List<Transform>();
        RigBuilder rigBuilder;
        Transform spine, chest, neck, head;
        float reading, typing, checking, readingVelocity, typingVelocity, checkingVelocity;
        float clock, headPitch, headYaw, pitchVelocity, yawVelocity, nextBlink = 3.1f, blinkStarted = -10;
        int blinkCount;
        string previousActivity;
        float actionTime, scan, scanVelocity, nodStart = -10;
        Vector2 gaze;

        public void Initialize(Animator animator, WorkSession source, float modelHeight)
        {
            session = source; height = modelHeight;
            rigAnimator = animator;
            clips = new WorkMotionClips(animator);
            room = FindFirstObjectByType<WorkRoom>();
            var poseHandler = new HumanPoseHandler(animator.avatar, animator.transform);
            try
            {
                var pose = new HumanPose(); poseHandler.GetHumanPose(ref pose);
                standingBody = new StandingBodyJob { position = pose.bodyPosition * animator.humanScale, rotation = pose.bodyRotation };
            }
            finally { poseHandler.Dispose(); }
            spine = animator.GetBoneTransform(HumanBodyBones.Spine);
            chest = animator.GetBoneTransform(HumanBodyBones.Chest);
            neck = animator.GetBoneTransform(HumanBodyBones.Neck);
            head = animator.GetBoneTransform(HumanBodyBones.Head);
            foreach (var bone in new[] { spine, chest, neck, head }) RememberUpper(bone);
            // The VRM has no AnimatorController. Keep the humanoid root/legs in its imported
            // standing pose when the manual playable graph evaluates (otherwise body height resets).
            foreach (var id in new[] { HumanBodyBones.Hips, HumanBodyBones.LeftUpperLeg, HumanBodyBones.LeftLowerLeg, HumanBodyBones.LeftFoot, HumanBodyBones.LeftToes, HumanBodyBones.RightUpperLeg, HumanBodyBones.RightLowerLeg, HumanBodyBones.RightFoot, HumanBodyBones.RightToes }) RememberBody(animator.GetBoneTransform(id));
            var rigObject = new GameObject("WorkIKRig");
            rigObject.transform.SetParent(transform, false);
            var rig = rigObject.AddComponent<Rig>();
            foreach (bool right in new[] { false, true })
            {
                string side = right ? "Right" : "Left";
                Transform Bone(string name) => animator.GetBoneTransform((HumanBodyBones)Enum.Parse(typeof(HumanBodyBones), side + name));
                var arm = new Arm { right = right, shoulder = Bone("Shoulder"), upper = Bone("UpperArm"), lower = Bone("LowerArm"), hand = Bone("Hand"), index = Bone("IndexProximal"), middle = Bone("MiddleProximal"), little = Bone("LittleProximal") };
                if (!arm.upper || !arm.lower || !arm.hand) continue;
                arm.sign = Vector3.Dot(arm.upper.position - transform.position, transform.right) >= 0 ? 1 : -1;
                // Only establish the relaxed base pose here; work poses use Unity's IK constraints.
                RelaxArm(arm, World(new Vector3(arm.sign * .18f, .48f, .025f)), World(new Vector3(arm.sign * .30f, .65f, -.01f)));
                foreach (var bone in new[] { arm.shoulder, arm.upper, arm.lower, arm.hand }) RememberUpper(bone);
                Vector3 forward = arm.middle ? (arm.middle.position - arm.hand.position).normalized : transform.forward;
                Vector3 across = arm.index && arm.little ? arm.index.position - arm.little.position : transform.right;
                Vector3 back = Vector3.Cross(forward, across).normalized * (right ? -1 : 1);
                if (back.sqrMagnitude < .01f) back = transform.up;
                arm.handFrameOffset = Quaternion.Inverse(Quaternion.LookRotation(forward, back)) * arm.hand.rotation;
                int number = 0;
                foreach (string name in new[] { "Thumb", "Index", "Middle", "Ring", "Little" })
                {
                    var finger = new Finger { number = number++ };
                    foreach (string jointName in new[] { "Proximal", "Intermediate", "Distal" })
                    {
                        var joint = Bone(name + jointName); if (!joint) continue;
                        Remember(joint); finger.joints.Add(joint);
                        Vector3 direction = joint.childCount > 0 ? joint.GetChild(0).position - joint.position : forward;
                        Vector3 axis = Vector3.Cross(direction.normalized, -back).normalized;
                        if (axis.sqrMagnitude < .01f) axis = Vector3.Cross(forward, -back).normalized;
                        finger.axes.Add(joint.InverseTransformDirection(axis));
                    }
                    if (finger.joints.Count > 0) arm.fingers.Add(finger);
                }
                var index = arm.fingers.Find(f => f.number == 1);
                arm.pointer = index != null ? index.joints[index.joints.Count - 1] : arm.hand;
                if (right) rightArm = arm;
                else leftArm = arm;
                var constraintObject = new GameObject(side + "ArmIK");
                constraintObject.transform.SetParent(rigObject.transform, false);
                arm.target = Control(side + "PalmTarget", constraintObject.transform, arm.hand.position, arm.hand.rotation);
                arm.hint = Control(side + "ElbowHint", constraintObject.transform, arm.lower.position, Quaternion.identity);
                var constraint = constraintObject.AddComponent<TwoBoneIKConstraint>();
                var data = constraint.data;
                data.root = arm.upper; data.mid = arm.lower; data.tip = arm.hand;
                data.target = arm.target; data.hint = arm.hint;
                data.targetPositionWeight = data.targetRotationWeight = data.hintWeight = 1;
                data.maintainTargetPositionOffset = data.maintainTargetRotationOffset = false;
                constraint.data = data;
                arms.Add(arm);
            }
            // Preserve the imported lower body while the arm constraints run.
            foreach (var bone in bodyBones) if (!bone.GetComponent<RigTransform>()) bone.gameObject.AddComponent<RigTransform>();
            rigBuilder = animator.gameObject.AddComponent<RigBuilder>();
            rigBuilder.enabled = false;
            rigBuilder.layers.Add(new RigLayer(rig));
            BuildRig();
            if (leftArm != null && rightArm != null)
            {
                var hologram = new GameObject("CommandProjection");
                hologram.transform.SetParent(transform, false);
                projection = hologram.AddComponent<CommandProjection>();
            }
        }
        void BuildRig()
        {
            if (!rigBuilder.Build()) throw new InvalidOperationException("人物工作 IK 绑定失败");
            standingBody.upperBody = new NativeArray<JointPose>(upperBody.Count, Allocator.Persistent);
            for (int i = 0; i < upperBody.Count; ++i)
                standingBody.upperBody[i] = new JointPose { handle = rigAnimator.BindStreamTransform(upperBody[i]) };
            // Supply a valid humanoid center of mass before the rig layers. VRMs have no
            // controller/clip supplying this stream value, and its default is zero height.
            var basePose = AnimationScriptPlayable.Create(rigBuilder.graph, standingBody);
            var output = AnimationPlayableOutput.Create(rigBuilder.graph, "StandingBodyPose", rigAnimator);
            output.SetAnimationStreamSource(AnimationStreamSource.PreviousInputs);
            output.SetSortingOrder(900);
            output.SetSourcePlayable(basePose);
            rigBuilder.graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
        }
        void OnEnable() { if (rigBuilder && !RigReady) BuildRig(); }
        void OnDisable()
        {
            if (projection) projection.Hide();
            if (rigBuilder) rigBuilder.Clear();
            if (standingBody.upperBody.IsCreated) standingBody.upperBody.Dispose();
        }
        void OnDestroy() => clips?.Dispose();
        void RememberUpper(Transform bone) { if (!bone || rest.ContainsKey(bone)) return; Remember(bone); upperBody.Add(bone); }
        void Remember(Transform bone) { if (bone && !rest.ContainsKey(bone)) { rest.Add(bone, bone.localRotation); restPositions.Add(bone, bone.localPosition); } }
        void RememberBody(Transform bone) { if (!bone || rest.ContainsKey(bone)) return; Remember(bone); bodyBones.Add(bone); }
        Vector3 World(Vector3 offset) => transform.position + transform.rotation * (offset * height);
        static Transform Control(string name, Transform parent, Vector3 position, Quaternion rotation)
        {
            var target = new GameObject(name).transform; target.SetParent(parent, false); target.SetPositionAndRotation(position, rotation); return target;
        }
        static void Aim(Transform bone, Transform child, Vector3 point)
        {
            Vector3 current = child.position - bone.position, desired = point - bone.position;
            if (current.sqrMagnitude > 1e-8f && desired.sqrMagnitude > 1e-8f) bone.rotation = Quaternion.FromToRotation(current, desired) * bone.rotation;
        }
        static void RelaxArm(Arm arm, Vector3 target, Vector3 pole)
        {
            Vector3 a = arm.upper.position, b = arm.lower.position, c = arm.hand.position;
            float l1 = Vector3.Distance(a, b), l2 = Vector3.Distance(b, c);
            Vector3 direction = (target - a).normalized;
            float distance = Mathf.Clamp(Vector3.Distance(a, target), Mathf.Abs(l1 - l2) + .0001f, (l1 + l2) * .97f);
            Vector3 perpendicular = Vector3.ProjectOnPlane(pole - a, direction).normalized;
            float along = (l1 * l1 - l2 * l2 + distance * distance) / (2 * distance);
            Aim(arm.upper, arm.lower, a + direction * along + perpendicular * Mathf.Sqrt(Mathf.Max(0, l1 * l1 - along * along)));
            Aim(arm.lower, arm.hand, a + direction * distance);
        }
        static float Window(float phase, float start, float end, float fade) => Mathf.SmoothStep(0, 1, (phase - start) / fade) * (1 - Mathf.SmoothStep(0, 1, (phase - end + fade) / fade));
        // A short phrase with spaces and pauses to look up. Sign selects the hand,
        // magnitude selects thumb (1) through little finger (5).
        static readonly int[] Phrase = {
            -2, 3, -3, 2, 4, -2, 1, 0, -4, 2, -3, 5, 3, -2, 0, 0,
            2, -5, 3, -2, -4, 1, 0, 0, 0, 0, 0, -3, 4, -2, 2, -1,
            0, 3, -2, -3, 5, 0, 0, 4, -4, 2, -3, 1, 0, 0, 0, 0
        };
        static float Keystrokes(Arm arm, float beat)
        {
            Array.Clear(arm.presses, 0, arm.presses.Length);
            float stroke = 0;
            int i = Mathf.FloorToInt(beat);
            for (int k = Mathf.Max(0, i - 1); k <= i; ++k)
            {
                int note = Phrase[k % Phrase.Length];
                if (note == 0 || (note > 0) != arm.right) continue;
                float phase = beat - k;
                float press = Window(phase, 0, 1.55f, .64f);
                arm.presses[Mathf.Abs(note) - 1] = press;
                stroke = Mathf.Max(stroke, press);
            }
            return stroke;
        }

        void Pose(Transform bone, Vector3 euler)
        {
            if (bone) bone.localRotation = rest[bone] * Quaternion.Euler(euler);
        }

        void LateUpdate()
        {
            if (!session || !RigReady || Time.deltaTime <= 0) return;
            float dt = Mathf.Min(Time.deltaTime, .08f);
            clock += dt;
            string activity = session.Activity;
            if (previousActivity != activity)
            {
                if (previousActivity != null && activity == "idle" && session.Current.status == "completed")
                    nodStart = clock;
                actionTime = 0;
                previousActivity = activity;
            }
            actionTime += dt;
            clips.Advance(activity, dt, reduceMotion);
            reading = Mathf.SmoothDamp(reading, activity == "reading" ? 1 : 0, ref readingVelocity, .32f, 4, dt);
            typing = Mathf.SmoothDamp(typing, activity == "typing" ? 1 : 0, ref typingVelocity, .32f, 4, dt);
            checking = Mathf.SmoothDamp(checking, activity == "checking" ? 1 : 0, ref checkingVelocity, .34f, 4, dt);
            float normalization = 1 / Mathf.Max(1, reading + typing + checking);
            float r = reading * normalization, t = typing * normalization, c = checking * normalization;
            foreach (var entry in rest) if (entry.Key) entry.Key.localRotation = entry.Value;
            foreach (var entry in restPositions) if (entry.Key) entry.Key.localPosition = entry.Value;

            float breath = reduceMotion ? 0 : Mathf.Sin(clock * 1.62f);
            float drift = reduceMotion ? 0 : Mathf.PerlinNoise(clock * .29f, .7f) * 2 - 1;
            float beat = Mathf.Max(0, actionTime - .4f) * 7.1f;
            if (!reduceMotion) beat += .18f * Mathf.Sin(beat * .73f);
            float phrase = Mathf.Repeat(beat, Phrase.Length);
            float pause = reduceMotion ? 0 : Window(phrase, 21, 27, 1.7f) + Window(phrase, 43, 48, 1.8f);
            float cycle = Mathf.Repeat(actionTime, 4.8f);
            float reach = reduceMotion ? 0 : Window(cycle, .48f, 1.32f, .32f) + Window(cycle, 2.35f, 3.8f, .42f);
            float look = reduceMotion ? 0 : Window(cycle, .78f, 2.2f, .28f) - Window(cycle, 2.45f, 4.6f, .32f);
            scan = Mathf.SmoothDamp(scan, look, ref scanVelocity, .14f, 8, dt);
            // Lift the core first. The other hand draws a connection, then releases it.
            // Keep these envelopes continuous when a real task interrupts the phrase.
            float acquire = activity == "reading" && !reduceMotion ? Window(cycle, .46f, 2.94f, .64f) : 0;
            send = Mathf.SmoothDamp(send, acquire, ref sendVelocity, .13f, 5, dt);
            float dispatch = r * send;
            float flick = t * pause;
            float opening = reduceMotion ? 0 : Mathf.SmoothStep(0, 1, (actionTime - .28f) / .82f);
            if (activity == "checking" && !reduceMotion)
                opening *= 1 - Window(cycle, 2.3f, 4.8f, .92f);
            sweepOut = Mathf.SmoothDamp(sweepOut, activity == "reading" || activity == "checking" ? opening : 0,
                ref sweepVelocity, .16f, 3, dt);
            // Eyes/head lead the torso. Between phrases glance up from the keys.
            float nod = reduceMotion ? 0 : Window(clock - nodStart, .3f, .95f, .28f);
            float pitch = activity == "typing" ? 12 - pause * 10 : activity == "reading" ? 5 - scan * 2 : activity == "checking" ? 4 : nod * 7;
            float yaw = activity == "reading" ? -20 + send * 9 : activity == "checking" ? 3 + opening * 17 : drift * 5 + flick * 12;
            float eyeYaw = activity == "typing" ? Mathf.Lerp(Mathf.Sin(beat * .37f) * 9, 14, pause) : yaw + look * 5;
            float eyePitch = activity == "typing" ? -28 + pause * 22 : activity == "idle" ? 0 : -14 + look * 5;
            gaze = Vector2.Lerp(gaze, reduceMotion ? Vector2.zero : new Vector2(eyeYaw, eyePitch), 1 - Mathf.Exp(-dt * 18));
            ApplyGaze?.Invoke(gaze.x, gaze.y);
            headPitch = Mathf.SmoothDamp(headPitch, pitch, ref pitchVelocity, .17f, 75, dt);
            headYaw = Mathf.SmoothDamp(headYaw, yaw, ref yawVelocity, .18f, 90, dt);
            float lean = t * (3.6f - pause * 2.8f) + (r + c) * (1.6f + reach * .75f);
            float turn = -8 * r + dispatch * 5 + c * (2 + 7 * sweepOut) + flick * 4 + drift * 1.5f;
            Pose(spine, new Vector3(lean * .45f + breath * .4f, turn * .4f, drift * 1.1f));
            Pose(chest, new Vector3(lean * .55f + breath * .6f, turn * .6f, (r - c) * 1.4f));
            Pose(neck, new Vector3(headPitch * .3f, headYaw * .33f, 0));
            Pose(head, new Vector3(headPitch * .7f + breath * .35f, headYaw * .67f, drift * 1.9f - r * 2 + c * 2));
            bool captured = activity != "idle" && clips.HasClip(activity);
            clips.Apply(spine, captured ? .65f : .32f, 10);
            clips.Apply(chest, captured ? .65f : .32f, 12);
            clips.Apply(neck, captured ? .42f : .28f, 10);
            clips.Apply(head, captured ? .45f : .3f, 14);

            foreach (var arm in arms)
            {
                float point = arm.gestureWeight = arm.right ? c + dispatch + flick : r;
                float keys = arm.keyWeight = arm.right ? t - flick : t;
                float active = keys + point;
                float tap = Keystrokes(arm, activity == "typing" && !reduceMotion ? beat : 0);
                arm.stroke = Mathf.Lerp(arm.stroke, tap, 1 - Mathf.Exp(-dt * 21));
                float side = arm.right ? 4.3f : 0;
                float sweep = reduceMotion ? 0 : Mathf.Sin(clock * 2.1f + side);
                float travel = reduceMotion ? 0 : Mathf.Sin(clock * 1.57f + side) * .018f;
                Pose(arm.shoulder, new Vector3(t * .8f, -arm.sign * (point * (5 + reach * 3) + t * 2),
                    arm.sign * (point * (3 + reach * 2) + t * (.7f + sweep * .6f) + breath * .4f)));
                clips.Apply(arm.shoulder, captured ? .7f : .32f, 12);
                float follow = captured ? .82f : .24f;
                clips.Apply(arm.upper, follow, 64);
                clips.Apply(arm.lower, follow, 90);
                clips.Apply(arm.hand, follow, 52);

                // Keep the projected core outside the face. Sweep the right index
                // from the center to the opposite edge and push through to confirm.
                Vector3 palm = World(new Vector3(arm.sign * (.108f + .108f * sweepOut + .009f * scan),
                    .735f + .013f * scan + .011f * reach, .134f + .021f * reach));
                Vector3 lockOn = World(new Vector3(arm.sign * (.042f + .168f * sweepOut),
                    .688f + .05f * sweepOut + .018f * scan, .155f + reach * .03f));
                Vector3 pull = World(new Vector3(arm.sign * (.033f + .05f * sweepOut),
                    .705f - .012f * scan, .167f + reach * .012f));
                Vector3 shortcut = World(new Vector3(arm.sign * (.15f + sweep * .042f), .708f, .151f));
                Vector3 keyboard = World(new Vector3(arm.sign * (.096f + sweep * .023f),
                    .637f + pause * .017f - arm.stroke * .006f, .127f + travel));
                Vector3 target = arm.hand.position * (1 - active) + keyboard * keys;
                target += arm.right ? lockOn * c + pull * dispatch + shortcut * flick : palm * r;
                // Lift on the way in/out, rather than dragging the hand straight through the desk.
                target += transform.up * (height * .04f * 4 * active * (1 - active));
                float reachLimit = (Vector3.Distance(arm.upper.position, arm.lower.position) + Vector3.Distance(arm.lower.position, arm.hand.position)) * .97f;
                target = arm.upper.position + Vector3.ClampMagnitude(target - arm.upper.position, reachLimit);
                arm.target.position = Vector3.SmoothDamp(arm.target.position, target, ref arm.targetVelocity, .108f, height * .61f, dt);

                Vector3 hint = World(new Vector3(arm.sign * (.126f + .061f * point + .012f * t * sweep),
                    .60f + point * .032f, -.045f + t * .018f + point * reach * .02f));
                if (captured) hint = Vector3.Lerp(hint, arm.lower.position, .55f);
                arm.hint.position = Vector3.Lerp(arm.hint.position, hint, 1 - Mathf.Exp(-dt * 8));
                float aim = arm.right ? .6f - .21f * reach : .08f + .07f * reach;
                Vector3 direction = transform.rotation * new Vector3(-arm.sign * (keys * .18f + point * .19f + dispatch * .32f),
                    -.40f * keys + aim * point, 1).normalized;
                Quaternion work = Quaternion.LookRotation(direction, transform.up) * arm.handFrameOffset;
                float roll = keys * (sweep * 4 - arm.sign * arm.stroke * 3)
                    - point * arm.sign * (arm.right ? 65 + reach * 9 : 156 + scan * 5);
                work = Quaternion.AngleAxis(roll, direction) * work;
                work = Quaternion.AngleAxis(keys * (arm.stroke * 6 - pause * 7), transform.right) * work;
                Quaternion wrist = Quaternion.Slerp(arm.hand.rotation, work, active);
                // Ease into contact and allow a longer turn only when flipping the left palm.
                float rate = arm.right ? 142 : 142 + 38 * r;
                float step = Quaternion.Angle(arm.target.rotation, wrist) * (1 - Mathf.Exp(-dt * 18));
                arm.target.rotation = Quaternion.RotateTowards(arm.target.rotation, wrist, Mathf.Min(step, dt * rate));
            }
            for (int i = 0; i < upperBody.Count; ++i)
            {
                var pose = standingBody.upperBody[i];
                pose.local = upperBody[i].localRotation;
                standingBody.upperBody[i] = pose;
            }
            rigBuilder.Evaluate(dt);
            foreach (var arm in arms)
            {
                // Extract the roll of the solved wrist relative to its bind pose.
                // Let the forearm follow the actual turn, including mid-gesture interruptions.
                var rotation = arm.hand.rotation;
                var axis = (arm.hand.position - arm.lower.position).normalized;
                var delta = rotation * Quaternion.Inverse(arm.lower.rotation * rest[arm.hand]);
                float axial = Vector3.Dot(new Vector3(delta.x, delta.y, delta.z), axis);
                float angle = Mathf.DeltaAngle(0, 2 * Mathf.Atan2(axial, delta.w) * Mathf.Rad2Deg);
                float roll = Mathf.Clamp(angle * .8f, -85, 85) * (arm.keyWeight + arm.gestureWeight);
                arm.forearmRoll = Mathf.MoveTowards(arm.forearmRoll, roll, 180 * dt);
                arm.lower.rotation = Quaternion.AngleAxis(arm.forearmRoll, axis) * arm.lower.rotation;
                arm.hand.rotation = rotation;
                AnimateFingers(arm, dt, captured);
            }
            if (projection)
            {
                float lift = Mathf.SmoothStep(0, 1, (r - .56f) / .43f);
                float pointer = Mathf.SmoothStep(0, 1, (rightArm.gestureWeight - .36f) / .56f);
                if (reduceMotion || lift + pointer <= .001f) projection.Hide();
                else projection.Draw(dt, lift, leftArm.middle ? leftArm.middle.position : leftArm.hand.position,
                    pointer, rightArm.pointer.position, Mathf.Clamp01(sweepOut * c + reach * dispatch + flick),
                    dispatch, height / 1.35f);
            }
            if (!reduceMotion && clock >= nextBlink)
            {
                blinkStarted = clock; nextBlink = clock + Mathf.Lerp(3.2f, 5.5f, Mathf.PerlinNoise(++blinkCount * .73f, .4f));
            }
            float blink = (clock - blinkStarted) / .16f;
            ApplyBlink?.Invoke(!reduceMotion && blink >= 0 && blink < 1 ? Mathf.Sin(blink * Mathf.PI) : 0);
        }

        void AnimateFingers(Arm arm, float dt, bool captured)
        {
            float point = arm.gestureWeight, typingWeight = arm.keyWeight;
            foreach (var finger in arm.fingers)
            {
                int n = finger.number;
                float press = arm.presses[n];
                float relaxed = n == 0 ? 8 : 8 + n * 3;
                // Tendon coupling gives adjacent fingers a small, delayed follow-through.
                float neighbor = (n > 1 ? arm.presses[n - 1] : 0) + (n > 0 && n < 4 ? arm.presses[n + 1] : 0);
                float keyboard = n == 0 ? 11 + press * 18 : 12 + press * (n <= 2 ? 31 : 26) + neighbor * (n >= 3 ? 6 : 3);
                float pointing = arm.right ? (n == 1 ? 1 : n == 0 ? 18 : 43 + n * 3)
                    : (n == 0 ? 11 : 4 + n * 2 + send * (5 - n));
                float curl = relaxed * (1 - typingWeight - point) + keyboard * typingWeight + pointing * point;
                for (int j = 0; j < finger.joints.Count; j++)
                {
                    float multiplier = n == 0 ? (j == 0 ? .6f : .75f) : j == 0 ? .65f : j == 1 ? 1 : .65f;
                    finger.angles[j] = Mathf.SmoothDamp(finger.angles[j], curl * multiplier, ref finger.velocities[j], .029f + j * .009f, 750, dt);
                    var bone = finger.joints[j];
                    bone.localRotation = rest[bone] * Quaternion.AngleAxis(finger.angles[j], finger.axes[j]);
                    clips.Apply(bone, captured ? .68f - .48f * Mathf.Max(press, point) : .22f, 48);
                }
                if (room && typingWeight > .75f && press > .68f)
                    room.PressKey(finger.joints[finger.joints.Count - 1].position);
            }
        }
    }
}
