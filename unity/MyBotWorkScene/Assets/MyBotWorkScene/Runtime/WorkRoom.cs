using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace MyBot.WorkScene
{
    public sealed class WorkRoom : MonoBehaviour
    {
        public Material hull, edge, luminous, glass, gridMaterial;
        public WorkSession session;
        public bool architecture = true;
        public bool reduceMotion;
        public Transform[] animatedRings;
        [SerializeField] Renderer[] keys;
        MaterialPropertyBlock properties;
        float[] pressedUntil;
        public void PressKey(Vector3 fingertip)
        {
            if (reduceMotion || keys == null || pressedUntil == null) return;
            int nearest = -1;
            float distance = .068f * .068f;
            for (int i = 0; i < keys.Length; ++i)
            {
                float sqr = (keys[i].transform.position - fingertip).sqrMagnitude;
                if (sqr < distance) { distance = sqr; nearest = i; }
            }
            if (nearest >= 0) pressedUntil[nearest] = Time.time + .105f;
        }
        public void Build()
        {
            if(architecture)
            {
            Box("Floor",new Vector3(10,.10f,8),new Vector3(0,-.06f,-.6f),hull);
            Box("BackWall",new Vector3(8,4,.10f),new Vector3(0,1.9f,-2.5f),hull);
            for(int i=-4;i<=4;i++)
            {
                Box("WallFrame",new Vector3(.06f,3.8f,.12f),new Vector3(i*.87f,1.9f,-2.39f),edge);
                Box("WallLight",new Vector3(.008f,3.2f,.009f),new Vector3(i*.87f+.045f,1.9f,-2.30f),luminous);
            }
            for(int s=-1;s<=1;s+=2)
            {
                Box("SideWall",new Vector3(.1f,4,5),new Vector3(s*3.95f,1.9f,-.5f),hull);
                Box("FloorGuide",new Vector3(.015f,.005f,5),new Vector3(s*2.9f,.003f,0),luminous);
                for(int i=0;i<3;i++)
                {
                    Box("ServicePillar",new Vector3(.25f,1.5f+i*.17f,.32f),new Vector3(s*(2.1f+i*.43f),.75f+i*.085f,-1.8f),edge);
                    Box("PillarLight",new Vector3(.009f,1.3f+i*.17f,.014f),new Vector3(s*(2.1f+i*.43f)-.06f,.75f+i*.085f,-1.63f),luminous);
                }
                var desk=new GameObject("HolographicConsole").transform;desk.SetParent(transform,false);desk.localPosition=new Vector3(s*1.25f,0,-.45f);desk.localRotation=Quaternion.Euler(0,-s*12,0);
                Box("Desktop",new Vector3(.95f,.055f,.60f),new Vector3(0,.65f,0),edge,desk);
                Box("DeskBody",new Vector3(.86f,.045f,.56f),new Vector3(0,.70f,0),hull,desk);
                Box("DeskSupport",new Vector3(.16f,.60f,.34f),new Vector3(s*.20f,.30f,-.05f),hull,desk);
                Box("DeskLight",new Vector3(.86f,.007f,.01f),new Vector3(0,.675f,.305f),luminous,desk);
                Box("TouchPanel",new Vector3(.62f,.003f,.34f),new Vector3(0,.73f,.025f),glass,desk);
            }
            }
            var platform=GameObject.CreatePrimitive(PrimitiveType.Cylinder);platform.name="AvatarPlatform";platform.transform.SetParent(transform,false);platform.transform.localPosition=new Vector3(0,.043f,0);platform.transform.localScale=new Vector3(1.28f,.043f,1.28f);platform.GetComponent<Renderer>().sharedMaterial=edge;RemoveCollider(platform);
            Ring("BaseLight",.65f,.007f,new Vector3(0,.092f,0),Quaternion.Euler(90,0,0),1,luminous);
            Ring("OuterGuide",.86f,.003f,new Vector3(0,.007f,0),Quaternion.Euler(90,0,0),1,luminous);
            var arc=Ring("ActiveBaseArc",.77f,.005f,new Vector3(0,.097f,0),Quaternion.Euler(90,0,0),.27f,luminous);
            Ring("CoreArch",1.13f,.007f,new Vector3(0,1.08f,-.38f),Quaternion.Euler(0,-6,-17),.91f,luminous);
            Ring("CoreOuterArch",1.26f,.002f,new Vector3(0,1.08f,-.39f),Quaternion.Euler(0,-6,8),.88f,gridMaterial);
            var crown=Ring("ProjectionHalo",.65f,.003f,new Vector3(0,1.78f,0),Quaternion.Euler(90,0,0),.93f,luminous);
            animatedRings=new[]{arc,crown};
            BuildGrid();BuildLattice();
            var screen=Box("FloatingMainDisplay",new Vector3(.80f,.25f,.003f),new Vector3(0,.93f,.32f),glass);screen.transform.localRotation=Quaternion.Euler(-8,0,0);
            Box("FloatingKeyboardGlass",new Vector3(.60f,.003f,.28f),new Vector3(0,.795f,.24f),glass);
            var keyList=new List<Renderer>();
            for(int i=0;i<32;i++)keyList.Add(Box("HolographicKey",new Vector3(.044f,.002f,.031f),new Vector3((i%8-3.5f)*.057f,.800f,.14f+(i/8)*.056f),luminous).GetComponent<Renderer>());
            keys=keyList.ToArray();
            BuildParticles();
        }
        void BuildGrid()
        {
            var points=new List<Vector3>();
            for(int i=-20;i<=20;i++) {float v=i*.25f;points.Add(new Vector3(v,.001f,-4));points.Add(new Vector3(v,.001f,4));points.Add(new Vector3(-5,.001f,v));points.Add(new Vector3(5,.001f,v));}
            LineMesh("FloorGrid",points.ToArray(),gridMaterial);
        }
        void BuildLattice()
        {
            var points=new List<Vector3>();
            const int rows=7,cols=16;
            for(int j=0;j<rows;j++)for(int i=0;i<cols;i++)
            {
                Vector3 a=LatticePoint(i,j),b=LatticePoint(i+1,j),c=LatticePoint(i+1,j+1);
                points.Add(a);points.Add(b);if(j<rows-1){points.Add(a);points.Add(c);points.Add(a);points.Add(LatticePoint(i,j+1));}
            }
            LineMesh("NeuralNetwork",points.ToArray(),gridMaterial);
        }
        Vector3 LatticePoint(int i,int j)
        {
            float a=i*Mathf.PI*2/16,b=(j/6f-.5f)*Mathf.PI;
            return new Vector3(Mathf.Sin(a)*Mathf.Cos(b)*2.5f,1.23f+Mathf.Sin(b)*1.2f,-1.8f+Mathf.Cos(a)*Mathf.Cos(b)*.35f);
        }
        void LineMesh(string name,Vector3[] vertices,Material material)
        {
            var go=new GameObject(name,typeof(MeshFilter),typeof(MeshRenderer));go.transform.SetParent(transform,false);
            var mesh=new Mesh{name=name};mesh.vertices=vertices;var indices=new int[vertices.Length];for(int i=0;i<indices.Length;i++)indices[i]=i;mesh.SetIndices(indices,MeshTopology.Lines,0);mesh.RecalculateBounds();go.GetComponent<MeshFilter>().sharedMesh=mesh;go.GetComponent<MeshRenderer>().sharedMaterial=material;
        }
        void BuildParticles()
        {
            var go=new GameObject("ProjectionParticles",typeof(ParticleSystem));go.transform.SetParent(transform,false);go.transform.localPosition=new Vector3(0,.10f,-.15f);
            var p=go.GetComponent<ParticleSystem>();var main=p.main;main.startLifetime=9;main.startSpeed=.07f;main.startSize=.009f;main.startColor=new Color(.35f,.72f,1,.48f);main.maxParticles=100;main.simulationSpace=ParticleSystemSimulationSpace.World;
            var emission=p.emission;emission.rateOverTime=8;var shape=p.shape;shape.shapeType=ParticleSystemShapeType.Cone;shape.radius=.68f;shape.angle=5;
            go.transform.localRotation=Quaternion.Euler(-90,0,0);go.GetComponent<ParticleSystemRenderer>().sharedMaterial=glass;
        }
        public GameObject Box(string name,Vector3 size,Vector3 position,Material material,Transform parent=null)
        {
            var go=GameObject.CreatePrimitive(PrimitiveType.Cube);go.name=name;go.transform.SetParent(parent?parent:transform,false);go.transform.localPosition=position;go.transform.localScale=size;go.GetComponent<Renderer>().sharedMaterial=material;RemoveCollider(go);return go;
        }
        Transform Ring(string name,float radius,float width,Vector3 position,Quaternion rotation,float portion,Material material)
        {
            var go=new GameObject(name,typeof(LineRenderer));go.transform.SetParent(transform,false);go.transform.localPosition=position;go.transform.localRotation=rotation;
            var line=go.GetComponent<LineRenderer>();line.useWorldSpace=false;line.positionCount=101;line.widthMultiplier=width;line.sharedMaterial=material;line.loop=portion>=1;
            for(int i=0;i<101;i++){float t=i/100f*Mathf.PI*2*portion;line.SetPosition(i,new Vector3(Mathf.Cos(t)*radius,Mathf.Sin(t)*radius,0));}
            return go.transform;
        }
        static void RemoveCollider(GameObject go){var c=go.GetComponent<Collider>();if(!c)return;if(Application.isPlaying)Destroy(c);else DestroyImmediate(c);}
        void Update()
        {
            if(!reduceMotion && animatedRings!=null)for(int i=0;i<animatedRings.Length;i++)if(animatedRings[i])animatedRings[i].Rotate(Vector3.forward,Time.deltaTime*(i==0?5:-1.5f),Space.Self);
            if(keys==null)return;
            pressedUntil ??= new float[keys.Length];
            properties??=new MaterialPropertyBlock();
            for(int i=0;i<keys.Length;i++)
            {
                bool press=!reduceMotion && Time.time < pressedUntil[i];
                properties.SetColor("_BaseColor",press?WorkPalette.Ice*2:WorkPalette.Cyan*.5f);keys[i].SetPropertyBlock(properties);
            }
        }
    }
}
