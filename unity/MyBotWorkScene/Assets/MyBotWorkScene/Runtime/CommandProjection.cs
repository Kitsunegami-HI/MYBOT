using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace MyBot.WorkScene
{
    // One dynamic mesh for the hand projection, its orbiting markers and the scan trail.
    // Inputs are the actual, post-IK wrist and fingertip positions in world space.
    internal sealed class CommandProjection : MonoBehaviour
    {
        static readonly Color Ice = new Color(.32f, .91f, 1);
        static readonly Color Blue = new Color(.045f, .48f, 1);
        static readonly Color Gold = new Color(1, .55f, .105f);
        readonly List<Vector3> vertices = new(4096);
        readonly List<Vector2> uv = new(4096);
        readonly List<Color> colors = new(4096);
        readonly List<int> indices = new(6144);
        readonly Vector3[] trail = new Vector3[14];
        Mesh mesh;
        Material ink;
        MeshRenderer display;
        Camera eye;
        Vector3 normal, horizontal, up, lastAnchor;
        float time, trailClock, strength;
        Matrix4x4 worldToLocal;
        int trailCount;
        bool wasScanning;

        void Awake()
        {
            var shader = Resources.Load<Shader>("MyBotCommandGlow");
            if (!shader || !shader.isSupported) return;
            ink = new Material(shader);
            mesh = new Mesh { name = "Command projection" };
            mesh.MarkDynamic();
            gameObject.AddComponent<MeshFilter>().sharedMesh = mesh;
            display = gameObject.AddComponent<MeshRenderer>();
            display.sharedMaterial = ink;
            display.shadowCastingMode = ShadowCastingMode.Off;
            display.receiveShadows = false;
            display.enabled = false;
            eye = Camera.main;
        }

        void OnDestroy()
        {
            if (ink) Destroy(ink);
            if (mesh) Destroy(mesh);
        }

        public void Hide()
        {
            if (display) display.enabled = false;
            strength = 0;
            trailCount = 0;
            wasScanning = false;
        }

        void Segment(Vector3 start, Vector3 end, Color color, float halfWidth, float fade)
        {
            var across = Vector3.Cross(end - start, normal);
            if (across.sqrMagnitude < 1e-11f) return;
            across = across.normalized * halfWidth;
            color.a = fade;
            int i = vertices.Count;
            vertices.Add(worldToLocal.MultiplyPoint3x4(start + across));
            vertices.Add(worldToLocal.MultiplyPoint3x4(start - across));
            vertices.Add(worldToLocal.MultiplyPoint3x4(end + across));
            vertices.Add(worldToLocal.MultiplyPoint3x4(end - across));
            uv.Add(Vector2.right); uv.Add(Vector2.left); uv.Add(Vector2.right); uv.Add(Vector2.left);
            colors.Add(color); colors.Add(color); colors.Add(color); colors.Add(color);
            indices.Add(i); indices.Add(i+1); indices.Add(i+2);
            indices.Add(i+2); indices.Add(i+1); indices.Add(i+3);
        }

        static Vector3 Radial(Vector3 a, Vector3 b, float angle)
            => Mathf.Cos(angle)*a + Mathf.Sin(angle)*b;

        void Arc(Vector3 center, Vector3 a, Vector3 b, float start, float angle,
            float width, Color color, float fade, int count)
        {
            var prior = center + Radial(a, b, start);
            for (int i=1; i<=count; i++)
            {
                var next = center + Radial(a, b, start + angle*i/count);
                Segment(prior, next, color, width, fade);
                prior = next;
            }
        }

        void Star(Vector3 p, float size, Color tint, float fade)
        {
            Segment(p-horizontal*size, p+horizontal*size, tint, size*.35f, fade);
            Segment(p-up*size, p+up*size, tint, size*.35f, fade);
            Segment(p-up*size*.32f, p+up*size*.32f, tint, size, fade*.7f);
        }

        void Atlas(Vector3 p, float size, float fade, float unfold)
        {
            // The octahedron and its orbital planes rotate independently in 3D.
            var pole = Quaternion.AngleAxis(19, normal) * up;
            var equator = Vector3.Cross(pole, normal);
            var axis = Vector3.Cross(pole, equator);
            float radius = size * (.27f + .08f * unfold);
            var cap = pole * radius * 1.23f;
            var first = p + Radial(equator, axis, time * 1.85f) * radius;
            for (int i=1; i<=4; ++i)
            {
                var next = p + Radial(equator, axis, time * 1.85f + i * Mathf.PI/2) * radius;
                Segment(first, next, Ice, .004f, fade * .76f);
                Segment(first, p + cap, Gold, .005f, fade);
                Segment(first, p - cap, Gold, .005f, fade * .8f);
                first = next;
            }
            Star(p, size*.21f, Gold, fade);
            for (int plane=0; plane<3; ++plane)
            {
                var rotation = Quaternion.AngleAxis(plane*60 + 14*Mathf.Sin(time*.8f), normal);
                var x = rotation*horizontal*size*(plane==0 ? 1 : .86f);
                var y = Quaternion.AngleAxis(plane==0 ? 65 : -55,x) * (rotation*up*size);
                float angle = time*(plane==1 ? -2.6f : 2) + plane*2;
                Arc(p,x,y,angle,6.28f,.0036f,Blue,fade*.75f,56);
                Arc(p,x,y,angle-1.1f,1.1f,.0055f,Ice,fade,14);
                Star(p+Radial(x,y,angle),size*.077f,Ice,fade);
            }
            for (int i=0; i<36; ++i)
            {
                var v = Radial(horizontal, up, i*Mathf.PI/18-time*.33f)*size;
                Segment(p+v*1.02f, p+v*(i%3==0?1.12f:1.06f), i%9==0?Gold:Ice, .0034f, fade*.75f);
            }
        }

        void Reticle(Vector3 p, float scale, float lockAmount, float fade)
        {
            var radius = scale * (1 - lockAmount*.4f);
            for(int i=0; i<4; ++i)
            {
                var angle = i*Mathf.PI*.5f + .25f - lockAmount*.25f;
                var tint = i%2==0 ? Gold : Ice;
                Arc(p,horizontal*radius,up*radius,angle,.91f,.006f,tint,fade,16);
                var v = Radial(horizontal,up,angle+.455f)*radius;
                Segment(p+.82f*v,p+1.16f*v,tint,.004f,fade);
            }
            Arc(p,horizontal*radius*.64f,up*radius*.64f,time*2,5.2f,.0035f,Blue,fade,40);
            Star(p,.013f+lockAmount*.008f,Gold,fade);
        }

        public void Draw(float dt, float lift, Vector3 palm, float scan, Vector3 tip,
            float focus, float dispatch, float scale)
        {
            if (!display || !eye) return;
            float target = Mathf.Max(lift, scan);
            strength = Mathf.MoveTowards(strength,target,dt*5);
            if (strength < .008f) { Hide(); return; }
            time += dt;
            normal = eye.transform.forward;
            horizontal = eye.transform.right;
            up = eye.transform.up;
            worldToLocal = transform.worldToLocalMatrix;
            vertices.Clear(); colors.Clear(); uv.Clear(); indices.Clear();
            var center = palm + Vector3.up*(.102f+.006f*Mathf.Sin(time*3))*scale;
            if (lift > .035f)
            {
                float fade = Mathf.Min(strength, lift);
                float radius = (.054f+.052f*lift)*scale;
                Atlas(center,radius,fade,dispatch);
                var plane = palm+Vector3.up*.016f*scale;
                Arc(plane,Vector3.right*radius*.55f,Vector3.forward*radius*.55f,time,5.7f,.004f,Ice,fade,44);
                for(int i=0; i<3; ++i)
                {
                    var v = Radial(Vector3.right, Vector3.forward, time+i*2.0944f)*radius;
                    Segment(plane+v*.42f,center+v*.13f,Blue,.0035f,fade*.56f);
                }
                lastAnchor = center;
            }
            if (scan > .035f)
            {
                var p = tip + Vector3.forward*.018f*scale;
                float fade = Mathf.Min(strength,scan);
                Reticle(p,.066f*scale,focus,fade);
                if (!wasScanning) { trailCount = 0; trailClock = 0; }
                trailClock += dt;
                if (trailClock >= .022f)
                {
                    trailClock %= .022f;
                    for(int i=Mathf.Min(trailCount,trail.Length-1);i>0;--i)trail[i]=trail[i-1];
                    trail[0]=p;
                    trailCount=Mathf.Min(trailCount+1,trail.Length);
                }
                var prior=p;
                for(int i=0;i<trailCount;i++)
                {
                    float t=1-i/(float)trail.Length;
                    Segment(prior,trail[i],Ice,.008f*t,fade*t*t);
                    prior=trail[i];
                }
                if (lift>.1f && dispatch>.03f)
                {
                    var a=lastAnchor;
                    for(int i=1;i<=25;++i)
                    {
                        float s=i/25f;
                        var b=Vector3.Lerp(lastAnchor,p,s)+Vector3.down*(.055f*scale*4*s*(1-s));
                        Segment(a,b,Blue,.004f,dispatch*fade);
                        a=b;
                    }
                    float k=Mathf.Repeat(time*2,1);
                    Star(Vector3.Lerp(lastAnchor,p,k)+Vector3.down*(.055f*scale*4*k*(1-k)),.013f,Gold,dispatch*fade);
                }
            }
            wasScanning = scan > .035f;
            display.enabled=indices.Count>0;
            mesh.Clear(false);
            mesh.SetVertices(vertices); mesh.SetColors(colors); mesh.SetUVs(0,uv);
            mesh.SetTriangles(indices,0);
        }
    }
}
