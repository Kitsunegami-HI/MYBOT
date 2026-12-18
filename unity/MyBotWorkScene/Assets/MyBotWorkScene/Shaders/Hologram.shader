Shader "MyBot/Hologram"
{
    Properties
    {
        [HDR] _Tint ("Tint", Color) = (0.15,0.55,1,1)
        _Opacity ("Opacity", Range(0,1)) = 0.13
        _ScanSpeed ("Scan speed", Float) = 0.12
        _Readout ("High contrast readout", Range(0,1)) = 0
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
            float _Readout;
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
                half4 glass=half4(_Tint.rgb*(.7+edge+scan*.3),alpha);
                // Subdue the light pillars behind the side screens, keeping the keys clear.
                float corner=1-smoothstep(.055,.062,max(border.x,border.y));
                float seam=1-smoothstep(.002,.006,abs(input.uv.y-.78));
                half3 dark=half3(.003,.012,.029)+_Tint.rgb*(grid*.018+scan*.029+seam*.1);
                half3 frame=lerp(_Tint.rgb,half3(1,.57,.135),corner);
                half4 readout=half4(lerp(dark,frame,edge),saturate(.60+edge*.35));
                return lerp(glass,readout,_Readout);
            }
            ENDHLSL
        }
    }
}
