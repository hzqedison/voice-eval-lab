# 参与共建指南 (CONTRIBUTING)

欢迎产品、算法与测试同学一起共建 `Voice Eval Lab` (`voice-eval-lab`)！

## 1. 本地开发与自检流程

```powershell
# 1. 初始化独立虚拟环境与依赖
.\setup.ps1

# 2. 运行自动化核心单元测试（确认零回归）
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# 3. 启动桌面 GUI 进行交互调试
.\.venv\Scripts\python.exe gui_app.py
```

## 2. 如何接入一个新的开源评测项目（第 9 个引擎）

`VC-Eval` 采用插件化串行架构，新增一个开源评测引擎只需 4 步：
1. 在 `vc_eval/` 下新建 `metrics_<name>.py`，确保推理模式为 `eval()` + `torch.no_grad()` + 固定确定性滑窗（禁止任何无种子随机裁剪！）。
2. 在 `vc_eval/engine.py` 的 `ENGINE_CATALOG` 中注册新引擎，并在 `SerialMultiEngineEvaluator.evaluate_items()` 中加入串行执行段与显存释放（`_release_vram()`）。
3. 在 `vc_eval/scoring.py` 中将其原始分归一化到 `[1.0, 5.0]`，归入 4 大能力组之一，并在 `METRIC_TOOLTIPS` 补充通俗中文说明。
4. 在 `tests/test_core.py` 中补充计分与零漂移校验用例。

## 3. 提交规范（防止污染 GitHub 仓库）

- **严禁提交** `.venv/`、`vendor/`、`weights/`、`results/` 以及本地测试录音（`.gitignore` 已默认拦截）。
- Windows 批处理脚本（`*.bat`）必须保持 **纯 ASCII + CRLF**（由 `.gitattributes` 强制约束），避免中文 Windows 下 `cmd.exe` 解析报错。
- 涉及 `gui_app.py` 改动时，**必须保持 `import torch` 位于 `import PySide6` 之前**，防止 Windows Qt/CUDA DLL 加载死锁。
