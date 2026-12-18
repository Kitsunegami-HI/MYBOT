Shader "MyBot/CommandGlow"
{
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent+20" "RenderType"="Transparent" }
        Pass
        {
            Blend SrcAlpha One
            Cull Off
            ZWrite Off
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            struct Vertex { float3 pos:POSITION; half4 color:COLOR; float2 uv:TEXCOORD0; };
            struct Pixel { float4 pos:SV_POSITION; half4 color:COLOR; float2 uv:TEXCOORD0; };
            Pixel Vert(Vertex v)
            {
                Pixel o;
                o.pos=TransformObjectToHClip(v.pos);
                o.color=v.color;
                o.uv=v.uv;
                return o;
            }
            half4 Frag(Pixel p):SV_Target
            {
                float d=abs(p.uv.x);
                float edge=max(fwidth(d)*.45,.015);
                float core=1-smoothstep(.14-edge,.14+edge,d);
                float glow=pow(saturate(1-d),2.6);
                return half4(p.color.rgb*1.55, p.color.a*(.82*core+.35*glow));
            }
            ENDHLSL
        }
    }
}
