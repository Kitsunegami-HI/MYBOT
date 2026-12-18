using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using UniGLTF;
using UniVRM10;
using UnityEngine;
using UnityEngine.Networking;

namespace MyBot.WorkScene
{
    // Sample VRMA on its own hidden skeleton. The visible avatar stays under one IK graph.
    internal sealed class WorkMotionClips : IDisposable
    {
        [Serializable] sealed class Manifest
        {
            public string idle = "", reading = "", typing = "", checking = "";
        }

        sealed class Source
        {
            public RuntimeGltfInstance root;
            public AnimationClip clip;
            public INormalizedPoseProvider pose;
            public readonly Dictionary<HumanBodyBones, Quaternion> first = new();
            public float time;
            public void Advance(float dt)
            {
                time = Mathf.Repeat(time + dt, clip.length);
                clip.SampleAnimation(root.gameObject, time);
            }

            public Quaternion Sample(HumanBodyBones id)
            {
                var value = pose.GetNormalizedLocalRotation(id, HumanBodyBones.LastBone);
                var fade = Mathf.Min(.32f, clip.length * .18f);
                return Quaternion.Slerp(value, first[id], Mathf.SmoothStep(0, 1, (time - clip.length + fade) / fade));
            }
        }

        sealed class Joint
        {
            public HumanBodyBones id;
            public BoneInitialRotation bind;
            public Quaternion offset = Quaternion.identity;
        }

        readonly Dictionary<Transform, Joint> joints = new();
        readonly Dictionary<string, Source> slots = new();
        readonly Dictionary<string, Source> loaded = new();
        Source current;
        float blend;
        public bool HasClip(string state) => slots.ContainsKey(state);

        public WorkMotionClips(Animator animator)
        {
            // Cache the target T-pose before the work rig lowers the arms.
            for (int i = 0; i < (int)HumanBodyBones.LastBone; i++)
            {
                var id = (HumanBodyBones)i;
                var bone = animator.GetBoneTransform(id);
                if (bone) joints[bone] = new Joint { id = id, bind = new BoneInitialRotation(bone) };
            }
        }

        static async Task<byte[]> Read(string file, CancellationToken token)
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            var url = new Uri(new Uri(Application.absoluteURL), "/static/vrm/" + Uri.EscapeDataString(file));
            using var request = UnityWebRequest.Get(url);
            request.timeout = 20;
            var op = request.SendWebRequest();
            while (!op.isDone) { token.ThrowIfCancellationRequested(); await Task.Yield(); }
            if (request.result != UnityWebRequest.Result.Success) throw new IOException(request.error);
            return request.downloadHandler.data;
#else
#if UNITY_EDITOR
            var directory = Path.GetFullPath(Path.Combine(Application.dataPath, "../../../static/vrm"));
#else
            var directory = Application.streamingAssetsPath;
#endif
            return await File.ReadAllBytesAsync(Path.Combine(directory, file), token);
#endif
        }

        public async Task LoadAsync(CancellationToken token)
        {
            try
            {
                var json = System.Text.Encoding.UTF8.GetString(await Read("work-motion.json", token));
                var map = JsonUtility.FromJson<Manifest>(json.TrimStart('\uFEFF'));
                await LoadSlot("idle", map.idle, token);
                await LoadSlot("reading", map.reading, token);
                await LoadSlot("typing", map.typing, token);
                await LoadSlot("checking", map.checking, token);
            }
            catch (OperationCanceledException) { }
            catch (Exception e) { Debug.LogWarning("工作动作配置不可用，使用基础动作。 " + e.Message); }
        }

        async Task LoadSlot(string state, string file, CancellationToken token)
        {
            if (string.IsNullOrWhiteSpace(file)) return;
            RuntimeGltfInstance instance = null;
            try
            {
                token.ThrowIfCancellationRequested();
                if (!file.EndsWith(".vrma", StringComparison.OrdinalIgnoreCase) ||
                    file.IndexOfAny(new[] { '/', '\\', ':', '?', '#' }) >= 0) throw new InvalidDataException("需要同目录的 VRMA 文件");
                if (loaded.TryGetValue(file, out var existing)) { slots[state] = existing; return; }
                byte[] bytes = await Read(file, token);
                token.ThrowIfCancellationRequested();
                using var data = new GlbBinaryParser(bytes, file).Parse();
                if (data.GLTF.animations.Count != 1 || data.GLTF.meshes.Count > 0 ||
                    data.GLTF.buffers.Count != 1 || !string.IsNullOrEmpty(data.GLTF.buffers[0].uri))
                    throw new InvalidDataException("需要单段、自包含的 VRMA 动作");
                using var importer = new VrmAnimationImporter(new VrmAnimationData(data),
                    materialGenerator: new UrpGltfMaterialDescriptorGenerator());
                instance = await importer.LoadAsync(new RuntimeOnlyNoThreadAwaitCaller());
                instance.gameObject.SetActive(false);
                token.ThrowIfCancellationRequested();
                var source = new Source { root = instance, clip = instance.AnimationClips[0],
                    pose = instance.GetComponent<Vrm10AnimationInstance>().ControlRig.Item1 };
                if (source.pose == null || !(source.clip.length > 0)) throw new InvalidDataException("缺少骨骼或动作帧");
                source.clip.SampleAnimation(instance.gameObject, 0);
                foreach (var (_, id) in importer.GetHumanMap())
                    source.first[id] = source.pose.GetNormalizedLocalRotation(id, HumanBodyBones.LastBone);
                slots[state] = loaded[file] = source;
                instance = null; // The dictionary owns the instance from here on.
            }
            catch (OperationCanceledException) { throw; }
            catch (Exception e) { Debug.LogWarning($"忽略工作动作 {file}，继续基础动作。 {e.Message}"); }
            finally { if (instance) UnityEngine.Object.Destroy(instance.gameObject); }
        }

        public void Advance(string activity, float dt, bool reduced)
        {
            if (!slots.TryGetValue(activity, out var source)) slots.TryGetValue("idle", out source);
            if (source != current)
            {
                current = source;
                if (source != null) source.time = 0;
            }
            if (current != null && !reduced) current.Advance(dt);
            blend = reduced ? 0 : 1 - Mathf.Exp(-dt * 9);
        }

        // Blend an offset against the freshly computed pose, never against last frame's output.
        public void Apply(Transform bone, float weight, float maxDegrees)
        {
            if (!bone || !joints.TryGetValue(bone, out var joint)) return;
            var delta = Quaternion.identity;
            if (blend > 0 && current != null && current.first.ContainsKey(joint.id))
            {
                var bind = joint.bind;
                var src = current.Sample(joint.id);
                if (joint.id == HumanBodyBones.Chest && current.first.ContainsKey(HumanBodyBones.UpperChest))
                    src *= current.Sample(HumanBodyBones.UpperChest);
                var q = bind.InitialGlobalRotation;
                var local = bind.InitialLocalRotation * Quaternion.Inverse(q) * src * q;
                var offset = Quaternion.Inverse(bone.localRotation) * local;
                delta = Quaternion.Slerp(Quaternion.identity, Quaternion.RotateTowards(Quaternion.identity, offset, maxDegrees), weight);
            }
            joint.offset = blend > 0 ? Quaternion.Slerp(joint.offset, delta, blend) : Quaternion.identity;
            bone.localRotation *= joint.offset;
        }

        public void Dispose()
        {
            foreach (var source in loaded.Values)
                if (source.root) UnityEngine.Object.Destroy(source.root.gameObject);
            loaded.Clear();
            slots.Clear();
            current = null;
        }
    }
}
