Shader "MyBot/Hologram"
{
    Properties
    {
        [HDR] _Tint ("Tint", Color) = (0.15,0.55,1,1)
        _Opacity ("Opacity", Range(0,1)) = 0.13
        _ScanSpeed ("Scan speed", Float) = 0.12
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Transparent" "Queue"="Transparent" }
        Pass
        {
            Tags { "LightMode"="UniversalForward" }
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            Cull Off
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            struct Attributes { float4 positionOS : POSITION; float2 uv : TEXCOORD0; };
            struct Varyings { float4 positionCS : SV_POSITION; float2 uv : TEXCOORD0; };
            CBUFFER_START(UnityPerMaterial)
            float4 _Tint;
            float _Opacity;
            float _ScanSpeed;
            CBUFFER_END
            Varyings Vert(Attributes input)
            {
                Varyings output;
                output.positionCS=TransformObjectToHClip(input.positionOS.xyz);
                output.uv=input.uv;
                return output;
            }
            half4 Frag(Varyings input) : SV_Target
            {
                float2 border=min(input.uv,1-input.uv);
                float edge=1-smoothstep(.002,.009,min(border.x,border.y));
                float grid=step(.97,frac(input.uv.x*16))+step(.98,frac(input.uv.y*10));
                float scan=pow(saturate(1-abs(frac(input.uv.y-_Time.y*_ScanSpeed)-.5)*2),35);
                float alpha=saturate(_Opacity+edge*.7+grid*.045+scan*.055);
                return half4(_Tint.rgb*(.7+edge+scan*.3),alpha);
            }
            ENDHLSL
        }
    }
}
