# MyBot - 贡献指南

欢迎为 MyBot 贡献代码！我们非常欢迎各种形式的贡献，包括代码、文档、测试、问题报告等。

## 🤝 如何贡献

### 1. 报告问题 (Bug Reports)

在提交 Issue 前：
- 检查是否已有相同问题
- 确保使用最新版本
- 准备详细的复现步骤

**好的 Issue 格式**：
```markdown
### 问题描述
简要描述问题

### 复现步骤
1. 第一步
2. 第二步
3. ...

### 预期行为
应该发生什么

### 实际行为
实际发生了什么

### 环境信息
- Python 版本: 
- 操作系统: 
- MyBot 版本: 

### 日志/错误信息
```
粘贴相关错误日志
```

### 截图 (如有)
```

### 2. 功能建议 (Feature Requests)

提出新功能时，请说明：
- 功能描述
- 使用场景
- 为什么这个功能有用
- 可能的实现方案（可选）

### 3. 代码贡献 (Code Contributions)

#### 准备工作
```bash
# 1. Fork 仓库
# 2. 克隆到本地
git clone https://github.com/YOUR_USERNAME/mybot.git
cd mybot

# 3. 创建特性分支
git checkout -b feature/your-feature-name

# 4. 安装开发依赖
pip install -r requirements.txt
pip install pytest black flake8
```

#### 代码规范

**Python 风格**：
- 遵循 [PEP 8](https://peps.python.org/pep-0008/)
- 使用 4 个空格缩进
- 函数和类要有文档字符串
- 变量和函数名使用小写字母和下划线

**提交信息**：
```bash
# 好的提交信息
feat: 添加新的天气插件
fix: 修复插件加载时的路径错误
docs: 完善插件开发文档
style: 格式化代码
test: 添加单元测试
refactor: 重构事件系统
```

#### 开发流程

1. **选择任务**
   - 查看 [Issues](https://github.com/xxx/mybot/issues) 寻找待办事项
   - 或创建新的 Issue 讨论想法

2. **实现功能**
   - 编写代码
   - 添加必要的注释
   - 编写测试用例（如果适用）

3. **测试代码**
   ```bash
   # 运行测试
   pytest
   
   # 代码格式化
   black .
   
   # 代码检查
   flake8
   ```

4. **提交更改**
   ```bash
   git add .
   git commit -m "feat: 添加新功能"
   git push origin feature/your-feature-name
   ```

5. **创建 Pull Request**
   - 到 GitHub 创建 PR
   - 填写清晰的描述
   - 关联相关 Issue（如有）

#### 代码审查

- 我们会尽快审查您的 PR
- 可能会要求修改或改进
- 请保持耐心和友好

### 4. 文档贡献

#### 改进现有文档
- 修正错别字
- 补充遗漏的信息
- 改善表述

#### 新增文档
- 新功能的使用指南
- 常见问题解答
- 教程和示例

#### 文档位置
```
docs/
├── README.md           # 项目介绍
├── CONFIG_GUIDE.md     # 配置指南
├── PLUGIN_GUIDE.md     # 插件开发
├── DEBUG_GUIDE.md      # 调试指南
├── SECURITY_GUIDE.md   # 安全指南
├── FLOW_CHART.md       # 流程图
└── CONTRIBUTING.md     # 贡献指南（本文件）
```

### 5. 测试贡献

#### 单元测试
```python
# tests/test_plugin.py
import pytest
from plugins.my_plugin import handle_event

def test_my_plugin():
    # 测试代码
    pass
```

#### 集成测试
测试多个模块协同工作的场景。

#### 性能测试
测试代码的性能表现。

### 6. 翻译贡献

帮助我们将文档翻译成其他语言：
- 中文（简体/繁体）
- English
- 日本語
- 其他语言

翻译文件放在 `docs/i18n/` 目录。

## 📋 贡献检查清单

在提交前，请确保：

### 代码
- [ ] 代码遵循项目风格
- [ ] 添加了必要的注释
- [ ] 编写了测试用例
- [ ] 通过了所有测试
- [ ] 更新了相关文档

### 文档
- [ ] 语法正确
- [ ] 表述清晰
- [ ] 格式规范
- [ ] 示例可运行

### Pull Request
- [ ] 标题清晰
- [ ] 描述详细
- [ ] 关联了 Issue（如有）
- [ ] 通过了 CI 检查

## 🎯 适合新手的任务

标注为 `good first issue` 的 Issue 适合新手贡献者：

1. **文档改进** - 修正错别字、补充说明
2. **代码注释** - 为函数添加文档字符串
3. **示例插件** - 编写新的插件示例
4. **测试用例** - 为现有代码添加测试

## 📚 学习资源

### Python
- [Python 官方文档](https://docs.python.org/3/)
- [PEP 8 风格指南](https://peps.python.org/pep-0008/)
- [asyncio 教程](https://docs.python.org/3/library/asyncio.html)

### FastAPI
- [FastAPI 官方文档](https://fastapi.tiangolo.com/)

### Git
- [Pro Git 书籍](https://git-scm.com/book/zh/v2)
- [GitHub 指南](https://guides.github.com/)

## 🏆 贡献者荣誉

所有贡献者都会在 [AUTHORS.md](./AUTHORS.md) 中列出。

重大贡献包括：
- 核心功能开发
- 重要 Bug 修复
- 大规模文档改进
- 社区支持和维护

## 💬 沟通渠道

- **GitHub Issues** - 问题讨论和功能建议
- **Pull Requests** - 代码审查和讨论
- **Discussions** - 一般性讨论
- **Discord/Telegram** - 实时交流（如有）

## 📝 代码所有权

所有贡献的代码都将遵循项目的 [MIT 许可证](../LICENSE)。

提交代码即表示您同意：
1. 您拥有代码的版权
2. 代码可以以 MIT 许可证发布
3. 您授予项目维护者使用、修改、分发代码的权利

## 🙏 感谢

感谢所有为 MyBot 做出贡献的人！

无论贡献大小，每一份努力都让这个项目变得更好。

---

**提示**：开始贡献前，建议先阅读项目的 [README.md](../README.md) 了解项目概况。
