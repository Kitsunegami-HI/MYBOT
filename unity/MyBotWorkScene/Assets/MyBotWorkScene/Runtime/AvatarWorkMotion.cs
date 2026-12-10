using System;
using System.Collections.Generic;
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
        public bool RigReady => rigBuilder && rigBuilder.graph.IsValid();
        struct StandingBodyJob : IAnimationJob
        {
            public Vector3 position;
            public Quaternion rotation;
            public void ProcessRootMotion(AnimationStream stream) { }
            public void ProcessAnimation(AnimationStream stream)
            {
                if (!stream.isHumanStream) return;
                var human = stream.AsHuman();
                human.ResetToStancePose();
                human.bodyPosition = position; human.bodyRotation = rotation;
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
            public readonly List<Finger> fingers = new List<Finger>();
        }
        readonly List<Arm> arms = new List<Arm>();
        readonly Dictionary<Transform, Quaternion> rest = new Dictionary<Transform, Quaternion>();
        readonly Dictionary<Transform, Vector3> restPositions = new Dictionary<Transform, Vector3>();
        readonly List<Transform> bodyBones = new List<Transform>();
        RigBuilder rigBuilder;
        Transform spine, chest, neck, head;
        float reading, typing, checking, readingVelocity, typingVelocity, checkingVelocity;
        float clock, headPitch, headYaw, pitchVelocity, yawVelocity, nextBlink = 3.1f, blinkStarted = -10;
        int blinkCount;

        public void Initialize(Animator animator, WorkSession source, float modelHeight)
        {
            session = source; height = modelHeight;
            rigAnimator = animator;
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
            foreach (var bone in new[] { spine, chest, neck, head }) RememberBody(bone);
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
                foreach (var bone in new[] { arm.shoulder, arm.upper, arm.lower, arm.hand }) RememberBody(bone);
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
            // Sync procedural upper-body poses into the manually evaluated animation stream.
            foreach (var bone in bodyBones) if (!bone.GetComponent<RigTransform>()) bone.gameObject.AddComponent<RigTransform>();
            rigBuilder = animator.gameObject.AddComponent<RigBuilder>();
            rigBuilder.enabled = false;
            rigBuilder.layers.Add(new RigLayer(rig));
            BuildRig();
        }
        void BuildRig()
        {
            if (!rigBuilder.Build()) throw new InvalidOperationException("人物工作 IK 绑定失败");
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
        void OnDisable() { if (rigBuilder) rigBuilder.Clear(); }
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
        static float Pulse(float phase)
        {
            if (phase >= .46f) return 0;
            float value = Mathf.Sin(phase / .46f * Mathf.PI); return value * value;
        }
        static float Burst(float time)
        {
            float phase = Mathf.Repeat(time, 6.4f);
            return Mathf.Max(Window(phase, .1f, 2.7f, .28f), Window(phase, 3.5f, 5.5f, .3f));
        }
        void Pose(Transform bone, Vector3 euler) { if (bone) bone.localRotation = rest[bone] * Quaternion.Euler(euler); }
        void LateUpdate()
        {
            if (!session || !RigReady || Time.deltaTime <= 0) return;
            float dt = Mathf.Min(Time.deltaTime, .08f); clock += dt;
            string activity = session.Activity;
            reading = Mathf.SmoothDamp(reading, activity == "reading" ? 1 : 0, ref readingVelocity, .40f, 4, dt);
            typing = Mathf.SmoothDamp(typing, activity == "typing" ? 1 : 0, ref typingVelocity, .40f, 4, dt);
            checking = Mathf.SmoothDamp(checking, activity == "checking" ? 1 : 0, ref checkingVelocity, .45f, 4, dt);
            float sum = reading + typing + checking, normalization = 1 / Mathf.Max(1, sum);
            float r = reading * normalization, t = typing * normalization, c = checking * normalization, weight = Mathf.Clamp01(sum);
            foreach (var entry in rest) if (entry.Key) entry.Key.localRotation = entry.Value;
            foreach (var entry in restPositions) if (entry.Key) entry.Key.localPosition = entry.Value;
            float breath = reduceMotion ? 0 : Mathf.Sin(clock * 1.15f), drift = reduceMotion ? 0 : Mathf.PerlinNoise(clock * .16f, .7f) * 2 - 1;
            float pause = reduceMotion ? 0 : 1 - Burst(clock);
            // Gaze leads the slower arms; the torso follows with a smaller movement.
            headPitch = Mathf.SmoothDamp(headPitch, activity == "typing" ? 8 - pause * 4 : activity == "reading" ? 3 : activity == "checking" ? 4 : 0, ref pitchVelocity, .22f, 35, dt);
            headYaw = Mathf.SmoothDamp(headYaw, activity == "reading" ? -9 : activity == "checking" ? 7 + drift * 3 : drift * 1.5f, ref yawVelocity, .24f, 40, dt);
            Pose(spine, new Vector3(t * 1.2f + breath * .18f, r * -1 + c, drift * .45f * weight));
            Pose(chest, new Vector3(t * 1.5f + breath * .25f, r * -1.5f + c * 1.2f, -drift * .25f * weight));
            Pose(neck, new Vector3(headPitch * .22f, headYaw * .25f, 0));
            Pose(head, new Vector3(headPitch * .78f + breath * .18f, headYaw * .75f, drift * .35f));
            foreach (var arm in arms)
            {
                if (arm.shoulder) Pose(arm.shoulder, new Vector3(t * .25f, 0, -arm.sign * ((r + c) * .5f + t * .15f)));
                float offset = arm.right ? .37f : 0;
                float burst = reduceMotion ? 0 : Burst(clock + offset);
                float tap = reduceMotion ? 0 : Pulse(Mathf.Repeat(clock * 2.7f + offset, 1)) * burst;
                float reach = reduceMotion ? 0 : Window(Mathf.Repeat(clock + offset, 4.6f), .6f, 1.9f, .4f);
                float wanderX = reduceMotion ? 0 : (Mathf.PerlinNoise(clock * .6f, arm.right ? 8 : 2) - .5f) * .025f;
                float wanderZ = reduceMotion ? 0 : (Mathf.PerlinNoise(clock * .5f, arm.right ? 3 : 7) - .5f) * .020f;
                Vector3 readingTarget = arm.right ? arm.hand.position : World(new Vector3(arm.sign * (.18f + drift * .006f), .64f + reach * .012f, .18f));
                Vector3 typingTarget = World(new Vector3(arm.sign * .115f + wanderX, .635f + (1 - burst) * .009f + tap * .003f, .135f + wanderZ));
                Vector3 checkingTarget = arm.right ? World(new Vector3(arm.sign * .17f, .635f - reach * .008f, .18f + reach * .015f)) : arm.hand.position;
                Vector3 target = arm.hand.position * (1 - weight) + readingTarget * r + typingTarget * t + checkingTarget * c;
                float reachLimit = (Vector3.Distance(arm.upper.position, arm.lower.position) + Vector3.Distance(arm.lower.position, arm.hand.position)) * .97f;
                target = arm.upper.position + Vector3.ClampMagnitude(target - arm.upper.position, reachLimit);
                arm.target.position = Vector3.SmoothDamp(arm.target.position, target, ref arm.targetVelocity, .12f, height * .7f, dt);
                Vector3 hint = World(new Vector3(arm.sign * .115f + wanderX * t * .35f, .63f, -.055f + t * .01f));
                arm.hint.position = Vector3.Lerp(arm.hint.position, hint, 1 - Mathf.Exp(-dt * 7));
                Vector3 fingerDirection = transform.rotation * new Vector3(arm.sign * (r * .10f + c * .06f), -.43f * t + .10f * r + .16f * c, 1).normalized;
                Quaternion workRotation = Quaternion.LookRotation(fingerDirection, transform.up) * arm.handFrameOffset;
                float wristRoll = reduceMotion ? 0 : t * (wanderX * 200 + tap * 3) + c * reach * 5;
                workRotation = Quaternion.AngleAxis(wristRoll, fingerDirection) * workRotation;
                float wristPitch = reduceMotion ? 0 : t * (tap * 5 - (1 - burst) * 6);
                workRotation = Quaternion.AngleAxis(wristPitch, transform.right) * workRotation;
                Quaternion wrist = Quaternion.Slerp(arm.hand.rotation, workRotation, t + (arm.right ? c : r));
                arm.target.rotation = Quaternion.RotateTowards(arm.target.rotation, wrist, dt * 150);
            }
            rigBuilder.Evaluate(dt);
            foreach (var arm in arms) AnimateFingers(arm, r, t, c, dt);
            if (!reduceMotion && clock >= nextBlink)
            {
                blinkStarted = clock; nextBlink = clock + Mathf.Lerp(3.2f, 5.5f, Mathf.PerlinNoise(++blinkCount * .73f, .4f));
            }
            float blink = (clock - blinkStarted) / .16f;
            ApplyBlink?.Invoke(!reduceMotion && blink >= 0 && blink < 1 ? Mathf.Sin(blink * Mathf.PI) : 0);
        }
        void AnimateFingers(Arm arm, float readingWeight, float typingWeight, float checkingWeight, float dt)
        {
            float burst = reduceMotion ? 0 : Burst(clock + (arm.right ? .37f : 0));
            foreach (var finger in arm.fingers)
            {
                int n = finger.number;
                float press = reduceMotion ? 0 : Pulse(Mathf.Repeat(clock * (n == 0 ? 1.15f : 2.5f + n * .13f) + n * .23f + (arm.right ? .37f : 0), 1)) * burst;
                float relaxed = n == 0 ? 8 : 8 + n * 3;
                float keyboard = n == 0 ? 12 + press * 10 : 13 + press * (n <= 2 ? 32 : 22);
                float pointing = n == 1 ? 2 : n == 0 ? 18 : 34 + n * 2;
                float curl = relaxed * (1 - Mathf.Clamp01(readingWeight + typingWeight + checkingWeight)) + keyboard * typingWeight;
                curl += (arm.right ? relaxed : pointing) * readingWeight + (arm.right ? pointing : relaxed) * checkingWeight;
                for (int j = 0; j < finger.joints.Count; j++)
                {
                    float multiplier = n == 0 ? (j == 0 ? .6f : .75f) : j == 0 ? .65f : j == 1 ? 1 : .65f;
                    finger.angles[j] = Mathf.SmoothDamp(finger.angles[j], curl * multiplier, ref finger.velocities[j], .035f + j * .012f, 650, dt);
                    var bone = finger.joints[j];
                    bone.localRotation = rest[bone] * Quaternion.AngleAxis(finger.angles[j], finger.axes[j]);
                }
            }
        }
    }
}
