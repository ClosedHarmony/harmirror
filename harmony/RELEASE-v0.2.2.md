# harmirror v0.2.2

## 更新

- 启动外层会话前自动清理 harmirror 自己遗留的 capture daemon。
- GUI 遇到残留 capture daemon 或输入 daemon 时，提供清理并重试选项。
- 清理范围限制为 harmirror 私有临时目录和对应进程，不处理其他工具的 `uitest` 会话。
- 增加残留进程识别测试。

## 验证

当前测试套件共 81 项测试，全部通过。
