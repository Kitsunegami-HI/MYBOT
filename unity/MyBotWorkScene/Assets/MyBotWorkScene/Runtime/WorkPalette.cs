using UnityEngine;

namespace MyBot.WorkScene
{
    public static class WorkPalette
    {
        public static Color Hex(string value) { ColorUtility.TryParseHtmlString(value, out var result); return result; }
        public static readonly Color Background=Hex("#070E1B"), Hull=Hex("#101E30"), Frame=Hex("#263D52");
        public static readonly Color Cyan=Hex("#61D9F2"), Ice=Hex("#CDEDF5"), Muted=Hex("#839FB2"), Accent=Hex("#F2CE7D");
    }
}
