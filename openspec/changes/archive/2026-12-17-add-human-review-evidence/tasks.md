# A3 实施计划

在 voice-eval-lab 当前已验收 A1/A2 工作树上实施，沿用 SQLite、Python 与原生脚本。各步先写预期失败用例，再实现和复测。保留原工作区改动。

## 1. 本地数据与证据

- [x] 1.1 在 tests/test_human_review.py 建临时双轨实验，先验证版本冲突、隔轮隔人、曝光和空评价。实现 vc_eval/workbench/listening/reviews.py，接入 service.py、server.py。
- [x] 1.2 增加原件变更、数据包、原始电平、映射缺口和单标注范围用例，实现 listening/evidence.py 与 ZIP 接口。运行 .venv/Scripts/python.exe -m unittest discover -s tests -p test_human_review.py -v。

## 2. 评价与标记

- [x] 2.1 在 tests/human_review_browser.cjs、tests/human_review_risks.cjs 增加无评分入口、切换模式和重开测试。接入 static/app.js、dry.js、listening.js、acoustic.js 与 index.html，隔离提示和衍生顺序。
- [x] 2.2 实现 static/human.js、listening.css 评价卡，覆盖选填、切歌自动保存、多轮、撤销、历史恢复、队列筛选和 JSON/CSV。
- [x] 2.3 接入 M 和 Shift + M、手选、单点、拖动和合并、系统疑点复核与单条证据下载。用 node tests/human_review_browser.cjs 校验操作、历史和导出内容。

## 3. 回归与审查

- [x] 3.1 运行离线 unittest、A1/A2 浏览器与 A3 操作回归、两套严格校验，补充 docs/mvc2-evaluation 下操作说明和 verification.md，记录覆盖和缺口。
- [x] 3.2 新开无编码上下文的只读审查，记录发现、修复、回归和独立复核。
- [x] 3.3 修复多条标注的标签与复核判断同步，默认折叠右栏并验证快捷操作、长列表、刷新及独立模式，隔离复审。
- [x] 3.4 标注循环切换与当前状态同步，覆盖重复时间、跨片段、停止以及快捷标记后独立复审。
- [x] 3.5 用户实际验收后复盘归档。
