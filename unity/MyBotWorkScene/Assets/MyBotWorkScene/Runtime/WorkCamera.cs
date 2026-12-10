using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;

namespace MyBot.WorkScene
{
    public sealed class WorkCamera : MonoBehaviour
    {
        public Vector3 target = new Vector3(0, .95f, 0);
        float yaw = 9f, pitch = 7f, distance = 3.5f;
        public void Wide() { target = new Vector3(0, .95f, 0); yaw = 9; pitch = 7; distance = 3.5f; Apply(); }
        public void Close() { target = new Vector3(0, .88f, .05f); yaw = 5; pitch = 5; distance = 2.45f; Apply(); }
        void OnEnable() => Apply();
        void Update()
        {
            var mouse = Mouse.current;
            if (mouse == null || (EventSystem.current != null && EventSystem.current.IsPointerOverGameObject())) return;
            if (mouse.leftButton.isPressed)
            {
                Vector2 delta = mouse.delta.ReadValue(); yaw += delta.x * .13f; pitch = Mathf.Clamp(pitch - delta.y * .10f, -2, 35);
            }
            distance = Mathf.Clamp(distance - mouse.scroll.ReadValue().y * .0015f, 1.6f, 7);
            Apply();
        }
        void Apply()
        {
            transform.position = target + Quaternion.Euler(pitch, yaw, 0) * new Vector3(0, 0, distance);
            transform.LookAt(target);
        }
    }
}
