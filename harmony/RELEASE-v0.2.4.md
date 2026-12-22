# harmirror v0.2.4

## 更新

- 输入 daemon socket 出现后，最多等待 2 秒确认进程所有者。
- 启动期间持续刷新输入 daemon 的 PID 和 socket fd，降低 HarmonyOS 启动时序导致的误报。

## 验证

当前测试套件共 81 项测试，全部通过。
