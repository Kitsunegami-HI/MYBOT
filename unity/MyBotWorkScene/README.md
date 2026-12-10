# MyBot Unity 工作场景

编辑器：Unity 6000.3.13f1，URP 17.3.0。入口：`Assets/Scenes/MyBotCore.unity`。

原模型放在 `Assets/StreamingAssets/Chocolat.vrm`，仅用于编辑器和桌面预览，不提交此文件。Web 运行时从同源 `/static/vrm/` 读取控制台当前选择的模型；不会把用户的模型路径或管理令牌发送给第三方。

`AgentScripts/Build.cs` 通过编辑器 API 生成房间和屏幕；执行 `Build.All` 保存场景。`Build.WebSettings` 设置 Gzip 和浏览器内存参数。切换 WebGL 后构建到 MyBot 仓库的 `static/unity-work` 绝对目录，最后运行仓库中的 `tools/finalize_unity_web.py` 生成资源清单。安装 Web 模块后需要重启编辑器。

`Runtime/AvatarWorkMotion.cs` 使用官方 Animation Rigging 1.4.1。VRM 载入后创建 `WorkIKRig`，左右臂各绑定 `TwoBoneIKConstraint`、`PalmTarget` 与 `ElbowHint`；身体基础姿态在动画流中保留，避免无 AnimatorController 的 VRM 下沉。IK 在 UniVRM 弹簧骨骼之前求值，之后独立更新双手五指的 30 个关节。手掌有转腕和抬落，左右输入节拍错开并有停顿；视线先于双手转向，结束时缓动复位。透明工作台按原模型手臂可达范围放置。

`WorkWebBridge` 连接页面控制。浏览器只传展示状态和动作命令；创建和执行任务仍由 MyBot 原有工作模式处理。`AgentScripts/CheckWorkIk.cs` 检查全部手指关节、双手转腕、目标跟随、双脚稳定和回手误差；先进入 Play Mode 再运行。

依赖 `LocalPackages/UniGLTF` 和 `LocalPackages/VRM10` 来自官方 UniVRM v0.131.4，保留 MIT 许可。Noto Sans CJK SC 字体保留 OFL 许可。`SourceAssets` 中保留的 CC0 参考房间包含压缩纹理与网格，当前场景使用自行生成的房间；不把参考房间的截图当作实际效果。

独立验证脚本位于 `AgentScripts/`，不打包进 Player。`CheckWorkMotion.cs` 检查三个工作姿态、手指运动与完成后复位，`CheckAvatar.cs` 检查实际帧推进和模型载入。运行这两个脚本前先进入 Play Mode。
