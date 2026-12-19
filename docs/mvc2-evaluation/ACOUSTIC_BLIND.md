# 本机全长盲听与统计

适用于新一轮独立验证。审查所用三首只能用于开发。授权、真实父组和是否已暴露须由采集方确认，工具不能根据两个不同切片的声波自动证明同源。不要把私有文件放进版本库。

## 准备与封存

1. 在已冻结的代码环境中准备私有任务登记 `registry.json`。从可信任务记录导出数组，每行含 `source` 稳定父组、`dry` 和 `output` 原件 SHA256、`duration` 成品解码时长毫秒（四舍六入，半毫秒取偶）、`scene` 取 singing 或 speech、`exposed` 布尔值。独立保管登记的规范 JSON SHA256。用于导入的 `records.json` 另加 `dry_path`、`output_path`。跨批须复用完整父组台账，不能靠单次文件内查重保证跨批无泄漏。
2. 私有目录应为新目录。下列命令从仓库根执行，摘要变量取上一步输出的 result 相应字段，独立记录。脚本在本地离线运行。

```powershell
$python = '.\.venv\Scripts\python.exe'
$tool = 'scripts.tools.acoustic_calibration'
$root = 'results/round01'
$registryDigest = & $python -c "from scripts.tools.acoustic_blind import read,canonical,digest;print(digest(canonical(read('registry.json'))))"
& $python -m $tool prepare records.json --registry registry.json --registry-digest $registryDigest --root $root
```

3. `private` 保留原件，`plan.json` 包含分组密钥、双轨与试听副本摘要、算法和统计脚本版本。仅向盲听人交付当期 `blind` 下匿名 WAV 及对应的 `labels.json` 条目。试听副本从同一解码样本导出为 float WAV，不带原始标签。人声或歌词本身仍可能被辨认。按当期分组管理材料，禁止提前查看留出结果。禁止更新封存期间的代码或依赖。
4. 逐首听完整成品及干声对照。保留 id、plan、start、end、track、unit。未知区按类型填写 `[[起点毫秒,终点毫秒],…]`，完整可判填 `[]`。保留空值会拒绝封存。歌唱不评 pitch，语音不评 intonation、backing。没有异常的整首也要记录，不能仅听告警处。仲裁后写入非空 adjudicator 和 reviewed=true，合并到原 labels 数组。人工事件只允许以下字段，使用唯一 ASCII ID。成品原始事件的点击簇和电平为点，end 填 null，其他按区间。不得填扩展后的播放范围。

```json
{"id":"a01","track":"output","kind":"rough","start":1250,"end":1430}
```

5. 将 prepare 输出的 plan 值记入 `$plan`。逐条执行并独立保管 seal 输出的 truth 和 predict 输出的 predictions。封存前不会自动计算预测。

```powershell
& $python -m $tool seal --root $root --plan $plan
& $python -m $tool predict --root $root --truth $truth
& $python -m $tool evaluate --root $root --truth $truth --predictions $predictions
```

## 结果解读

按分组、场景、档位和类别分别累计。all 含参考，visible 为默认显示。两者独立匹配，标注和预测 ID 可追踪。每分钟误报按人工可判时长计算。人工未知区与算法拒判分开，算法未覆盖的可判区仍计入分母。场景未启用类别记 applicable=false。空分母记 null。点定位保留绝对偏差，区间保留有符号起止差。replay_ms 使用前后各两秒、重叠合并上限十秒、跨片重复计时。union_ms 为去重时间。匹配矩阵超过 100 万格会报错，不能截断候选后继续报精度。

归档摘要用于检查一致性，不能替代签名和权限隔离，也不能验证人工确实听完。只有保管员可运行整批统计，按阶段释放结果。历史窗口及合成注入单独归档，不计独立精度。
