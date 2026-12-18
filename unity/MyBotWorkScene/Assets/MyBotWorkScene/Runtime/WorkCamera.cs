using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;

namespace MyBot.WorkScene
{
    public sealed class WorkCamera : MonoBehaviour
    {
        public Vector3 target = new Vector3(0, .95f, 0);
        float yaw = 9f, pitch = 7f, distance = 3.5f;
        public const float CloseYaw = 17;
        public bool IsClose { get; private set; }
        public bool StackPanels => IsClose && aspect < 1.5f;
        float aspect;
        public void Wide() { IsClose = false; target = new Vector3(0, .95f, 0); yaw = 9; pitch = 7; distance = 3.5f; Apply(); }
        public void Close()
        {
            IsClose = true;
            target = new Vector3(0, 1.005f, .105f);
            yaw = CloseYaw; pitch = -11;
            FitCloseView();
            Apply();
        }
        void FitCloseView()
        {
            aspect = Screen.width / (float)Mathf.Max(1, Screen.height);
            // Leave room for both panels on landscape screens. On narrow screens
            // keep the avatar, wrist and outermost orbit visible between the panels.
            distance = StackPanels ? Mathf.Clamp(1.20f / Mathf.Max(.1f, aspect), 1.5f, 3.5f)
                : Mathf.Max(1.08f, 2.16f / aspect);
        }
        void OnEnable() => Apply();
        void Update()
        {
            if (IsClose && Mathf.Abs(Screen.width - Screen.height * aspect) > 1)
            {
                FitCloseView();
                Apply();
            }
            var mouse = Mouse.current;
            if (mouse == null || (EventSystem.current != null && EventSystem.current.IsPointerOverGameObject())) return;
            if (mouse.leftButton.isPressed)
            {
                Vector2 delta = mouse.delta.ReadValue(); yaw += delta.x * .13f; pitch = Mathf.Clamp(pitch - delta.y * .10f, -25, 35);
            }
            distance = Mathf.Clamp(distance - mouse.scroll.ReadValue().y * .0015f, .95f, 7);
            Apply();
        }
        void Apply()
        {
            transform.position = target + Quaternion.Euler(pitch, yaw, 0) * new Vector3(0, 0, distance);
            transform.LookAt(target);
        }
    }
}
